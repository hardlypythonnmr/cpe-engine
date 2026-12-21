#!/usr/bin/env python3
"""revisar_crons.py: the hourly check for one-off Instagram crons that did not fire (N, 7-dic-2026, la planta, cronh: "Sí").

  python3 earn/naos/motor/revisar_crons.py               # dry: reads and prints what it would do
  python3 earn/naos/motor/revisar_crons.py --de-verdad   # dispatches the missed Reels and removes the crons of pieces that are out

GitHub starts the one-off crons (publicar-una-vez-<slug>.yml, PUBLICAR.md section 4) late and sometimes never: on 6-dic
dtt-the-aux-cord-theirs was lost that way, and on 7-dic dtt-i-dont-know-ill-find-out's 14:05Z cron never ran. For every
one-off file this reads its slug and fire time and decides:

  fuera       the instagram.com link of this version is in publicados.csv: --de-verdad runs `publicar.py --quitar-cron S`,
              commits and pushes the removal (the usual flow of PUBLICAR.md section 4)
  pendiente   the fire time, or N's approved time, has not passed by 15 minutes yet: nothing
  vencida     N's approval window closed (vence_utc) with no link: reported, never dispatched; the file stays for Lauren
  bloqueada   the gate of publicar.py (compuerta_real: the mesa row, its hash, its window) says no: reported
  reclamada   the Reel claim (tag reel-claim/S-vN or branch claims/S-vN) exists and is not proven dead: nothing is sent.
              A claim counts as free only when the check proves it dead (B1, 14-dic-2026, the line's own 20-minute rule in
              accion_reel.reclamar): it is over 20 minutes old, the publicar.yml run named in it is completed and its
              "Save to main" step succeeded (so everything that run recorded is on main), and main has no Instagram link and
              no estado "publicado" for this version. Anything unread or unknown keeps the claim
  en curso    a live publicar.yml run of this slug is queued or running: nothing is sent
  despachar   none of the above: --de-verdad dispatches publicar.yml (modo publicar, cuando now, seco false), which goes
              through every step again (valve, approval, keys, claim)

Only NAOS Instagram crons are handled (canal naos, donde instagram); any other is reported. It also prints, as ALARMA, every
alarm armar_reels.py wrote in the last 24 hours (medicion/publicar.csv, modo armar, resultado alarma) whose mesa Reel still
has no cron and is not out: nothing armed it and no cron of it exists to rescue. Dry never writes, commits,
pushes or dispatches. --de-verdad first pulls main (the Action reads main), and does not dispatch when it cannot read the
runs list. latido.yml runs it every beat with --solo-sin-reclamo --margen-min 45: it rescues only a piece whose dispatch
was lost (no claim at all, so no run ever tried to post it), after its one-off has had a beat.
"""
import argparse, csv, datetime as dt, glob, json, os, re, subprocess, sys

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
import publicar  # noqa: E402
import registro  # noqa: E402  (publicar puts aprobar/ on the path)

REPO = publicar.REPO
FLUJOS = os.path.join(REPO, ".github", "workflows")
PUBLICADOS = os.path.join(AQUI, "instagram", "publicados.csv")
LINEA = publicar.REPO_LINEA
MARGEN = dt.timedelta(minutes=15)
CRON = re.compile(r'cron:\s*"(\d+) (\d+) (\d+) (\d+) \*"')
ANIO = re.compile(r'date -u \+%Y-%m-%d\)" = "(\d{4})-\d{2}-\d{2}"')
ENTRADA = re.compile(r"-f (slug|canal|donde|cuando|modo)=(\S+)")


def leer_cron(ruta):
    """{'slug', 'hora', 'canal', 'donde', 'cuando'} from a one-off file, or {'slug', 'error'}."""
    slug = os.path.basename(ruta)[len("publicar-una-vez-"):-len(".yml")]
    texto = open(ruta, encoding="utf-8").read()
    c, y = CRON.search(texto), ANIO.search(texto)
    if not c or not y:
        return dict(slug=slug, error="no cron line or year guard")
    mi, h, d, mo = map(int, c.groups())
    e = dict(ENTRADA.findall(texto))
    return dict(slug=slug, hora=dt.datetime(int(y.group(1)), mo, d, h, mi, tzinfo=dt.timezone.utc),
                canal=e.get("canal", ""), donde=e.get("donde", ""), cuando=e.get("cuando", ""))


def enlace_ig(filas, slug, version):
    for r in filas:
        if r["slug"] == slug and str(r["version"]) == str(version):
            for v in r.values():
                if "instagram.com" in (v or ""):
                    return v
    return ""


def decidir(c, filas, ahora, compuerta, reclamo, en_curso, muerto=None, margen=MARGEN):
    """(estado, detalle). compuerta(slug, fila) -> (reason or None, row); reclamo(slug, version) -> '' or the claim ref(s);
    en_curso(canal, slug) -> True, False or None (could not read the runs); muerto(slug, version, refs, ahora) -> (True,
    why) only when the claim is proven to be from a dead run that posted nothing (reclamo_muerto), else (False, why).
    Without muerto every claim holds (the rule before B1; latido uses that, --solo-sin-reclamo). margen: how late the
    piece has to be."""
    if c.get("error"):
        return "error", c["error"]
    if c["canal"] != "naos" or c["donde"] != "instagram":
        return "fuera de alcance", f"canal {c['canal']}, donde {c['donde']}: only NAOS Instagram crons are handled"
    slug = c["slug"]
    pieza = publicar.pieza_de(slug, publicar.COLA)
    if not pieza:
        return "bloqueada", "no pieza.json in cola/aprobar"
    fila = publicar.tipo_ig(pieza)
    vig = registro.vigente(slug, fila, filas)
    if not vig:
        return "bloqueada", f"no approval row ({fila}) in publicados.csv"
    url = enlace_ig(filas, slug, vig["version"])
    if url:
        return "fuera", url
    sale = registro.de_utc(vig["sale_utc"])
    vence = registro.de_utc(vig["vence_utc"])
    if "short" in (pieza.get("canales") or []) and sale:
        sale = sale + publicar.DESPUES_SHORT      # the Reel waits for its Short (PUBLICAR.md section 6)
    if ahora < c["hora"] + margen or (sale and ahora < sale + margen):
        listo = max(c["hora"], sale or c["hora"]) + margen
        return "pendiente", f"cron {registro.a_utc(c['hora'])}, approved {vig['sale_utc']}; due from {registro.a_utc(listo)}"
    if not vence or ahora > vence:
        return "vencida", f"v{vig['version']} approval closed {vig['vence_utc'] or '?'} with no Instagram link; not dispatched"
    razon, _ = compuerta(slug, fila)
    if razon:
        return "bloqueada", razon
    ref = reclamo(slug, vig["version"])
    libre = ""
    if ref:
        libre_ok, por_que = muerto(slug, vig["version"], ref, ahora) if muerto else (False, "")
        if not libre_ok:
            return "reclamada", f"{ref} exists: another run has this Reel" + (f" ({por_que})" if por_que else "")
        libre = f"; {ref} is free: {por_que}"  # the dispatched run takes it over (accion_reel.reclamar, same 20 minutes)
    corre = en_curso(c["canal"], slug)
    if corre:
        return "en curso", "a live publicar.yml run of this slug is queued or running"
    if corre is None:
        return "despachar?", f"v{vig['version']}, window to {vig['vence_utc']}; the runs list could not be read, so --de-verdad will not send it"
    return "despachar", f"v{vig['version']}, cron {registro.a_utc(c['hora'])} missed, window to {vig['vence_utc']}{libre}"


def lineas_alarma(libro, crons, filas, ahora):
    """The ALARMA lines for armar_reels' alarms of the last 24 hours still without a cron (armar_reels.alarmas_vivas). Pure."""
    import armar_reels
    return [f"  ALARMA           {r['slug']}: no cron, N's time {r.get('cuando') or '?'}; {r.get('detalle') or ''} "
            f"(armar_reels {r.get('utc')})" for r in armar_reels.alarmas_vivas(libro, crons, filas, ahora)]


# ---------- the real world (git, gh) ----------

def sh(argv, **kw):
    return subprocess.run(argv, capture_output=True, text=True, stdin=subprocess.DEVNULL, **kw)


def reclamo_remoto(slug, version):
    n = f"{slug}-v{version}"
    p = sh(["git", "-C", REPO, "ls-remote", "origin", f"refs/tags/reel-claim/{n}", f"refs/heads/claims/{n}"])
    if p.returncode:
        return f"(could not read the claims: {p.stderr.strip()[:120]})"
    return " ".join(l.split()[1] for l in p.stdout.splitlines() if l.strip())


GUARDAR = "Save to main"  # the publicar.yml step that commits publicados.csv, estado.json and the ledger to main


def gh_json(ruta):
    """One read-only GET of the GitHub API as JSON, or None."""
    p = sh(["gh", "api", ruta])
    try:
        return json.loads(p.stdout) if p.returncode == 0 and p.stdout.strip() else None
    except ValueError:
        return None


def reclamo_muerto(slug, version, refs, ahora):
    """B1: (True, why) only when every claim ref of this Reel is proven to be from a dead run that posted nothing; (False,
    why) otherwise. Whatever cannot be read counts as alive. The proof, in order:
      1. the piece is not marked out (accion_reel.ya_salio: url_reel of this version, or estado "publicado")
      2. the claim is over 20 minutes old (accion_reel.RECLAMO_VIEJO_S: the age at which the line itself takes a claim)
      3. its commit names the Action run that took it ("corrida <run id>", written by accion_reel.reclamar)
      4. that run is completed and its "Save to main" step succeeded, so whatever it recorded (a post's link in
         publicados.csv) is on main: no link on main then means it posted nothing. A run that posted and could not save
         (the first live run, 26-nov) keeps its claim.
    Read only: git ls-remote and two gh api GETs per claim."""
    import accion_reel
    if accion_reel.ya_salio({"slug": slug, "version": version}, cola=publicar.COLA, ruta=PUBLICADOS):
        return False, "the piece is marked out (url_reel or estado publicado)"
    if not refs.split() or any(not r.startswith("refs/") for r in refs.split()):
        return False, "the claims could not be read"  # reclamo_remoto's "(could not read the claims: ...)"
    pruebas = []
    for ref in refs.split():
        p = sh(["git", "-C", REPO, "ls-remote", "origin", ref])
        sha = (p.stdout.split() or [""])[0] if p.returncode == 0 else ""
        if not re.fullmatch(r"[0-9a-f]{40}", sha):
            return False, f"could not read {ref}"
        commit = gh_json(f"repos/{LINEA}/git/commits/{sha}") or {}
        cuando = registro.de_utc(((commit.get("committer") or {}).get("date") or "").replace("+00:00", "Z"))
        if not cuando:
            return False, f"could not read the claim commit {sha[:12]}"
        edad = (ahora - cuando).total_seconds()
        if edad <= accion_reel.RECLAMO_VIEJO_S:
            return False, f"the claim is {max(0, int(edad // 60))} min old; it frees after {accion_reel.RECLAMO_VIEJO_S // 60}"
        m = re.search(r"\bcorrida (\d+)\b", commit.get("message") or "")
        if not m:
            return False, "the claim names no Action run (taken from a session): check it by hand"
        run = m.group(1)
        jobs = (gh_json(f"repos/{LINEA}/actions/runs/{run}/jobs") or {}).get("jobs")
        if not jobs:
            return False, f"could not read run {run}"
        if any(j.get("status") != "completed" for j in jobs):
            return False, f"run {run} is not over"
        guardar = [s for j in jobs for s in (j.get("steps") or []) if (s.get("name") or "").startswith(GUARDAR)]
        if not guardar or any(s.get("conclusion") != "success" for s in guardar):
            return False, (f"run {run} did not save to main, so a post it made may be missing there: "
                           "read its log and the Instagram account by hand")
        pruebas.append(f"run {run} ended, saved to main and left no link; claim {int(edad // 60)} min old")
    return True, "; ".join(pruebas)


_corridas = None


def corridas_vivas():
    global _corridas
    if _corridas is None:
        p = sh(["gh", "api", f"repos/{LINEA}/actions/workflows/publicar.yml/runs?per_page=50",
                "--jq", "[.workflow_runs[] | select(.status != \"completed\") | .display_title]"])
        _corridas = json.loads(p.stdout) if p.returncode == 0 and p.stdout.strip() else False
    return _corridas


def en_curso_real(canal, slug):
    vivas = corridas_vivas()
    if vivas is False:
        return None
    return any(t.strip() == f"publicar {canal} publicar {slug}" for t in vivas)


def despacho(slug):
    return ["gh", "api", "-X", "POST", f"repos/{LINEA}/actions/workflows/publicar.yml/dispatches", "-f", "ref=main",
            "-f", f"inputs[slug]={slug}", "-f", "inputs[canal]=naos", "-f", "inputs[donde]=instagram",
            "-f", "inputs[cuando]=now", "-f", "inputs[modo]=publicar", "-f", "inputs[seco]=false"]


def quitar(slug, url):
    """publicar.py --quitar-cron S, then commit that path only and push to main (one retry after a rebase)."""
    ruta = os.path.relpath(publicar.ruta_una_vez(slug), REPO)
    p = sh([sys.executable, os.path.join(AQUI, "publicar.py"), "--quitar-cron", slug], cwd=REPO)
    if p.returncode:
        return f"quitar-cron failed: {(p.stdout + p.stderr).strip()[:200]}"
    msg = f"publicar: remove one-off cron {slug} (published {url}; revisar_crons)"
    p = sh(["git", "-C", REPO, "commit", "-q", "-m", msg, "--", ruta])
    if p.returncode:
        return f"commit failed: {(p.stdout + p.stderr).strip()[:200]}"
    for _ in range(2):
        if sh(["git", "-C", REPO, "push", "-q", "origin", "HEAD:main"]).returncode == 0:
            return "removed, committed and pushed"
        sh(["git", "-C", REPO, "pull", "-q", "--rebase", "--autostash", "origin", "main"])
    return "removed and committed; the push failed (push main by hand)"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--de-verdad", action="store_true", help="dispatch, remove, commit and push (default: dry, print only)")
    ap.add_argument("--sin-quitar", action="store_true",
                    help="leave the crons of pieces that are out (the Action: its token cannot change workflow files)")
    ap.add_argument("--solo-sin-reclamo", action="store_true",
                    help="never take over a dead run's claim: dispatch only a piece no run ever got to posting (latido)")
    ap.add_argument("--margen-min", type=int, default=int(MARGEN.total_seconds() // 60),
                    help="minutes past its time before a piece counts as missed (latido: 45, one beat for its one-off)")
    ap.add_argument("--ahora", help="ISO UTC time to judge against (tests); default now")
    a = ap.parse_args(argv)
    ahora = registro.de_utc(a.ahora) if a.ahora else registro.ahora()

    rama = sh(["git", "-C", REPO, "rev-parse", "--abbrev-ref", "HEAD"]).stdout.strip()
    sh(["git", "-C", REPO, "fetch", "-q", "origin", "main"])
    if a.de_verdad:
        if rama != "main":
            sys.exit(f"revisar_crons --de-verdad runs on main (this checkout is on {rama})")
        p = sh(["git", "-C", REPO, "pull", "-q", "--rebase", "--autostash", "origin", "main"])
        if p.returncode:
            sys.exit(f"git pull failed, nothing done: {(p.stdout + p.stderr).strip()[:300]}")
    else:
        atras = sh(["git", "-C", REPO, "rev-list", "--count", "HEAD..origin/main"]).stdout.strip()
        if atras not in ("", "0"):
            print(f"note: this checkout is {atras} commits behind origin/main; dry reads the checkout as it is")

    filas = registro.leer(PUBLICADOS)
    crons = [leer_cron(r) for r in sorted(glob.glob(os.path.join(FLUJOS, "publicar-una-vez-*.yml")))]
    print(f"revisar_crons {registro.a_utc(ahora)} on {rama}, {len(crons)} one-off crons, "
          f"{'DE VERDAD' if a.de_verdad else 'SECO (prints only)'}")

    def compuerta(slug, fila):
        return publicar.compuerta_real(slug, fila, publicar.COLA, PUBLICADOS)

    cuenta = {}
    for c in crons:
        estado, detalle = decidir(c, filas, ahora, compuerta, reclamo_remoto, en_curso_real,
                                  None if a.solo_sin_reclamo else reclamo_muerto, dt.timedelta(minutes=a.margen_min))
        cuenta[estado] = cuenta.get(estado, 0) + 1
        if estado == "pendiente":
            continue
        print(f"  {estado:<16} {c['slug']}: {detalle}")
        if estado == "despachar":
            orden = despacho(c["slug"])
            print("      " + " ".join(orden))
            if a.de_verdad:
                p = sh(orden)
                print(f"      dispatched" if p.returncode == 0 else f"      dispatch failed: {(p.stdout + p.stderr).strip()[:300]}")
        elif estado == "fuera":
            print(f"      python3 earn/naos/motor/publicar.py --quitar-cron {c['slug']}  (then commit and push)")
            if a.de_verdad and not a.sin_quitar:
                print("      " + quitar(c["slug"], detalle))
    print("  " + ", ".join(f"{k} {v}" for k, v in sorted(cuenta.items())))
    import armar_reels
    alarmas = lineas_alarma(armar_reels.leer_libro(), armar_reels.leer_crons(FLUJOS), filas, ahora)
    print("\n".join(alarmas) if alarmas else "  no armar_reels alarm in the last 24 h")
    return 0


if __name__ == "__main__":
    sys.exit(main())
