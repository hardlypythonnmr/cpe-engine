#!/usr/bin/env python3
"""sara_reintento.py: re-dispatch Sara pieces whose dispatch was lost (16-dic-2026).

Why: every one-off dispatches publicar.yml and then disables itself. If that run is cancelled, or the one-off's date guard skips the
dispatch, nothing else posts the piece. This script finds those pieces and dispatches publicar.yml again for them.

  python3 sara_reintento.py --repo hardlypythonnmr/cpe-engine            # dry: prints what it would do
  python3 sara_reintento.py --repo hardlypythonnmr/cpe-engine --apply    # dispatches (one every 70 s, at most 4)

A piece is SCHEDULED when a one-off file arms it (.github/workflows/publicar-una-vez-*.yml, canal sara) or the ledger has its
'programar ... instagram ok' row. The ledger alone missed every one-off written without publicar.py (21-dic: 9 lost pieces, none seen).
It is sent again only when ALL of this holds:
  - its time is between --window-h hours and --min-late minutes ago, and N's approval is still open (vence_utc)
  - no 'publicar ok' ledger row and no instagram.com link in publicados.csv
  - no publicar.yml run of it is live, and the last one was cancelled, or there is none (then it must be --min-late-none minutes late,
    so the one-off has had its latido beat first). A piece whose last run FAILED is left for a person.
  - no claim (reel-claim/<slug>-v<N> or claims/<slug>-v<N>): no run ever got as far as posting it, so this cannot post it twice
  - its one-off was not switched off or removed before it ever ran (that is how a piece is held back)
Anything it cannot read counts against sending. publicar.py checks everything again (valve, approval, keys, claim).
"""
import argparse, csv, datetime as dt, json, os, subprocess, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import armar_reels  # noqa: E402  (leer_crons: the armed one-off files)
import registro  # noqa: E402  (armar_reels puts aprobar/ on the path)
from revisar_crons import enlace_ig  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--repo", default="hardlypythonnmr/cpe-engine")
ap.add_argument("--ledger", default="earn/naos/medicion/publicar.csv")
ap.add_argument("--publicados", default="earn/naos/motor/instagram/publicados.csv")
ap.add_argument("--flujos", default=".github/workflows")
ap.add_argument("--apply", action="store_true")
ap.add_argument("--max", type=int, default=4)
ap.add_argument("--min-late", type=int, default=20, help="minutes after the slot before a piece counts as missed")
ap.add_argument("--min-late-none", type=int, default=45, help="the same when no publicar.yml run of it exists (one latido beat)")
ap.add_argument("--window-h", type=int, default=8, help="how far back to look")
a = ap.parse_args()

def gh(*args):
    p = subprocess.run(["gh", "api", *args], capture_output=True, text=True)
    return p.returncode, p.stdout, p.stderr

def reclamado(slug, version):
    """True when a claim of this version exists, or the claims cannot be read."""
    for ref in (f"tags/reel-claim/{slug}-v{version}", f"heads/claims/{slug}-v{version}"):
        rc, out, _ = gh(f"repos/{a.repo}/git/matching-refs/{ref}")
        if rc or json.loads(out or "null") != []:
            return True
    return False

def apagado_sin_correr(archivo):
    """True when the one-off never ran and is not armed any more (switched off or removed by hand), or that cannot be read."""
    wf = f"repos/{a.repo}/actions/workflows/{archivo}"
    rc, out, _ = gh(f"{wf}/runs?per_page=1")
    if rc == 0 and json.loads(out).get("total_count", 0) > 0:
        return False
    rc, out, _ = gh(wf)
    return not (rc == 0 and json.loads(out).get("state") == "active")

now = dt.datetime.now(dt.timezone.utc)
iso = lambda t: t.strftime("%Y-%m-%dT%H:%M:%SZ")
lo, hi = iso(now - dt.timedelta(hours=a.window_h)), iso(now - dt.timedelta(minutes=a.min_late))
sched, done, archivos = {}, set(), {}
for r in list(csv.reader(open(a.ledger, encoding="utf-8")))[1:]:
    if len(r) < 7 or r[1] != "sara": continue
    slug, plat, modo, cuando, res = r[2], r[3], r[4], r[5], r[6]
    if modo == "programar" and plat == "instagram" and res == "ok": sched[slug] = cuando
    if modo == "publicar" and res == "ok": done.add(slug)
for c in armar_reels.leer_crons(a.flujos):  # the armed file is the schedule: its time wins over an older ledger row
    if c.get("canal") == "sara" and "instagram" in c.get("donde", "") and c.get("cuando"):
        sched[c["slug"]], archivos[c["slug"]] = c["cuando"], c["archivo"]
cand = sorted((c, s) for s, c in sched.items() if lo <= c <= hi and s not in done)
rc, out, err = gh(f"repos/{a.repo}/actions/workflows/publicar.yml/runs?per_page=100")
if rc:
    sys.exit(f"could not read the publicar.yml runs, nothing sent: {err[:200]}")
runs = json.loads(out).get("workflow_runs", [])
filas = registro.leer(a.publicados)
todo = []
for c, s in cand:
    vig = next((v for v in (registro.vigente(s, k, filas) for k in ("reel", "historia", "carrusel", "imagen")) if v), None)
    if not vig: print(f"{s}: no approval row, leaving it"); continue
    if enlace_ig(filas, s, vig["version"]): continue  # already on Instagram
    vence = registro.de_utc(vig["vence_utc"])
    if not vence or now > vence: print(f"{s}: approval closed {vig['vence_utc'] or '?'}, not sent"); continue
    mine = [r for r in runs if f" {s} " in (r.get("name") or "") + " " and "publicar sara publicar" in (r.get("name") or "")
            and "(seco)" not in r["name"]]
    live = [r for r in mine if r["status"] in ("queued", "in_progress", "waiting", "pending")]
    if live: print(f"{s}: a run is live, leaving it"); continue
    last = max(mine, key=lambda r: r["created_at"]) if mine else None
    if last and last["conclusion"] not in ("cancelled", None):
        print(f"{s}: last run {last['conclusion']} ({last['html_url']}), not a cancellation, leaving it for a person"); continue
    if not last and c > iso(now - dt.timedelta(minutes=a.min_late_none)): print(f"{s}: no run yet, the one-off has this beat"); continue
    if reclamado(s, vig["version"]): print(f"{s}: claimed (a run got to posting it), leaving it for a person"); continue
    if apagado_sin_correr(archivos.get(s, f"publicar-una-vez-{s}.yml")):
        print(f"{s}: its one-off was switched off or removed before it ran, leaving it"); continue
    todo.append((c, s))
    print(f"{s}: due {c}, not on Instagram, last run {last['conclusion'] if last else 'none'} -> retry")
if not a.apply:
    print(f"dry: {len(todo)} to retry"); sys.exit(0)
for c, s in todo[: a.max]:
    rc, out, err = gh("-X", "POST", f"repos/{a.repo}/actions/workflows/publicar.yml/dispatches", "-f", "ref=main", "-f", f"inputs[slug]={s}", "-f", "inputs[canal]=sara",
                      "-f", "inputs[donde]=instagram", "-f", f"inputs[cuando]={c}", "-f", "inputs[modo]=publicar", "-f", "inputs[seco]=false")
    print(("dispatched " if rc == 0 else "FAILED ") + s, err[:200] if rc else "")
    time.sleep(70)
