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
  reclamada   the Reel claim (tag reel-claim/S-vN or branch claims/S-vN) exists: another run has it, nothing is sent
  en curso    a live publicar.yml run of this slug is queued or running: nothing is sent
  despachar   none of the above: --de-verdad dispatches publicar.yml (modo publicar, cuando now, seco false), which goes
              through every step again (valve, approval, keys, claim)

Only NAOS Instagram crons are handled (canal naos, donde instagram); any other is reported. Dry never writes, commits,
pushes or dispatches. --de-verdad first pulls main (the Action reads main), and does not dispatch when it cannot read the
runs list.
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


def decidir(c, filas, ahora, compuerta, reclamo, en_curso):
    """(estado, detalle). compuerta(slug, fila) -> (reason or None, row); reclamo(slug, version) -> '' or the claim ref;
    en_curso(canal, slug) -> True, False or None (could not read the runs)."""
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
    if ahora < c["hora"] + MARGEN or (sale and ahora < sale + MARGEN):
        listo = max(c["hora"], sale or c["hora"]) + MARGEN
        return "pendiente", f"cron {registro.a_utc(c['hora'])}, approved {vig['sale_utc']}; due from {registro.a_utc(listo)}"
    if not vence or ahora > vence:
        return "vencida", f"v{vig['version']} approval closed {vig['vence_utc'] or '?'} with no Instagram link; not dispatched"
    razon, _ = compuerta(slug, fila)
    if razon:
        return "bloqueada", razon
    ref = reclamo(slug, vig["version"])
    if ref:
        return "reclamada", f"{ref} exists: another run has this Reel"
    corre = en_curso(c["canal"], slug)
    if corre:
        return "en curso", "a live publicar.yml run of this slug is queued or running"
    if corre is None:
        return "despachar?", f"v{vig['version']}, window to {vig['vence_utc']}; the runs list could not be read, so --de-verdad will not send it"
    return "despachar", f"v{vig['version']}, cron {registro.a_utc(c['hora'])} missed, window to {vig['vence_utc']}"


# ---------- the real world (git, gh) ----------

def sh(argv, **kw):
    return subprocess.run(argv, capture_output=True, text=True, stdin=subprocess.DEVNULL, **kw)


def reclamo_remoto(slug, version):
    n = f"{slug}-v{version}"
    p = sh(["git", "-C", REPO, "ls-remote", "origin", f"refs/tags/reel-claim/{n}", f"refs/heads/claims/{n}"])
    if p.returncode:
        return f"(could not read the claims: {p.stderr.strip()[:120]})"
    return " ".join(l.split()[1] for l in p.stdout.splitlines() if l.strip())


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
        estado, detalle = decidir(c, filas, ahora, compuerta, reclamo_remoto, en_curso_real)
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
    return 0


if __name__ == "__main__":
    sys.exit(main())
