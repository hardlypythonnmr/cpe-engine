#!/usr/bin/env python3
"""sara_reintento.py: re-dispatch Sara pieces whose one-off run was cancelled (16-dic-2026).

Why: every one-off dispatches publicar.yml, whose concurrency group `publicar` holds one running and ONE pending run (cancel-in-progress false).
When three dispatches land in the same latido beat (Sara plus a NAOS piece), the older pending one is CANCELLED and the one-off has already disabled
itself, so the piece never posts. This script finds those pieces and dispatches publicar.yml again for them. The engine's claim tag still refuses a
piece that already went out, so a double dispatch cannot post twice.

  python3 sara_reintento.py --repo hardlypythonnmr/cpe-engine --ledger /path/to/publicar.csv            # dry: prints what it would do
  python3 sara_reintento.py --repo hardlypythonnmr/cpe-engine --ledger /path/to/publicar.csv --apply    # dispatches (one every 70 s, at most 4)

It only touches pieces N already approved and scheduled (they have a 'programar ... instagram ok' ledger row); a piece whose last run FAILED (not cancelled) is
reported and left alone.
"""
import argparse, csv, datetime as dt, json, subprocess, sys, time

ap = argparse.ArgumentParser()
ap.add_argument("--repo", default="hardlypythonnmr/cpe-engine")
ap.add_argument("--ledger", default="earn/naos/medicion/publicar.csv")
ap.add_argument("--apply", action="store_true")
ap.add_argument("--max", type=int, default=4)
ap.add_argument("--min-late", type=int, default=20, help="minutes after the slot before a piece counts as missed")
ap.add_argument("--window-h", type=int, default=8, help="how far back to look")
a = ap.parse_args()

def gh(*args):
    p = subprocess.run(["gh", "api", *args], capture_output=True, text=True)
    return p.returncode, p.stdout, p.stderr

now = dt.datetime.now(dt.timezone.utc)
iso = lambda t: t.strftime("%Y-%m-%dT%H:%M:%SZ")
lo, hi = iso(now - dt.timedelta(hours=a.window_h)), iso(now - dt.timedelta(minutes=a.min_late))
sched, done = {}, set()
for r in list(csv.reader(open(a.ledger, encoding="utf-8")))[1:]:
    if len(r) < 7 or r[1] != "sara": continue
    slug, plat, modo, cuando, res = r[2], r[3], r[4], r[5], r[6]
    if modo == "programar" and plat == "instagram" and res == "ok": sched[slug] = cuando
    if modo == "publicar" and res == "ok": done.add(slug)
cand = sorted((c, s) for s, c in sched.items() if lo <= c <= hi and s not in done)
rc, out, err = gh(f"repos/{a.repo}/actions/workflows/publicar.yml/runs?per_page=100")
runs = json.loads(out).get("workflow_runs", []) if rc == 0 else []
todo = []
for c, s in cand:
    mine = [r for r in runs if f" {s} " in (r.get("name") or "") + " " and "publicar sara publicar" in (r.get("name") or "")]
    live = [r for r in mine if r["status"] in ("queued", "in_progress", "waiting", "pending")]
    if live: print(f"{s}: a run is live, leaving it"); continue
    last = max(mine, key=lambda r: r["created_at"]) if mine else None
    if last and last["conclusion"] not in ("cancelled", None):
        print(f"{s}: last run {last['conclusion']} ({last['html_url']}), not a cancellation, leaving it for a person"); continue
    todo.append((c, s))
    print(f"{s}: due {c}, no 'publicar ok' row, last run {last['conclusion'] if last else 'none'} -> retry")
if not a.apply:
    print(f"dry: {len(todo)} to retry"); sys.exit(0)
for c, s in todo[: a.max]:
    rc, out, err = gh("-X", "POST", f"repos/{a.repo}/actions/workflows/publicar.yml/dispatches", "-f", "ref=main", "-f", f"inputs[slug]={s}", "-f", "inputs[canal]=sara",
                      "-f", "inputs[donde]=instagram", "-f", f"inputs[cuando]={c}", "-f", "inputs[modo]=publicar", "-f", "inputs[seco]=false")
    print(("dispatched " if rc == 0 else "FAILED ") + s, err[:200] if rc else "")
    time.sleep(70)
