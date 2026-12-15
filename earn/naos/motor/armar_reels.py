#!/usr/bin/env python3
"""armar_reels.py: the daily step that arms the one-off Instagram cron of every NAOS Reel N approved via mesa that is due in
the next 48 hours, and raises an alarm for a mesa Reel due within 24 hours that still has no cron.

N's go (15-dec-2026, to the question "may I add a daily step to the posting line that schedules every approved reel due in
the next 48 hours, reads the token's end date instead of a fixed one, and alerts if a reel due within 24 hours still has no
slot? It is new code on the publishing path."): "Build it, tests first (Recommended)". Diagnosis:
n-system earn/content-production-enterprise/verificacion-naos-ig-2026-12-15.md, option C.

  python3 earn/naos/motor/armar_reels.py                       # dry (default): prints the plan and runs publicar.py dry
  python3 earn/naos/motor/armar_reels.py --de-verdad [--valvula-run <run id>]
                                                               # writes the crons, the alarm rows, commits and pushes main

What it arms (all of these, read from main):
  - the vigente "reel" row of the piece (registro.vigente) is via mesa. A reaccion-only (old 👍) piece is never armed: it
    needs N's mesa word first. Stories, carousels and images are not touched
  - the piece is NAOS (pieza.json marca, and registro.marca_delatada finds no Mercury), not out yet (no url_reel), and no
    one-off cron dispatches it yet (any publicar-una-vez-*.yml whose `-f slug=` is the piece, whatever its file name)
  - its Short is uploaded (accion_reel.url_short), unless the piece is Reel-only (accion_reel.solo_reel)
  - N's approved time falls in the next 48 hours (or already passed with the window still open)
Where it puts the cron: from the approved time (plus 5 minutes after the Short, publicar.DESPUES_SHORT), at least
15 minutes from now, the first 5-minute mark that
  - keeps 30 minutes (D-513, separacion_ig.py; 60 again after a 2207051) from every other NAOS Instagram piece: posted
    (publicados.csv publicado_utc), armed (one-off crons of canal naos, donde instagram) or armed in this run
  - keeps 20 minutes from every other publicar.yml dispatch of any channel (every one-off cron, Dee Dee included: its cron
    line and, when it differs, the `cuando` it passes), since publicar.yml runs one at a time and a newer pending run
    cancels an older pending one
  - keeps the day (UTC) at 11 NAOS Instagram pieces or fewer (N, 8-dic-2026: "arm up to 11 a day"), counting what is out,
    what is armed and what this run arms
  - sits at least 60 minutes before the approval's vence_utc and before the Instagram token's end (token_estado.json)
How it arms: the existing line, nothing new on the posting route. For each piece:
  publicar.py --slug S --canal naos --donde instagram --modo programar --cuando <T> --cron [--valvula-run R]
dry first; live only with --de-verdad, which then commits the cron files and the ledger by pathspec and pushes main. At T
the cron dispatches publicar.yml, which runs every check again (valve, N's mesa row, hash, window, keys, claim), and
revisar_crons.py rescues it if GitHub fires late.
The alarm: every NAOS mesa Reel due within 24 hours (window still open) that is not out, has no cron and was not armed
here is printed as ALARMA and, with --de-verdad, written to the line's ledger earn/naos/medicion/publicar.csv
(modo "armar", resultado "alarma"). revisar_crons.py prints the alarms of the last 24 hours whose Reel still has no cron.
Exit: 0 clean, 2 when there is an alarm, 1 when a live step failed.
"""
import argparse, csv, datetime as dt, glob, json, os, re, subprocess, sys

AQUI = os.path.dirname(os.path.abspath(__file__))
for _p in (AQUI, os.path.join(AQUI, "aprobar"), os.path.join(AQUI, "instagram")):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import registro  # noqa: E402

REPO = os.path.normpath(os.path.join(AQUI, "..", "..", ".."))
COLA = os.path.normpath(os.path.join(AQUI, "..", "cola", "aprobar"))
FLUJOS = os.path.join(REPO, ".github", "workflows")
PUBLICAR = os.path.join(AQUI, "publicar.py")
LIBRO = os.path.normpath(os.path.join(AQUI, "..", "medicion", "publicar.csv"))
TOKEN = os.path.join(AQUI, "instagram", "token_estado.json")
PY = sys.executable or "python3"

HORIZONTE = dt.timedelta(hours=48)
ALARMA = dt.timedelta(hours=24)
CAP_DIA = 11  # NAOS Instagram pieces a UTC day (N, 8-dic-2026, "arm up to 11 a day"; commit 32bf4f9)
DESPEJE = dt.timedelta(minutes=20)  # from any other publicar.yml dispatch
MARGEN_VENCE = dt.timedelta(minutes=60)  # GitHub fires late: leave the hourly rescue (revisar_crons) one pass inside the window
ANTES = dt.timedelta(minutes=15)  # the earliest cron: now plus the time to push it to main
PASO = dt.timedelta(minutes=5)
DESPUES_SHORT = dt.timedelta(minutes=5)  # publicar.DESPUES_SHORT
VIVO_CRON = dt.timedelta(hours=3)  # a cron older than this (registro.GRACIA) will not fire again: it no longer holds a slot
FORMATOS_IG = ("reel", "historia", "carrusel", "imagen")
ESPERA = re.compile(r"Wait for (\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2})?Z)")


# ---------- the token ----------

def token_hasta(ruta=TOKEN):
    """The end (vence_utc) of the NAOS Instagram token issued last in token_estado.json; '' when unreadable."""
    try:
        with open(ruta, encoding="utf-8") as f:
            tokens = (json.load(f) or {}).get("tokens") or {}
    except (OSError, ValueError, AttributeError):
        return ""
    vivos = [t for t in tokens.values() if isinstance(t, dict) and registro.de_utc(t.get("emitido_utc"))
             and registro.de_utc(t.get("vence_utc"))]
    if not vivos:
        return ""
    return max(vivos, key=lambda t: registro.de_utc(t["emitido_utc"]))["vence_utc"]


# ---------- reading ----------

def leer_crons(flujos=FLUJOS):
    """Every one-off cron as revisar_crons reads it, with the slug the file dispatches (`-f slug=`), not its file name.
    A file that starts early and waits ("Wait for <ISO>", the ATC one-offs) dispatches at that time: its `hora` is that
    time (revisar_crons cannot read those files and reports them as errors)."""
    import revisar_crons
    out = []
    for ruta in sorted(glob.glob(os.path.join(flujos, "publicar-una-vez-*.yml"))):
        texto = open(ruta, encoding="utf-8").read()
        e = dict(revisar_crons.ENTRADA.findall(texto))
        espera = ESPERA.search(texto)
        c = revisar_crons.leer_cron(ruta)
        if c.get("error") or espera:
            hora = registro.de_utc(espera.group(1) if espera else "") or registro.de_utc(e.get("cuando") or "")
            if not hora:
                continue
            c = dict(hora=hora, canal=e.get("canal", ""), donde=e.get("donde", ""), cuando=e.get("cuando", ""))
        c["archivo"] = os.path.basename(ruta)
        c["slug"] = e.get("slug") or os.path.basename(ruta)[len("publicar-una-vez-"):-len(".yml")]
        out.append(c)
    return out


def leer_piezas(slugs, cola=COLA):
    out = {}
    for s in slugs:
        try:
            with open(os.path.join(cola, s, "pieza.json"), encoding="utf-8") as f:
                out[s] = json.load(f)
        except (OSError, ValueError):
            out[s] = None
    return out


# ---------- the plan (pure) ----------

def es_naos(pieza, slug):
    return registro.marca_de(pieza) == "naos" and not registro.marca_delatada(pieza, slug, None)


def tipo_ig(pieza):
    canales = (pieza or {}).get("canales") or []
    return canales[0] if canales in (["historia"], ["carrusel"], ["imagen"]) else "reel"


def es_ig(c):
    return "instagram" in (c.get("donde") or "").split(",")


def fuera(slug, filas):
    """True when any Instagram format of the piece has its link (it is out)."""
    return any(r["slug"] == slug and r["canal"] in FORMATOS_IG and (r.get("url_reel") or "").strip() for r in filas)


def planear(filas, piezas, crons, ahora, ig_hasta, sep, cap=CAP_DIA, despeje=DESPEJE, horizonte=HORIZONTE,
            margen_vence=MARGEN_VENCE, alarma=ALARMA):
    """{'armar': [{slug, cuando, sale, vence, version}], 'saltos': [(slug, why)], 'alarmas': [(slug, why)], 'sale': {slug: sale}}.
    filas: publicados.csv rows; piezas: {slug: pieza.json or None}; crons: leer_crons(); ig_hasta: datetime or None.
    Pure: no disk, no network."""
    import accion_reel
    if isinstance(ig_hasta, str):
        ig_hasta = registro.de_utc(ig_hasta)
    marca = {}

    def naos(slug):
        if slug not in marca:
            p = piezas.get(slug)
            marca[slug] = bool(p) and es_naos(p, slug)
        return marca[slug]

    # what holds a slot: NAOS Instagram pieces out, NAOS Instagram crons not out yet, every other dispatch
    ig_ocupado, despachos = [], []
    vistos = set()
    for r in filas:
        t = registro.de_utc(r.get("publicado_utc"))
        if t and r["canal"] in FORMATOS_IG and (r.get("url_reel") or "").strip() and naos(r["slug"]):
            clave = (r["slug"], r["url_reel"])
            if clave not in vistos:
                vistos.add(clave)
                ig_ocupado.append(t)
    armado = {}
    for c in crons:
        if c["hora"] + VIVO_CRON <= ahora:
            continue
        despachos.append(c["hora"])
        pide = registro.de_utc(c.get("cuando") or "")  # a cron that fires early (ATC: 22 min) runs up to the time it passes
        if pide and pide != c["hora"]:
            despachos.append(pide)
        if c.get("canal") == "naos" and es_ig(c):
            armado.setdefault(c["slug"], c)
            if not fuera(c["slug"], filas):
                ig_ocupado.append(c["hora"])
    for c in crons:  # an old cron still names the piece as armed (revisar_crons reports it), it just holds no slot
        if c.get("canal") == "naos" and es_ig(c):
            armado.setdefault(c["slug"], c)

    def libre(t):
        """'' when t fits, else the first rule it breaks: 'cap', 'sep' or 'despeje'."""
        dia = t.date()
        if sum(1 for x in ig_ocupado if x.date() == dia) >= cap:
            return "cap"
        if any(abs(t - x) < sep for x in ig_ocupado):
            return "sep"
        if any(abs(t - x) < despeje for x in despachos):
            return "despeje"
        return ""

    plan = {"armar": [], "saltos": [], "alarmas": [], "sale": {}}
    slugs = sorted({r["slug"] for r in filas if r["canal"] == "reel"})
    candidatos = []
    for s in slugs:
        vig = registro.vigente(s, "reel", filas)
        sale = registro.de_utc((vig or {}).get("sale_utc"))
        if not vig or not sale or sale > ahora + horizonte or sale <= ahora - dt.timedelta(hours=24):
            continue
        candidatos.append((sale, s, vig))
    for sale, s, vig in sorted(candidatos):
        p = piezas.get(s)
        vence = registro.de_utc(vig.get("vence_utc"))
        plan["sale"][s] = vig["sale_utc"]
        mesa = registro.es_mesa(vig)
        abierta = bool(vence and vence > ahora)

        def saltar(por_que, alarmar=True):
            plan["saltos"].append((s, por_que))
            if alarmar and mesa and abierta and sale <= ahora + alarma and p and naos(s):
                plan["alarmas"].append((s, por_que))

        if not p:
            saltar("no pieza.json in cola/aprobar", alarmar=False)
            if mesa and abierta and sale <= ahora + alarma:
                plan["alarmas"].append((s, "no pieza.json in cola/aprobar"))
            continue
        if tipo_ig(p) != "reel" or not naos(s) or fuera(s, filas):
            continue
        if s in armado:
            c = armado[s]
            plan["saltos"].append((s, f"already armed: {c.get('archivo') or s} at {registro.a_utc(c['hora'])}"))
            continue
        if not mesa:
            plan["saltos"].append((s, f"via {vig.get('via') or '?'} (reaccion-only): the line takes only N's mesa word; not armed"))
            continue
        t0 = sale + (DESPUES_SHORT if not accion_reel.solo_reel(p) else dt.timedelta(0))
        t0 = max(t0, techo(ahora + ANTES))
        tope = (vence - margen_vence) if vence else None
        if not tope or t0 > tope:
            saltar(f"approval vence {vig.get('vence_utc') or '?'}: no time left to arm (needs {int(margen_vence.total_seconds() // 60)} "
                   "min before vence)")
            continue
        if not accion_reel.solo_reel(p) and not accion_reel.url_short(s, vig["version"], filas):
            saltar("Short not uploaded (no url_short in publicados.csv): the gate refuses the Reel until it is public")
            continue
        if not ig_hasta or t0 >= ig_hasta:
            saltar(f"outside the Instagram token window (token ends {registro.a_utc(ig_hasta) if ig_hasta else 'unknown'})")
            continue
        fin = min(tope, ig_hasta - PASO)
        t, motivos = t0, set()
        while t <= fin:
            m = libre(t)
            if not m:
                break
            motivos.add(m)
            t += PASO
        else:
            if motivos == {"cap"}:
                saltar(f"cap of {cap} Instagram pieces reached on {t0.date()} (UTC)")
            else:
                saltar(f"no time {int(sep.total_seconds() // 60)} min from other NAOS Instagram pieces and "
                       f"{int(despeje.total_seconds() // 60)} min from other dispatches"
                       + (f" (or under the cap of {cap})" if "cap" in motivos else "")
                       + f" before {registro.a_utc(fin)}")
            continue
        ig_ocupado.append(t)
        despachos.append(t)
        plan["armar"].append({"slug": s, "cuando": registro.a_utc(t), "sale": vig["sale_utc"], "vence": vig["vence_utc"],
                              "version": vig["version"]})
    return plan


def techo(t):
    """t rounded up to the next whole 5 minutes."""
    t = t.replace(second=0, microsecond=0) + (dt.timedelta(minutes=1) if t.second or t.microsecond else dt.timedelta(0))
    return t + dt.timedelta(minutes=(-t.minute) % 5)


# ---------- the alarm ----------

def filas_alarma(plan, ahora):
    """The ledger rows (medicion/publicar.csv) for the plan's alarms."""
    return [dict(utc=registro.a_utc(ahora), canal="naos", slug=s, plataforma="instagram", modo="armar",
                 cuando=plan["sale"].get(s, ""), resultado="alarma", detalle=f"no cron within 24 h of N's time: {why}")
            for s, why in plan["alarmas"]]


def alarmas_vivas(libro, crons, filas, ahora, ventana=ALARMA):
    """The ledger's alarm rows of the last 24 hours whose Reel still has no cron and is not out (latest row per slug).
    Read by revisar_crons.py. Pure."""
    armados = {c["slug"] for c in crons if c.get("canal") == "naos" and es_ig(c)}
    ultimas = {}
    for r in libro:
        t = registro.de_utc(r.get("utc"))
        if r.get("modo") != "armar" or r.get("resultado") != "alarma" or not t or t <= ahora - ventana:
            continue
        ultimas[r["slug"]] = r
    return [r for s, r in sorted(ultimas.items(), key=lambda kv: kv[1].get("cuando") or "")
            if s not in armados and not fuera(s, filas)]


def leer_libro(ruta=LIBRO):
    try:
        with open(ruta, newline="", encoding="utf-8") as f:
            return list(csv.DictReader(f))
    except OSError:
        return []


# ---------- running the line ----------

def orden_publicar(slug, t, valvula_run=""):
    argv = [PY, PUBLICAR, "--slug", slug, "--canal", "naos", "--donde", "instagram", "--modo", "programar",
            "--cuando", registro.a_utc(t), "--cron"]
    return argv + (["--valvula-run", valvula_run] if valvula_run else [])


def correr(argv):
    p = subprocess.run(argv, capture_output=True, text=True, cwd=REPO, stdin=subprocess.DEVNULL)
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def git(*args):
    return subprocess.run(["git", "-C", REPO, *args], capture_output=True, text=True, stdin=subprocess.DEVNULL)


def guardar_main(rutas, mensaje):
    """Commit only these paths and push main (three tries, rebasing on what others pushed). '' or why it failed."""
    rel = [os.path.relpath(r, REPO) for r in rutas if os.path.exists(r)]
    if not rel:
        return "nothing to commit"
    if git("add", "--", *rel).returncode:
        return "git add failed"
    p = git("commit", "-q", "-m", mensaje, "--", *rel)
    if p.returncode:
        return f"commit failed: {(p.stdout + p.stderr).strip()[:200]}"
    for _ in range(3):
        if git("pull", "-q", "--rebase", "--autostash", "origin", "main").returncode == 0 and \
                git("push", "-q", "origin", "HEAD:main").returncode == 0:
            return ""
    return "committed; the push to main failed three times: push by hand before the first cron's time"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__)
    ap.add_argument("--de-verdad", action="store_true", help="write the crons and the alarm rows, commit and push main")
    ap.add_argument("--valvula-run", default="", help="a dry publicar.yml run of today that printed the valve (publicar.py)")
    ap.add_argument("--ahora", help="ISO UTC time to plan from (tests and dry runs); default now")
    ap.add_argument("--horas", type=int, default=48, help="how far ahead to arm (default 48)")
    ap.add_argument("--solo", nargs="*", default=[], help="only these slugs")
    ap.add_argument("--sin-publicar", action="store_true", help="dry: print the plan without running publicar.py dry")
    a = ap.parse_args(argv)
    ahora = registro.de_utc(a.ahora) if a.ahora else registro.ahora()
    if a.de_verdad:
        if a.ahora:
            sys.exit("--ahora is for dry runs only")
        if git("rev-parse", "--abbrev-ref", "HEAD").stdout.strip() != "main":
            sys.exit("armar_reels --de-verdad runs from a checkout of main (the crons fire only from main)")
        p = git("pull", "-q", "--rebase", "--autostash", "origin", "main")
        if p.returncode:
            sys.exit(f"git pull failed, nothing done: {(p.stdout + p.stderr).strip()[:300]}")

    import separacion_ig
    sep_min, sep_por_que = separacion_ig.estado_separacion(ahora)
    filas = registro.leer()
    crons = leer_crons()
    piezas = leer_piezas({r["slug"] for r in filas})
    hasta = token_hasta()
    plan = planear(filas, piezas, crons, ahora, hasta or None, dt.timedelta(minutes=sep_min),
                   horizonte=dt.timedelta(hours=a.horas))
    if a.solo:
        plan["armar"] = [x for x in plan["armar"] if x["slug"] in a.solo]
    print(f"armar_reels {registro.a_utc(ahora)}, {'DE VERDAD' if a.de_verdad else 'SECO (nothing is written)'}; "
          f"token ends {hasta or 'UNKNOWN'}; spacing {sep_por_que}; cap {CAP_DIA} a day; {len(crons)} one-off crons on disk")

    escritos, fallos = [], []
    for x in plan["armar"]:
        t = registro.de_utc(x["cuando"])
        argv = orden_publicar(x["slug"], t, a.valvula_run)
        linea = f"  arm   {x['slug']} v{x['version']}: cron {x['cuando']} (N's time {x['sale']}, vence {x['vence']})"
        if a.sin_publicar and not a.de_verdad:
            print(linea)
            continue
        rc, sal = correr(argv)
        nos = [l.strip() for l in sal.splitlines() if l.strip().startswith("NO ")]
        if not a.de_verdad:
            print(linea + f"; publicar dry: {'all checks ok' if rc == 0 else '; '.join(nos) or sal.strip().splitlines()[-1:]}")
            continue
        if rc:
            fallos.append((x["slug"], "; ".join(nos) or f"publicar dry exit {rc}"))
            print(linea + f"; NOT ARMED, publicar dry: {fallos[-1][1]}")
            continue
        rc, sal = correr(argv + ["--de-verdad"])
        ruta = os.path.join(FLUJOS, f"publicar-una-vez-{x['slug']}.yml")
        if rc or not os.path.exists(ruta):
            fallos.append((x["slug"], f"publicar live exit {rc}: {sal.strip().splitlines()[-1:] }"))
            print(linea + f"; NOT ARMED: {fallos[-1][1]}")
            continue
        escritos.append(ruta)
        print(linea + "; written")
    for s, why in plan["saltos"]:
        print(f"  skip  {s}: {why}")

    # a piece that should have been armed here and was not, due within 24 h, is an alarm too
    for s, why in fallos:
        sale = registro.de_utc(plan["sale"].get(s))
        if sale and sale <= ahora + ALARMA and s not in dict(plan["alarmas"]):
            plan["alarmas"].append((s, why))
    for s, why in plan["alarmas"]:
        print(f"ALARMA {s} (N's time {plan['sale'].get(s)}): no cron within 24 h: {why}")
    print(f"  {len(plan['armar'])} to arm, {len(escritos)} written, {len(plan['saltos'])} skipped, {len(plan['alarmas'])} alarm(s)")

    if a.de_verdad and (escritos or plan["alarmas"]):
        import publicar
        for f in filas_alarma(plan, ahora):
            publicar.anotar_libro(f, LIBRO)
        msg = (f"armar_reels: {len(escritos)} NAOS Reel one-off cron(s)"
               + (f", {len(plan['alarmas'])} alarm(s)" if plan["alarmas"] else "")
               + "\n\n" + "\n".join(f"{x['slug']} {x['cuando']}" for x in plan["armar"] if os.path.join(FLUJOS, f"publicar-una-vez-{x['slug']}.yml") in escritos)
               + "\n\nN, 15-dec-2026: \"Build it, tests first (Recommended)\" (the daily arming step).")
        err = guardar_main(escritos + ([LIBRO] if plan["alarmas"] else []), msg)
        print(f"  main: {err or 'committed and pushed'}")
        if err and err != "nothing to commit":
            return 1
    if fallos and a.de_verdad:
        return 1
    return 2 if plan["alarmas"] else 0


if __name__ == "__main__":
    sys.exit(main())
