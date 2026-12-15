#!/usr/bin/env python3
"""remitente.py: the sender of Hallucinated Alpha's code-made Season 1 pieces, plan v2.1 (channel key deedee, valve PUBLICAR_DEEDEE).

  python3 earn/naos/motor/marcas/remitente.py marcas 2026-12-20                       the slots of a New York date
  python3 earn/naos/motor/marcas/remitente.py dia 2026-12-20 --salida DIR [--datos <contienda>] [--renderers DIR]
          [--suponer-valvula on]                                                    every slot of one New York date, dry
  python3 earn/naos/motor/marcas/remitente.py despertar --objetivo ISO --salida DIR  one slot, dry
  python3 earn/naos/motor/marcas/remitente.py plantillas [--renderers DIR]           each format's renderer and template version
  python3 earn/naos/motor/marcas/remitente.py disparos 2026-12-20 [--desde HH:MM] [--hasta HH:MM] [--intento N] --raiz DIR
  python3 earn/naos/motor/marcas/remitente.py pieza --slug S --donde instagram,facebook --cuando ISO [--hasta-min M] --raiz DIR
          the ticks Claude pushes to main to run the Action (N, 14-dec-2026 ~22:55Z: the line "needs to run from claude
          not from me"; "Tonight and the season (Recommended)"): one file per mark under earn/naos/cola/disparos/
  python3 earn/naos/motor/marcas/remitente.py faltan 2026-12-20                       slots whose window closed unrun (exit 3)
  the Action (.github/workflows/marcas.yml): on a push, ticks checks them and despachar --tick runs each at its minute; a
  slot's run: plan, esperar, carpetas, despertar --objetivo ISO --de-verdad [--ultimo], the commit, then linea --objetivo ISO

Dry by default. Nothing reaches a platform without --de-verdad, and --de-verdad stops unless the valve is on.

The slots (N, 14-dec-2026 ~21:45Z: "Update it to v2"; ~22:04Z, the report card: "Its own post"; n-system
atc/lanzamiento/PLAN-temporada-1.md v2.1; marcas.json). Times are New York, which is EST (UTC-5) all season:
  08:30 (13:30Z)             primera_llamada  First call: Pilot's first real call from the wakes before it (7:05 PM, 3:05 AM,
                                              8:05 AM), with its odds, as logged; or "no call yet". A later call shows in the close
  19:30 (00:30Z next day)    cierre_1v1       The close: the day from the record, from the board made after 7 PM
  Sunday 20:00 (Mon 01:00Z)  semana_1v1       The week's scoreboard
  Sunday 20:30 (Mon 01:30Z)  boleta           Pilot's report card (boleta.py; skipped until it lands)
  08:50 and 16:40 (13:50Z, 21:40Z), Wed 16 Dec to 13 Jan
                             historia_punto   The trade checkpoint Story (historia_punto.py, historias.punto): one Instagram
                                              Story, no caption. N, 15-dec-2026 ~17:10Z, "Yes, all 5 kinds" (D-677, SY-4);
                                              dispatched by .github/workflows/historias-punto.yml

At a slot:
  1. the renderer: the one file in n-system channels/trading-desk/renderers that declares the 1v1 contract for the format,
     a module-level literal CONTRATO_1V1 = {"formato": ..., "carpetas": [...]} (read with ast, never run), or the file
     marcas.json names. None: REFUSED (boleta: skipped while boleta.py has not landed)
  2. the 1v1 files, fresh for the slot (the board made at or after the day's end; for the first call, a real call or Pilot's
     last wake before the slot on record). Stale: in the Action a later checkout tries again; on the last try, REFUSED
  3. the render: the renderer as a CLI, with no credential in its environment; its exit 3 is a refusal
  4. the number check (fails closed; LEEME.md, "The number check"): the sender re-derives every figure it can from the 1v1
     files with its own code and compares it with what the frame draws; any other figure with a digit needs the renderer's
     named source; every figure in the captions, the post text and the title is drawn or given by the files; the frame
     draws the demo line and "Not financial advice. DYOR."; the post text ends with them; a dry render never goes live
  5. the outputs per platform, with the line's own checks (registro, ig.py's caption foot, ffprobe)
  6. a dated queue entry: cola/marcas/<New York date>/<HHMM>-<format>.json (dry: under --salida)
  7. the gate: the valve is on AND a row of si_permanente.json "filas" covers the format at that minute AND the row names
     the template version N approved for it ("plantillas"), which must be this renderer's version. Otherwise no post.
     Until N signs SY-3 no row covers a v2 format, so every piece is held (si_permanente_borrador.json is never read)
  8. live only: one piece per platform in cola/aprobar/<slug>/ with "sintetico": true (N's AI info), aprobar.preparar, one
     row signed "permanente" naming the standing row and the template, staged in the checkout and never posted from here.
     The Action commits them to main, then `linea` dispatches publicar.yml for each, one at a time, Instagram first: the
     line reads the valve, N's rows and main at the minute it posts, and checks the row, the hash and the claim again

Exit codes of despertar and dia: 0 ran (staged for the line, held by the gate, skipped, or nothing due); 3 REFUSED (no
renderer with the 1v1 contract, stale files, the renderer refused, or a check failed); 1 an error. Nothing is staged on 3
or 1. linea and despachar: 0 when every run they dispatched succeeded, else 1.
It never reads the four-desk marcador.json, datos/full or cache_sellado, never runs n-system code in its own process,
and never writes in n-system."""
import argparse, ast, csv, datetime as dt, glob, hashlib, json, math, os, re, shutil, subprocess, sys, time
from zoneinfo import ZoneInfo

AQUI = os.path.dirname(os.path.abspath(__file__))
MOTOR = os.path.dirname(AQUI)
RAIZ = os.path.dirname(MOTOR)  # earn/naos
REPO = os.path.dirname(os.path.dirname(RAIZ))
for _p in (MOTOR, os.path.join(MOTOR, "aprobar"), os.path.join(MOTOR, "instagram"), os.path.join(MOTOR, "youtube")):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import registro  # noqa: E402

NY, UTC, LON = ZoneInfo("America/New_York"), dt.timezone.utc, ZoneInfo("Europe/London")
MARCAS = os.path.join(AQUI, "marcas.json")
SI = os.environ.get("NAOS_SI_PERMANENTE") or os.path.join(AQUI, "si_permanente.json")
COLA_MARCAS = os.path.join(RAIZ, "cola", "marcas")
COLA = os.path.join(RAIZ, "cola", "aprobar")
LIBRO = os.path.join(RAIZ, "medicion", "publicar.csv")
RENDERERS_REL = "earn/content-production-enterprise/channels/trading-desk/renderers"
CONTIENDA_REL = "earn/trading-desk/regimen5/mesa/contienda"

CANAL = "deedee"
VALVULA = "PUBLICAR_DEEDEE"
DEMO = "Demo account, simulated dollars."
AVISO = "Not financial advice. DYOR."
COLA_TEXTO = DEMO + " " + AVISO  # every Season 1 caption ends with this line (plan v2)
PIE_IG = "Link in bio."  # ig.py refuses a Reel or a carousel whose caption lacks "link in bio" (ig.PIE_MIN, D-263)
PROHIBIDO = ("datos/full", "cache_sellado")
CONTRATO = "CONTRATO_1V1"
ARCHIVOS_1V1 = {"marcador": "1v1/marcador_1v1.json", "inicio": "1v1/inicio.json", "regla": "1v1/regla.json",
                "piloto": "piloto/estado.json", "asignador": "asignador/estado.json", "nucleo": "piloto/nucleo.json",
                "cio": "asignador/cio_estado.json"}
DECISIONES = "piloto/decisiones.jsonl"  # never piloto/seco/: a dry run's files never count
HUELLA = (("piloto", "decisiones.jsonl"), ("asignador", "decisiones.jsonl"), ("piloto", "equidad.jsonl"),
          ("asignador", "equidad.jsonl"))  # the record's fingerprint: these raw lines, in this order (cierre_1v1.huella)
MESAS_1V1 = (("piloto", "Pilot"), ("asignador", "Allocator"))
MANGAS = (("rulebook", "Rulebook"), ("twin", "Twin Engine"), ("quick", "Quick"))
PISOS = (("TRIM", 0.125), ("STUN", 0.25), ("K.O.", 0.35))  # contienda envolvente.PARAMS: freno_desde, freno_plano, kill
ACCION = {"take": "take", "skip": "skip", "skip_refused": "skip refused", "own": "own idea"}
SIN_LLAMADA = "no call yet"
MINUS = "−"
# YouTube units of one Short as subir.py logged each DD Short on 23-nov-2026 (cuota-yt-mercury.csv): channels.list 1,
# videos.insert 1, thumbnails.set 50, videos.list 1. videos.insert also counts in its own bucket of 100 a day (cuota_yt.py).
UNIDADES_SHORT = 53
LIMITES = {"meta_24h": 100, "yt_inserts_dia": 100, "yt_unidades_dia": 10_000}
MARGEN_YT = dt.timedelta(minutes=30)  # a Short's publishAt, after the slot's pieces are staged: the line runs one piece at a
# time (publicar.yml's concurrency group), Instagram first, and refuses an upload less than 15 minutes ahead (publicar.MARGEN_YT)
CIFRA = re.compile(r"[−+-]?\$\d(?:[\d,]*\d)?(?:\.\d+)?|[−+-]?\d[\d,]*\.\d+%?|[−+-]?\d+%|\b(?:Day|Week) \d+\b")  # ends on a digit or %


def n_system():
    return os.environ.get("N_SYSTEM") or os.path.join(os.path.dirname(REPO), "n-system")


def renderers_por_defecto():
    return os.environ.get("TD_RENDERERS") or os.path.join(n_system(), RENDERERS_REL)


# ---------- time and the slots ----------

def iso(t):
    return t.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def de_iso(s):
    """A time string as UTC, read the way the renderers read the contest's times (td.hora): '2026-12-10T21:47:28Z',
    '2026-12-10 13:15:12.305953+00:00', '2026-12-15T13:05Z', epoch seconds or milliseconds. None when it cannot be read."""
    if s is None or s == "" or isinstance(s, bool):
        return None
    try:
        if isinstance(s, (int, float)):
            return dt.datetime.fromtimestamp(s / 1000 if s > 1e11 else s, UTC)
        s = str(s).strip().replace(" ", "T")
        if s.endswith("Z"):
            s = s[:-1] + "+00:00"
        if len(s) == 22 and s[16] in "+-":
            s = s[:16] + ":00" + s[16:]
        t = dt.datetime.fromisoformat(s)
    except (ValueError, TypeError, OverflowError, OSError):
        return None
    return (t if t.tzinfo else t.replace(tzinfo=UTC)).astimezone(UTC)


def cargar(ruta):
    with open(ruta, encoding="utf-8") as f:
        return json.load(f)


def en_ny(fecha, hhmm):
    h, m = map(int, hhmm.split(":"))
    return dt.datetime(fecha.year, fecha.month, fecha.day, h, m, tzinfo=NY)


def slots(fecha, cfg):
    """[(HH:MM, format)] of one New York date in the season (marcas.json "slots")."""
    f, tmp = fecha.isoformat(), cfg["temporada"]
    if not (tmp["desde"] <= f <= tmp["hasta"]):
        return []
    out = []
    for s in cfg["slots"]:
        if (s.get("desde") and f < s["desde"]) or (s.get("hasta") and f > s["hasta"]):
            continue
        if s["dias"] == "domingo" and fecha.weekday() != 6:
            continue
        out.append((s["hora"], s["formato"]))
    return sorted(out)


def debidas(t, cfg):
    """The formats due at the minute t (New York)."""
    t = t.astimezone(NY)
    return [f for h, f in slots(t.date(), cfg) if h == t.strftime("%H:%M")]


def marcas_entre(a, b, cfg):
    """[(slot time in New York, format)] with a <= time <= b, oldest first."""
    out, d = [], a.astimezone(NY).date() - dt.timedelta(days=1)
    while d <= b.astimezone(NY).date():
        out += [(en_ny(d, h), f) for h, f in slots(d, cfg) if a <= en_ny(d, h) <= b]
        d += dt.timedelta(days=1)
    return sorted(out)


def clave(t, formato):
    t = t.astimezone(NY)
    return (t.date().isoformat(), t.strftime("%H%M"), formato)


def objetivo(ahora, cfg, hechos=()):
    """The slot a run is for: the oldest slot from tarde_max_min before now to adelanto_min after now that the queue does
    not hold yet (a run may start up to adelanto_min ahead; a late start still finds its slot). None when there is none."""
    r = cfg["reglas"]
    for t, f in marcas_entre(ahora - dt.timedelta(minutes=r["tarde_max_min"]), ahora + dt.timedelta(minutes=r["adelanto_min"]), cfg):
        if clave(t, f) not in hechos:
            return t
    return None


def fin_del_dia(t):
    """The end of the contest day at or before t: 00:00 UTC of t's UTC date (7 PM New York all season)."""
    return t.astimezone(UTC).replace(hour=0, minute=0, second=0, microsecond=0)


def hechos_de_cola(cola_marcas, hoy):
    """(New York date, HHMM, format) of every queue entry of today and yesterday: the Action starts fresh each time, and the
    queue on main is its memory, so a rerun or a late run never repeats a slot."""
    out = set()
    for d in (hoy - dt.timedelta(days=1), hoy):
        for ruta in glob.glob(os.path.join(cola_marcas, d.isoformat(), "*.json")):
            n = os.path.basename(ruta)[:-5].split("-", 1)
            if len(n) == 2:
                out.add((d.isoformat(), n[0], n[1]))
    return out


# ---------- the push trigger: one tick file per mark (N, 14-dec-2026 ~22:55Z: the line "needs to run from claude not
# from me"; then "Tonight and the season (Recommended)") ----------

TICKS_REL = "earn/naos/cola/disparos"
TICKS = os.path.join(REPO, TICKS_REL)
SLUG = re.compile(r"[a-z0-9][a-z0-9-]{2,90}")
DONDE = ("youtube", "instagram", "facebook")  # the line's platforms, in the order a list is written
ESPERA_MAX_MIN = 220  # a GitHub-hosted job runs 6 hours at most: it waits 3 h 40 min at most, then dispatches and watches
LIBRE_MAX_MIN = 60    # and waits for publicar.yml to be free 60 minutes at most (inside the piece's window)
ANTES_MARCA_MIN = 12  # a slot's run is dispatched 12 minutes before it (tools, then the wait), and reads the valve then
ESPERA_SLOT_MAX_MIN = 300  # esperar: a slot's run (or N's own dispatch) waits 5 hours at most, then renders within its 6
IG_ANTES_MIN = 2      # Instagram and Facebook have no native scheduling: publicar.yml is dispatched 2 minutes before the time
YT_ANTES_H = 24       # YouTube schedules itself (publishAt = N's approved time): the upload goes when the tick lands, a day ahead at most
YT_LIMITE_MIN = 20    # and no later than 20 minutes before (the line refuses under 15, publicar.MARGEN_YT)
HASTA_MAX_MIN = 60    # a piece is never dispatched more than an hour after its time, like a slot (no back-fill)
INTENTOS = range(1, 10)
CAMPOS_PIEZA = {"tipo", "canal", "slug", "donde", "cuando", "desde_utc", "hasta_utc"}


def donde_de(s):
    """The line's platform list, written one way: 'youtube', 'instagram', 'facebook' or 'instagram,facebook' (Facebook posts
    after Instagram in the same run). YouTube goes alone: it schedules itself. None for anything else."""
    p = [x.strip() for x in str(s or "").split(",") if x.strip()]
    if not p or len(set(p)) != len(p) or any(x not in DONDE for x in p) or ("youtube" in p and len(p) > 1):
        return None
    return ",".join(sorted(p, key=DONDE.index))


def ruta_tick(t, nombre, raiz=None):
    """earn/naos/cola/disparos/<New York date>/<HHMM>-<name>.json: the format for a slot, <slug>-<platforms> for a piece."""
    t = t.astimezone(NY)
    return os.path.join(raiz or TICKS, t.strftime("%Y-%m-%d"), f"{t.strftime('%H%M')}-{nombre}.json")


def nombre_pieza(slug, donde):
    return f"{slug}-{donde.replace(',', '-')}"


def _intento(tick, intento):
    if intento != 1:  # a second try is the same file with "intento": 2 (a modified file runs again); a first try has no key
        tick["intento"] = intento
    return tick


def tick_marca(t, formato, cfg, intento=1):
    """The tick of one sender slot: from the slot to tarde_max_min after it."""
    t = t.astimezone(UTC)
    return _intento({"tipo": "marca", "formato": formato, "marca_utc": iso(t), "desde_utc": iso(t),
                     "hasta_utc": iso(t + dt.timedelta(minutes=cfg["reglas"]["tarde_max_min"]))}, intento)


def tick_pieza(slug, donde, cuando, hasta_min=60, intento=1):
    """The tick of one room piece N approved in the batch (its approval row and hash are the line's). Instagram, Facebook:
    publicar.yml is dispatched 2 minutes before cuando and never more than hasta_min after it. YouTube: dispatched when the
    tick lands (a day ahead at most) and no later than 20 minutes before cuando, since the upload carries publishAt."""
    cuando = cuando.astimezone(UTC)
    if donde == "youtube":
        desde, hasta = cuando - dt.timedelta(hours=YT_ANTES_H), cuando - dt.timedelta(minutes=YT_LIMITE_MIN)
    else:
        desde, hasta = cuando - dt.timedelta(minutes=IG_ANTES_MIN), cuando + dt.timedelta(minutes=hasta_min)
    return _intento({"tipo": "pieza", "canal": CANAL, "slug": slug, "donde": donde, "cuando": iso(cuando),
                     "desde_utc": iso(desde), "hasta_utc": iso(hasta)}, intento)


def escribir_tick(ruta, tick):
    """Deterministic bytes (sorted keys, no clock, no author): a second pusher writing the same tick has nothing to commit,
    so nothing runs twice."""
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    with open(ruta, "w", encoding="utf-8") as f:
        f.write(json.dumps(tick, sort_keys=True, indent=1, ensure_ascii=True) + "\n")
    return ruta


def leer_tick(ruta, cfg, ahora, raiz_repo=REPO):
    """(the Action's matrix item, '') or (None, why). Refused: a tick that is not where its time and name put it, names no
    v2 slot or no piece, is not byte for byte what the writer writes, or whose window is past or more than 5.5 hours ahead."""
    raiz_ticks = os.path.join(raiz_repo, TICKS_REL)
    rel = os.path.relpath(os.path.abspath(ruta), raiz_repo).replace(os.sep, "/")
    if not rel.startswith(TICKS_REL + "/") or ".." in rel.split("/"):
        return None, f"{rel}: not under {TICKS_REL}"
    try:
        with open(ruta, encoding="utf-8") as fh:
            crudo = fh.read()
        x = json.loads(crudo)
    except (OSError, ValueError) as e:
        return None, f"{rel}: unreadable ({type(e).__name__})"
    if not isinstance(x, dict):
        return None, f"{rel}: not a JSON object"
    intento = x.get("intento", 1)
    if isinstance(intento, bool) or not isinstance(intento, int) or intento not in INTENTOS:
        return None, f"{rel}: intento is a whole number from 2 to 9 (no key on a first try)"
    if x.get("tipo") == "marca":
        f, t = x.get("formato"), de_iso(x.get("marca_utc"))
        if f not in cfg["formatos"] or not t or f not in debidas(t, cfg):
            return None, f"{rel}: names no v2 slot of marcas.json"
        debe_ser, nombre = tick_marca(t, f, cfg, intento), f
        item = {"tipo": "marca", "formato": f, "marca_utc": iso(t)}
    elif x.get("tipo") == "pieza":
        slug, donde, t = str(x.get("slug") or ""), donde_de(x.get("donde")), de_iso(x.get("cuando"))
        hasta = de_iso(x.get("hasta_utc"))
        if set(x) - {"intento"} != CAMPOS_PIEZA or x.get("canal") != CANAL or not SLUG.fullmatch(slug) or donde != x.get("donde") \
                or not t or not hasta:
            return None, (f"{rel}: a piece tick has exactly {', '.join(sorted(CAMPOS_PIEZA))}, canal {CANAL}, a slug (a-z, 0-9, -) "
                          "and youtube, instagram, facebook or instagram,facebook")
        hasta_min = round((hasta - t).total_seconds() / 60)
        if donde != "youtube" and not 1 <= hasta_min <= HASTA_MAX_MIN:
            return None, f"{rel}: a piece goes no later than {HASTA_MAX_MIN} minutes after its time"
        debe_ser, nombre = tick_pieza(slug, donde, t, hasta_min, intento), nombre_pieza(slug, donde)
        item = {"tipo": "pieza", "slug": slug, "donde": donde, "cuando": iso(t)}
    else:
        return None, f"{rel}: tipo must be marca or pieza"
    if x != debe_ser or crudo != json.dumps(debe_ser, sort_keys=True, indent=1, ensure_ascii=True) + "\n":
        return None, f"{rel}: not the tick remitente.py writes for it (remitente.py disparos or pieza); nothing ran"
    debe = ruta_tick(t, nombre, raiz_ticks)
    if os.path.abspath(ruta) != os.path.abspath(debe):
        return None, f"{rel}: misnamed; it belongs at {os.path.relpath(debe, raiz_repo)}"
    desde, hasta = de_iso(x["desde_utc"]), de_iso(x["hasta_utc"])
    disparo = desde - dt.timedelta(minutes=ANTES_MARCA_MIN) if item["tipo"] == "marca" else desde
    if ahora > hasta:
        return None, f"{rel}: too late, its window closed {iso(hasta)}; never back-filled"
    if disparo - ahora > dt.timedelta(minutes=ESPERA_MAX_MIN):
        return None, f"{rel}: too early, it would wait more than {ESPERA_MAX_MIN} minutes (a job runs 6 hours at most)"
    item.update(clave=f"{t.astimezone(NY):%Y-%m-%d-%H%M}-{nombre}", disparo_utc=iso(disparo), hasta_utc=iso(hasta),
                intento=intento, ruta=rel)
    return item, ""


def faltan(fecha, cfg, cola_marcas, ahora):
    """The slots of a New York date whose window has closed with no queue entry on main: the misses to report."""
    hechos = hechos_de_cola(cola_marcas, fecha + dt.timedelta(days=1))
    out = []
    for h, fm in slots(fecha, cfg):
        t = en_ny(fecha, h)
        if clave(t, fm) not in hechos and ahora > t + dt.timedelta(minutes=cfg["reglas"]["tarde_max_min"]):
            out.append((t, fm))
    return out


# ---------- the renderers and the 1v1 contract ----------

def declaracion(ruta):
    """The literal CONTRATO_1V1 = {...} of a renderer file (read with ast, never run), or None."""
    try:
        with open(ruta, encoding="utf-8") as f:
            arbol = ast.parse(f.read(), filename=ruta)
    except (OSError, SyntaxError, ValueError):
        return None
    for n in arbol.body:
        if isinstance(n, ast.Assign) and any(isinstance(x, ast.Name) and x.id == CONTRATO for x in n.targets):
            try:
                v = ast.literal_eval(n.value)
            except ValueError:
                return None
            return v if isinstance(v, dict) else None
    return None


def formatos_de(dcl):
    return list(dcl.get("formatos") or ([dcl["formato"]] if dcl.get("formato") else []))


def renderer_de(formato, renderers, nombre=None):
    """(path, declaration, '') of the one renderer that declares the 1v1 contract for the format (only the file marcas.json
    names, when it names one); else (None, None, why)."""
    if not os.path.isdir(renderers):
        return None, None, f"renderer missing: no renderers folder at {renderers}"
    if nombre and not os.path.isfile(os.path.join(renderers, nombre)):
        return None, None, f"renderer missing: {nombre} has not landed in {RENDERERS_REL}"
    hay = []
    for p in sorted(glob.glob(os.path.join(renderers, nombre or "*.py"))):
        dcl = declaracion(p)
        if dcl and formato in formatos_de(dcl):
            hay.append((p, dcl))
    if not hay:
        return None, None, (f"renderer missing: no file in {RENDERERS_REL} declares {CONTRATO} for {formato!r} (the 1v1 "
                            "contract, marcas/LEEME.md)" if not nombre else
                            f"renderer missing: {nombre} does not declare {CONTRATO} for {formato!r} (marcas/LEEME.md)")
    if len(hay) > 1:
        return None, None, f"two renderers declare {formato!r}: {', '.join(os.path.basename(p) for p, _ in hay)}"
    return hay[0][0], hay[0][1], ""


def carpeta_valida(c):
    """A folder a renderer may ask the Action to check out: n-system relative, under the rooms or the contest folder, never
    datos/full or cache_sellado."""
    c = str(c).strip().strip("/")
    return (bool(re.fullmatch(r"earn/[A-Za-z0-9._/-]+", c)) and ".." not in c.split("/") and not any(x in c for x in PROHIBIDO)
            and (c.startswith("earn/content-production-enterprise/") or c.startswith(CONTIENDA_REL + "/")))


def carpetas(cfg, renderers):
    """The n-system folders the Action checks out: marcas.json's own list plus what the 1v1 renderers declare."""
    out, malas = list(cfg["n_system"]["carpetas"]), []
    for p in sorted(glob.glob(os.path.join(renderers, "*.py"))):
        dcl = declaracion(p)
        for c in (dcl or {}).get("carpetas") or []:
            if not carpeta_valida(c):
                malas.append(f"{os.path.basename(p)}: {c}")
            elif c.strip().strip("/") not in out:
                out.append(c.strip().strip("/"))
    return out, malas


FUERA_DE_PLANTILLA = ("__pycache__", ".trabajo", "node_modules", "salidas", "fixtures", "muestras")


def raiz_de(renderers):
    return os.path.abspath(os.path.join(renderers, *[".."] * len(RENDERERS_REL.split("/"))))


def importados(ruta, renderers, vistos=None):
    """The renderers-folder modules a renderer imports, at any depth (read with ast, never run): cierre.py brings
    cierre_1v1.py, td_1v1.py and td.py."""
    vistos = vistos if vistos is not None else {os.path.abspath(ruta)}
    try:
        with open(ruta, encoding="utf-8") as f:
            arbol = ast.parse(f.read(), filename=ruta)
    except (OSError, SyntaxError, ValueError):
        return []
    nombres = set()
    for n in ast.walk(arbol):
        if isinstance(n, ast.Import):
            nombres |= {a.name.split(".")[0] for a in n.names}
        elif isinstance(n, ast.ImportFrom) and n.module and not n.level:
            nombres.add(n.module.split(".")[0])
    out = []
    for m in sorted(nombres):
        p = os.path.abspath(os.path.join(renderers, m + ".py"))
        if os.path.isfile(p) and p not in vistos:
            vistos.add(p)
            out += [p] + importados(p, renderers, vistos)
    return out


def archivos_plantilla(ruta, dcl, renderers, raiz=None):
    """The files that make the template (code, look, words, sound; never data): the renderer and every renderers-folder
    module it imports, the *.json words at the top of the renderers folder, comun/, escenas/, arcade/ and s1/ (the pinned
    look), or the contract's own "plantilla" list (paths relative to the renderers folder), plus every folder it declares
    outside the contest folder. The contract's "plantilla_fuera" (n-system relative files or folders, each inside one of its
    own "carpetas") replaces those folders when every entry is valid: a folder that also holds a day's data or another room's
    work (historias/plan/, arte/semana-1/) would otherwise move the version N approved every day. Any invalid entry: the
    whole folders count, as before (it fails closed: a changed version is held for N)."""
    raiz = raiz or raiz_de(renderers)
    if dcl.get("plantilla"):
        bases = [ruta] + [os.path.join(renderers, p) for p in dcl["plantilla"] if ".." not in str(p).split("/")]
    else:
        bases = [ruta] + importados(ruta, renderers) + sorted(glob.glob(os.path.join(renderers, "*.json")))
        bases += [os.path.join(renderers, x) for x in ("comun", "escenas", "arcade", "s1")]
    propias = [c.strip().strip("/") for c in dcl.get("carpetas") or []
               if carpeta_valida(c) and not c.strip().strip("/").startswith(CONTIENDA_REL)]
    fuera = [str(x).strip().strip("/") for x in dcl.get("plantilla_fuera") or []]
    if fuera and all(carpeta_valida(x) and any(x == c or x.startswith(c + "/") for c in propias) for x in fuera):
        bases += [os.path.join(raiz, x) for x in fuera]
    else:
        bases += [os.path.join(raiz, c) for c in propias]
    out = []
    for b in bases:
        if os.path.isfile(b):
            out.append(b)
            continue
        for d, subs, archivos in os.walk(b):
            subs[:] = sorted(s for s in subs if s not in FUERA_DE_PLANTILLA and not s.startswith("."))
            out += [os.path.join(d, a) for a in sorted(archivos) if not a.startswith(".") and not a.endswith(".pyc")]
    return list(dict.fromkeys(out))


def version_plantilla(ruta, dcl, renderers, raiz=None):
    """The template's version: sha256 over its files' paths (relative to n-system) and contents, first 12 hex digits. The
    same commit gives the same version in the Action and in a session."""
    raiz = raiz or raiz_de(renderers)
    h = hashlib.sha256()
    for a in archivos_plantilla(ruta, dcl, renderers, raiz):
        h.update(os.path.relpath(a, raiz).replace(os.sep, "/").encode() + b"\0")
        with open(a, "rb") as f:
            h.update(hashlib.sha256(f.read()).digest())
    return h.hexdigest()[:12]


ENTORNO_RENDER = {"PATH", "HOME", "USER", "LANG", "LANGUAGE", "TZ", "TMPDIR", "TMP", "TEMP", "SHELL", "TERM", "DISPLAY",
                  "NODE_PATH", "NODE_OPTIONS", "NODE_EXTRA_CA_CERTS", "PLAYWRIGHT_BROWSERS_PATH", "CHROME_PATH", "CHROME_BIN",
                  "SSL_CERT_FILE", "SSL_CERT_DIR", "REQUESTS_CA_BUNDLE", "CURL_CA_BUNDLE", "FONTCONFIG_PATH", "FONTCONFIG_FILE",
                  "PYTHONUNBUFFERED", "PYTHONIOENCODING", "CI", "GITHUB_ACTIONS", "RUNNER_TEMP", "N_SYSTEM",
                  "HTTP_PROXY", "HTTPS_PROXY", "NO_PROXY", "http_proxy", "https_proxy", "no_proxy"}
SECRETO = re.compile(r"TOKEN|SECRET|PASS|KEY|OAUTH|CREDENTIAL|PRIVATE|LECTURA|AUTH", re.I)


def entorno_render():
    """The renderer's environment (it is n-system code): only what a render needs (an allowlist), never a credential,
    a token or a channel secret, even under an allowed name."""
    e = {k: v for k, v in os.environ.items() if (k in ENTORNO_RENDER or k.startswith(("LC_", "XDG_", "TD_"))) and not SECRETO.search(k)}
    e["PYTHONDONTWRITEBYTECODE"] = "1"
    return e


def orden_render(ruta, formato, t, datos, salida, cfg, video, py=None):
    """The renderer CLI: --datos --ahora --salida, the format's own arguments from marcas.json, --sin-video when no MP4 is wanted."""
    f = cfg["formatos"][formato]
    valores = {"ahora": iso(t), "fin_dia": iso(fin_del_dia(t))}
    argv = [py or sys.executable, ruta, "--datos", datos, "--ahora", iso(t), "--salida", salida]
    argv += [str(x).format(**valores) for x in f.get("argumentos") or []]
    return argv + ([] if video else ["--sin-video"])


def renderizar(argv, salida, correr=subprocess.run):
    """{'rc', 'rechazo' or 'error', 'numeros' (path), 'id'}. Exit 3 is the renderer's refusal: no post."""
    os.makedirs(salida, exist_ok=True)
    try:
        r = correr(argv, capture_output=True, text=True, timeout=1200, env=entorno_render())
    except subprocess.TimeoutExpired:
        return {"rc": -1, "error": "the renderer ran past 20 minutes"}
    out = {"rc": r.returncode}
    if r.returncode == 3:
        out["rechazo"] = next((l[len("REFUSED:"):].strip() for l in (r.stdout or "").splitlines() if l.startswith("REFUSED:")),
                              ((r.stderr or "").strip().splitlines() or ["refused"])[-1][:300])
        return out
    if r.returncode:
        out["error"] = ((r.stderr or r.stdout or "").strip().splitlines() or ["?"])[-1][:300]
        return out
    nj = sorted(glob.glob(os.path.join(salida, "*.numeros.json")), key=os.path.getmtime)
    if not nj:
        out["error"] = "the renderer wrote no numeros.json"
        return out
    out["numeros"] = nj[-1]
    out["id"] = os.path.basename(nj[-1])[: -len(".numeros.json")]
    return out


# ---------- the 1v1 files (read only) ----------

def seguro(ruta):
    r = ruta.replace(os.sep, "/")
    if any(x in r for x in PROHIBIDO) or "/seco/" in r:
        raise ValueError(f"never read: {ruta}")
    return ruta


def leer_jsonl(ruta):
    out = []
    try:
        with open(ruta, encoding="utf-8") as f:
            for l in f:
                try:
                    out.append(json.loads(l))
                except ValueError:
                    continue
    except OSError:
        pass
    return out


def leer_1v1(datos):
    """The 1v1 files the sender reads, under the contest folder: never the four-desk marcador.json."""
    d = {}
    for k, rel in ARCHIVOS_1V1.items():
        try:
            d[k] = cargar(seguro(os.path.join(datos, rel)))
        except (OSError, ValueError):
            d[k] = None
    d["decisiones"] = leer_jsonl(seguro(os.path.join(datos, DECISIONES)))
    d["decisiones_asignador"] = leer_jsonl(seguro(os.path.join(datos, "asignador", "decisiones.jsonl")))
    d["postmortems"] = leer_jsonl(seguro(os.path.join(datos, "piloto", "postmortems.jsonl")))
    d["equidad"], d["envios"], d["crudo"], d["fills"] = {}, {}, {}, {}
    for k, _ in MESAS_1V1:
        d["fills"][k] = leer_jsonl(seguro(os.path.join(datos, k, "fills.jsonl")))  # the Story checkpoint; never <desk>/seco/
        lin = []
        for x in leer_jsonl(seguro(os.path.join(datos, k, "equidad.jsonl"))):
            h = de_iso(x.get("hora")) if x.get("hora") else None
            if h is not None and x.get("equity") is not None:
                lin.append((h, float(x["equity"])))
        d["equidad"][k] = sorted(lin, key=lambda z: z[0])
        d["envios"][k] = leer_jsonl(seguro(os.path.join(datos, k, "envios.jsonl")))
    for k, f in HUELLA:
        try:
            with open(seguro(os.path.join(datos, k, f)), encoding="utf-8") as h:
                d["crudo"][f"{k}/{f}"] = h.read().splitlines()
        except OSError:
            d["crudo"][f"{k}/{f}"] = None
    return d


def inicio_temporada(d):
    i = d.get("inicio") or {}
    return de_iso((i.get("temporada") or {}).get("inicio") or (d.get("marcador") or {}).get("inicio") or "")


def llamadas_reales(decisiones, desde, hasta):
    """Pilot's real calls (rows tipo "agent": a take, a skip, a refused skip or its own idea; never a default or a plan),
    with desde <= hora < hasta, in the file's order (the order the tick logged them): the first is the day's first call."""
    out = []
    for x in decisiones:
        h = de_iso(x.get("hora")) if x.get("tipo") == "agent" else None
        if h and desde <= h < hasta:
            out.append(x)
    return out


def dia_de(t, ini):
    """(Day n that holds t, its start): Day n runs 24 hours from the season start plus n - 1 days (primera.py's clock)."""
    n = math.floor((t.astimezone(UTC) - ini).total_seconds() / 86400) + 1
    return n, ini + dt.timedelta(days=n - 1)


def dia_del_cierre(fin, ini):
    """The day whose close is fin (td_1v1.dia_de of the second before it)."""
    return math.ceil(((fin - dt.timedelta(seconds=1)) - ini).total_seconds() / 86400 - 1e-9)


def despertares(desde, hasta, cfg):
    """Pilot's wake keys ("2026-12-15T13:05Z", contienda nucleo.json slots_hechos) with desde < wake <= hasta."""
    out, d = [], desde.date()
    while d <= hasta.date():
        for h in cfg["reglas"]["despertares_piloto_utc"]:
            w = dt.datetime.combine(d, dt.time(int(h[:2]), int(h[3:])), UTC)
            if desde < w <= hasta:
                out.append(w.strftime("%Y-%m-%dT%H:%MZ"))
        d += dt.timedelta(days=1)
    return out


def frescura(formato, t, d, cfg):
    """('', False) when the 1v1 files can carry the piece at slot t; else (why, whether a later checkout may fix it)."""
    if not inicio_temporada(d):
        return "the 1v1 has not started: no 1v1/inicio.json", True
    fin = fin_del_dia(t)
    if formato in ("cierre_1v1", "semana_1v1", "boleta"):
        m = d.get("marcador") or {}
        h = de_iso(m.get("hora") or "")
        tope = cfg["reglas"]["cierre_tope_min" if formato == "cierre_1v1" else "semana_tope_min"]
        if not h:
            return "stale: no 1v1/marcador_1v1.json", True
        if h < fin:
            return f"stale: the board was made {iso(h)}, before the day's end {iso(fin)}", True
        if h > fin + dt.timedelta(minutes=tope):
            return f"stale: the board was made {iso(h)}, more than {tope} minutes after the day's end", False
        if not set((m.get("mesas") or {}).keys()) >= {k for k, _ in MESAS_1V1}:
            return "the board has no row for Pilot or Allocator", False
        return "", False
    if formato == "primera_llamada":
        _, t0 = dia_de(t, inicio_temporada(d))
        if llamadas_reales(d.get("decisiones") or [], t0, t.astimezone(UTC)):
            return "", False  # the first real call is on record: a later wake cannot come before it
        w = despertares(t0, t.astimezone(UTC), cfg)
        hechos = set((d.get("nucleo") or {}).get("slots_hechos") or [])
        if w and w[-1] not in hechos:
            return f"stale: Pilot's {w[-1][11:]} wake is not on record yet (piloto/nucleo.json), so 'no call yet' cannot be told", True
        return "", False
    if formato == "historia_punto":
        tope = cfg["reglas"].get("punto_edad_max_min", 90)
        for k, nombre in MESAS_1V1:
            lin = [h for h, _ in (d.get("equidad") or {}).get(k) or [] if h <= t.astimezone(UTC)]
            if not lin:
                return f"stale: {nombre} has no equity row at or before the slot", True
            edad = (t.astimezone(UTC) - lin[-1]).total_seconds() / 60
            if edad > tope:
                return f"stale: {nombre}'s newest equity row ({iso(lin[-1])}) is {edad:.0f} min old at the slot (over {tope})", True
        return "", False
    return f"unknown format {formato!r}", False


def ventana_punto(t, cfg=None):
    """Where a Story checkpoint's window starts: the previous historia_punto slot of the same New York date, else the 7 PM
    New York close (00:00Z) before it (historias.plan: desde = prev_punto or cierre_antes)."""
    cfg = cfg or cargar(MARCAS)
    t = t.astimezone(NY)
    antes = [en_ny(t.date(), h) for h, f in slots(t.date(), cfg) if f == "historia_punto" and en_ny(t.date(), h) < t]
    return max(antes).astimezone(UTC) if antes else fin_del_dia(t)


def hora_punto(d, t):
    """The newest equity row of either desk at or before the slot: the time of the checkpoint's figures."""
    hs = [h for k, _ in MESAS_1V1 for h, _ in (d.get("equidad") or {}).get(k) or [] if h <= t.astimezone(UTC)]
    return max(hs) if hs else None


# ---------- the strings the frame may draw (own formatters, copied from the renderers' rules: the check never runs their code) ----------

def usd(x, dec=2):
    """$1,034.20, −$12.00 (as td.usd)."""
    return (MINUS if round(x, dec) < 0 else "") + f"${abs(x):,.{dec}f}"


def usd_s(x, dec=2):
    """+$4.10, −$4.10, $0.00 (as td.usd_s)."""
    r = round(x, dec)
    if r == 0:
        return f"${0:.{dec}f}"
    return ("+" if r > 0 else MINUS) + f"${abs(r):,.{dec}f}"


def pct_s(x, dec=2):
    """+1.23%, −1.23%, 0.00% (x in percent, as td.pct_s)."""
    r = round(x, dec)
    if r == 0:
        return f"{0:.{dec}f}%"
    return ("+" if r > 0 else MINUS) + f"{abs(r):.{dec}f}%"


def precio(x):
    """48,332.04 / 440.75 / 0.7761 / 0.04716 (as td.precio)."""
    a = abs(x)
    dec = 2 if a >= 100 else 3 if a >= 10 else 4 if a >= 0.1 else 5
    return f"{x:,.{dec}f}".replace("-", MINUS)


def px_frame(x):
    """A price as the first call draws it (arcade_s1.px_frame, LOOK-codigo.md): 92,610 / 186.42 / 0.1843."""
    v = float(x)
    a = abs(v)
    if a >= 1000:
        return f"{v:,.0f}"
    if a >= 1:
        return f"{v:,.2f}"
    if a == 0:
        return "0"
    return f"{v:.{3 - math.floor(math.log10(a))}f}"


def pct_entero(x):
    """0.58 -> 58%."""
    return f"{100 * float(x):.0f}%"


def pct_firmado(x, dec=1):
    """-0.064 -> -6.4% (arcade_s1.pct_firmado: an ASCII minus), 0 -> 0%."""
    r = round(100 * float(x), dec)
    return "0%" if r == 0 else ("+" if r > 0 else "-") + f"{abs(r):.{dec}f}%"


def activo(inst):
    return str(inst or "").replace("-USDT-SWAP", "").replace("-USDT", "")


def _h12(x):
    return x.strftime("%I:%M %p").lstrip("0").replace(":00", "")


def hora_vista(d, con_dia=True, londres=True):
    """'Tue 15 Dec · 3:08 AM ET · 8:08 AM London' (as td.hora_vista)."""
    n = d.astimezone(NY)
    t = _h12(n) + " ET"
    if londres:
        l = d.astimezone(LON)
        if l.hour == 0 and l.minute == 0 and l.date() != n.date():
            t += " · midnight London"
        else:
            t += " · " + _h12(l) + (" " + l.strftime("%a") if l.date() != n.date() else "") + " London"
    return (n.strftime("%a ") + str(n.day) + n.strftime(" %b · ") + t) if con_dia else t


def reloj_txt(t):
    """'3:05 AM ET' (arcade_s1.reloj_txt)."""
    n = t.astimezone(NY)
    return f"{n.hour % 12 or 12}:{n.minute:02d} {'AM' if n.hour < 12 else 'PM'} ET"


def fecha_frame(t):
    """'TUE 15 DEC' (the New York date)."""
    n = t.astimezone(NY)
    return f"{n.strftime('%a').upper()} {n.day} {n.strftime('%b').upper()}"


def formas_hora(*ts):
    out = set()
    for t in ts:
        if t:
            out.add(reloj_txt(t))
            out |= {hora_vista(t, c, l) for c in (True, False) for l in (True, False)}
    return out


def formas_caida(x):
    """A fall (a fraction) as a frame may write it: 3.2%, 3.21%, −3.2%, −3.21%."""
    p = 100 * float(x)
    return {pct_s(-p), pct_s(-p, 1), f"{p:.2f}%", f"{p:.1f}%"}


def formas_num(x, decs=(2,)):
    x = float(x)
    out = set()
    for k in decs:
        out |= {f"{x:+.{k}f}", f"{x:.{k}f}"}
    return out


def lado(x):
    return "long" if float(x.get("lado") or 0) > 0 else "short"


def texto_llamada(x):
    return f"{ACCION.get(x.get('accion'), x.get('accion'))} {activo(x.get('inst'))} {lado(x)}"


def odds(p):
    return "n/a" if p is None else pct_entero(p)


SI_NO = {True: {"hit", "win", "won", "right", "yes"}, False: {"miss", "loss", "lost", "wrong", "no"}}
FRENO_FORMAS = {None: {"none", "no brake", "-"}, "TRIM": {"TRIM"}, "STUN": {"STUN"}, "K.O.": {"K.O.", "KO"}}


# ---------- the facts of one slot, from the 1v1 files ----------

def veredicto(d):
    """(the board's call per unit of risk, as the frame may word it; the desk it names or None): the rule N picked
    (marcador ganador.regla, else 1v1/regla.json), else the 'desk' rule, and that duel's verdict (td_1v1.leer_dia)."""
    m = d.get("marcador") or {}
    regla = (m.get("ganador") or {}).get("regla") or (d.get("regla") or {}).get("regla") or "desk"
    du = (m.get("candidatos") or {}).get(regla) or m.get("duelo") or {}
    v = du.get("veredicto")
    if v in ("A", "B") and du.get(v) in dict(MESAS_1V1):
        nombre = dict(MESAS_1V1)[du[v]]
        return {f"{nombre} ahead", f"{nombre} leads"}, du[v]
    if v == "too close to call":
        return {"too close to call"}, None
    if v == "too early":
        return {"too early", "too early to call"}, None
    return {"no call yet", "n/a"}, None


def equity_en(lin, t):
    prev = None
    for h, e in lin:
        if h > t:
            break
        prev = e
    return prev


def caida_hasta(lin, t):
    pico = ult = None
    for h, e in lin:
        if h > t:
            break
        pico = e if pico is None else max(pico, e)
        ult = e
    return max(0.0, 1.0 - ult / pico) if pico and ult is not None else None


def mesa_dia(d, k, fin, ini):
    """One desk at the close fin, as td_1v1.leer_dia reads it: equity, the day's change (against the previous close's tick),
    the fall from the season high (its envelope, else its equity lines), the brake, the orders sent that day."""
    f = d["marcador"]["mesas"][k]
    est = d.get(k) or {}
    lin = [(h, e) for h, e in (d.get("equidad") or {}).get(k) or [] if h >= ini - dt.timedelta(seconds=120)]
    eq = float(f["equity"])
    base = float(f.get("base") or est.get("equity_inicio") or 1000.0)
    ref = fin - dt.timedelta(days=1)
    r0 = equity_en(lin, ref + dt.timedelta(minutes=15)) if ref > ini else None
    e_ref = r0 if r0 is not None else base
    caida = (est.get("envolvente") or {}).get("caida_temporada")
    if caida is None:
        caida = caida_hasta(lin, fin + dt.timedelta(hours=2))
    caida = float(caida or 0.0)
    banda = "K.O." if est.get("muerto") else next((n for n, p in sorted(PISOS, key=lambda x: -x[1]) if caida >= p - 1e-12), None)
    t0 = fin - dt.timedelta(days=1)
    ordenes = sum(1 for x in (d.get("envios") or {}).get(k) or []
                  if x.get("accion") == "enviar" and de_iso(x.get("hora")) and t0 <= de_iso(x.get("hora")) < fin)
    return {"equity": eq, "base": base, "usd": float(f.get("usd", eq - base)), "ret": float(f.get("ret", eq / base - 1)),
            "dia": eq / e_ref - 1 if e_ref else 0.0, "caida": caida, "banda": banda, "menos_g1": f.get("desk_menos_g1_usd"),
            "ordenes": ordenes, "caida_max": float(f.get("caida_max") or 0.0), "rpc": f.get("ret_por_caida")}


def hora_slot(k):
    """A wake key '2026-12-15T13:05Z' as UTC."""
    try:
        return dt.datetime.strptime(str(k), "%Y-%m-%dT%H:%MZ").replace(tzinfo=UTC)
    except ValueError:
        return de_iso(k)


def huella(d, fin):
    """The record's fingerprint (cierre_1v1.huella): sha256 over the raw lines of both desks' decisiones.jsonl, then both
    equidad.jsonl, whose hora is before the close, in file order. First 12 hex digits."""
    h = hashlib.sha256()
    for k, f in HUELLA:
        for l in (d.get("crudo") or {}).get(f"{k}/{f}") or []:
            try:
                t = de_iso(json.loads(l).get("hora"))
            except (ValueError, AttributeError):
                continue
            if t is not None and t < fin:
                h.update(l.encode() + b"\n")
    return h.hexdigest()[:12]


def pesos_del_dia(d, t0, fin):
    """Allocator's weights the close shows: its first accepted CIO row of the day (asignador/decisiones.jsonl), else the
    weights in force (cio_estado.json vigente)."""
    for x in d.get("decisiones_asignador") or []:
        h = de_iso(x.get("hora"))
        if x.get("tipo") == "cio" and x.get("ok") and h and t0 <= h < fin:
            return {k: float((x.get("pesos") or {}).get(k, 1.0)) for k, _ in MANGAS}
    vig = (d.get("cio") or {}).get("vigente") or {}
    return {k: float(vig.get(k, 1.0)) for k, _ in MANGAS}


def semana_de(fin, ini):
    n = dia_del_cierre(fin, ini)
    return n, (n - 1) // 7 + 1


class Hechos:
    """What the frame may draw at one slot: label (any alias, compared without case) -> the strings allowed, word or figure;
    what it must draw; the day and the week a text may name; per-row facts (the report card's postmortem rows)."""

    def __init__(self):
        self.E, self.R, self.dias, self.semanas, self.filas, self.patrones = {}, [], set(), set(), {}, []
        self.cerrados = []  # label patterns the files must give: a label that matches one and is not in E fails

    def pon(self, etiquetas, valores, palabra=False, req=False):
        etiquetas = (etiquetas,) if isinstance(etiquetas, str) else tuple(etiquetas)
        vals = {valores} if isinstance(valores, str) else {str(v) for v in valores}
        for e in etiquetas:
            self.E[clave_etq(e)] = (vals, palabra)
        if req:
            self.R.append([(clave_etq(e),) for e in etiquetas])

    def todos(self):
        out = set()
        for vals, palabra in self.E.values():
            if not palabra:
                out |= vals
        for f in self.filas.values():
            for vals, palabra in f.values():
                if not palabra:
                    out |= vals
        return out


def hora12(t):
    """'8:12 AM' (historias.h12: the New York time, no zone)."""
    n = t.astimezone(NY)
    return f"{n.hour % 12 or 12}:{n.minute:02d} {'AM' if n.hour < 12 else 'PM'}"


ETQ_FILL = re.compile(r"^(pilot|allocator) (bought|sold) .+, average fill price$")


def esperado_punto(t, d, H, ini):
    """The Story checkpoint's facts (historias.punto, re-derived with the sender's own code): per desk the newest equity row
    at or before the slot; its percent against the last row at or before the 7 PM New York close (00:00Z) of that row's UTC
    day, or against its capital when that close is the season start; the season high from the season start and the fall
    from it; the orders filled with ts in (window start, slot], one per ordId at its volume-weighted price. Then the time of
    the newest row read and the window start, New York time. A fill price the files do not give fails (ETQ_FILL)."""
    t = t.astimezone(UTC)
    desde = ventana_punto(t)
    a, b = int(desde.timestamp() * 1000), int(t.timestamp() * 1000)
    inicio = d.get("inicio") or {}
    ultimo = None
    H.cerrados.append(ETQ_FILL)
    for k, nombre in MESAS_1V1:
        lin = [(h, e) for h, e in (d.get("equidad") or {}).get(k) or [] if h <= t]
        if not lin:
            raise ValueError(f"{nombre}: no equity row at or before {iso(t)}")
        h, eq = lin[-1]
        ultimo = h if ultimo is None else max(ultimo, h)
        turno = fin_del_dia(h)
        base = [e for x, e in lin if x <= turno]
        if turno <= ini or not base:
            ref = float(((inicio.get("mesas") or {}).get(k) or {}).get("capital") or inicio.get("capital") or 1000.0)
            txt = "the season start"
        else:
            ref, txt = base[-1], "the 7 PM ET close"
        pico = max(e for x, e in lin if x >= ini - dt.timedelta(minutes=2))
        H.pon((f"{nombre} equity",), usd(eq), req=True)
        H.pon((f"{nombre} since {txt}",), pct_s(100 * (eq / ref - 1)), req=True)
        H.pon((f"{nombre} season high",), usd(pico))
        H.pon((f"{nombre} fall from its season high",), pct_s(-100 * (1 - eq / pico)))
        ordenes = {}
        for x in (d.get("fills") or {}).get(k) or []:
            try:
                ts = int(x.get("ts") or x.get("fillTime") or 0)
                sz, px = float(x["fillSz"]), float(x["fillPx"])
            except (KeyError, TypeError, ValueError):
                continue
            if a < ts <= b and x.get("ordId"):
                o = ordenes.setdefault(x["ordId"], {"inst": x.get("instId"), "lado": x.get("side"), "sz": 0.0, "px": 0.0})
                o["sz"] += sz
                o["px"] += sz * px
        H.pon((f"{nombre} orders filled in the window",), str(len(ordenes)), req=True)
        precios = {}
        for o in ordenes.values():
            etq = f"{nombre} {'sold' if o['lado'] == 'sell' else 'bought'} {activo(o['inst'])}, average fill price"
            precios.setdefault(etq, set()).add(precio(o["px"] / o["sz"]))
        for etq, vals in precios.items():
            H.pon((etq,), vals)
    H.pon(("the time of the row read",), hora12(ultimo), req=True)
    H.pon(("the window starts",), hora12(desde), req=True)
    return H


def clave_etq(s):
    return " ".join(str(s).replace("’", "'").replace("‘", "'").split()).lower()


def esperado(formato, t, d):
    """The facts of the slot t from the 1v1 files (LEEME.md, "The number check", is this function in words)."""
    H = Hechos()
    ini = inicio_temporada(d)
    if formato == "historia_punto":
        return esperado_punto(t, d, H, ini)
    if formato == "primera_llamada":
        n, t0 = dia_de(t, ini)
        H.dias |= {n, n + 1}
        H.pon(("day",), {str(n), f"Day {n}"}, req=True)
        H.pon(("date",), fecha_frame(t), palabra=True)
        H.patrones.append((re.compile(r"^wake (\d\d):(\d\d)z$"), t0))
        r = llamadas_reales(d.get("decisiones") or [], t0, t.astimezone(UTC))
        if not r:
            H.pon(("call", "first call", "action"), {SIN_LLAMADA, "no call", "none"}, palabra=True)
            H.pon(("odds", "market"), {"n/a"}, palabra=True)
            return H
        x = r[0]
        acc = str(x.get("accion"))
        H.pon(("call", "action"), {acc, ACCION.get(acc, acc)}, palabra=True, req=True)
        H.pon(("market",), f"{activo(x.get('inst'))} {lado(x)}", palabra=True, req=True)
        H.pon(("asset",), activo(x.get("inst")), palabra=True)
        H.pon(("side",), lado(x), palabra=True)
        H.pon(("first call",), texto_llamada(x), palabra=True)
        H.pon(("odds",), odds(x.get("p")), req=True)
        H.pon(("wake", "first call time"), formas_hora(hora_slot(x.get("slot")) if x.get("slot") else None,
                                                     de_iso(x.get("hora"))), palabra=True)
        nuc = d.get("nucleo") or {}
        ep = (nuc.get("episodios") or {}).get(x.get("signal_id")) or {}
        st = (nuc.get("insts") or {}).get(x.get("inst")) or {}
        px = stop = None
        if ep.get("px") and ep.get("stop"):
            px, stop = float(ep["px"]), float(ep["stop"])
        elif st.get("signal_id") == x.get("signal_id") and st.get("stop_nominal") and st.get("px_entrada"):
            px, stop = float(st["px_entrada"]), float(st["stop_nominal"])
        if px:
            H.pon(("signal price", "entry"), {px_frame(px), precio(px)})
            H.pon(("stop",), {px_frame(stop), precio(stop)})
            H.pon(("stop distance",), {pct_firmado(stop / px - 1), pct_s(100 * (stop / px - 1), 1)})
        manga = x.get("manga") or ep.get("manga")
        if manga in dict(MANGAS):
            H.pon(("sleeve",), dict(MANGAS)[manga], palabra=True)
        if acc != "skip":
            tilt = float(x["tilt"]) if x.get("tilt") is not None else 1.0
            k = round(100 * (tilt - 1))
            H.pon(("lean",), "0%" if k == 0 else f"{k:+d}%")
            H.pon(("size",), {f"{tilt:.2f}x", f"{tilt:.2f}×", f"{tilt:.2f}"})
        if acc in ("skip", "skip_refused"):
            dec = d.get("decisiones") or []
            i = next(j for j, y in enumerate(dec) if y is x)
            dia_utc = de_iso(x.get("hora")).date()
            usados = sum(1 for y in dec[: i + 1] if y.get("tipo") == "agent" and y.get("accion") == "skip"
                         and de_iso(y.get("hora")) and de_iso(y.get("hora")).date() == dia_utc)
            H.pon(("skips used",), str(usados))
        return H

    fin = fin_del_dia(t)
    n, w = semana_de(fin, ini)
    H.dias |= {n, n + 1}
    H.semanas |= {w, w + 1}
    vv, _ = veredicto(d)
    H.pon(("the board's call (per unit of risk)", "verdict", "the board's call"), vv, palabra=True, req=True)
    ms = {k: mesa_dia(d, k, fin, ini) for k, _ in MESAS_1V1}
    H.pon(("lead in dollars", "lead"), usd(abs(ms["piloto"]["equity"] - ms["asignador"]["equity"])),
          req=formato != "boleta")
    H.pon(("board time",), formas_hora(de_iso((d.get("marcador") or {}).get("hora"))), palabra=True)
    for k, nombre in MESAS_1V1:
        x = ms[k]
        g = x["menos_g1"]
        H.pon((f"{nombre} equity",), usd(x["equity"]), req=formato != "boleta")
        H.pon((f"{nombre} minus its no-agent twin (G1)", f"{nombre} minus ghost", f"{nombre} minus its twin"),
              "n/a" if g is None else usd_s(float(g)), palabra=g is None, req=formato != "boleta")
        H.pon((f"{nombre} season in dollars", f"{nombre} P&L"), usd_s(x["usd"]), req=formato == "semana_1v1")
        H.pon((f"{nombre} return",), {pct_s(100 * x["ret"]), pct_s(100 * x["ret"], 1)})
        H.pon((f"{nombre} brake",), FRENO_FORMAS[x["banda"]], palabra=True)
    if formato == "cierre_1v1":
        t0 = fin - dt.timedelta(days=1)
        H.pon(("day",), {str(n), f"Day {n}"}, req=True)
        for k, nombre in MESAS_1V1:
            x = ms[k]
            H.pon((f"{nombre} today", f"{nombre} day"), {pct_s(100 * x["dia"], 1), pct_s(100 * x["dia"])}, req=True)
            H.pon((f"{nombre} fall from its season high", f"{nombre} fall from high"), formas_caida(x["caida"]), req=True)
            H.pon((f"{nombre} orders sent today",), str(x["ordenes"]))
        dec = d.get("decisiones") or []
        H.pon(("pilot skips today",), str(sum(1 for y in llamadas_reales(dec, t0, fin) if y.get("accion") == "skip")))
        en_dia = [y for y in llamadas_reales(dec, t0, fin + dt.timedelta(hours=1))
                  if y.get("slot") and hora_slot(y["slot"]) and t0 <= hora_slot(y["slot"]) < fin]
        H.pon(("pilot's calls taken today",), str(sum(1 for y in en_dia if y.get("accion") in ("take", "own", "skip_refused"))))
        H.pon(("pilot's calls skipped today",), str(sum(1 for y in en_dia if y.get("accion") == "skip")))
        primera = llamadas_reales(dec, t0, fin)
        H.pon(("pilot's first call, odds",), odds(primera[0].get("p")) if primera else "n/a", palabra=not primera)
        ini_j = d.get("inicio") or {}
        cap = float(ini_j.get("capital") or d["marcador"]["mesas"]["piloto"].get("base") or 1000.0)
        H.pon(("each book at the start",), {usd(cap, 0), usd(cap)})
        p = pesos_del_dia(d, t0, fin)
        for k, nombre in MANGAS:
            H.pon((f"allocator weight, {nombre}", f"allocator {nombre}"), {f"{p[k]:.2f}", f"{p[k]:.2f}x", f"{p[k]:.2f}×"})
        H.pon(("the record's fingerprint (sha256, first 12)", "the record's fingerprint"), huella(d, fin), palabra=True)
    elif formato == "semana_1v1":
        H.pon(("week",), {str(w), f"Week {w}"})
        for k, nombre in MESAS_1V1:
            x = ms[k]
            H.pon((f"{nombre} worst fall from its season high", f"{nombre} max fall"), formas_caida(x["caida_max"]), req=True)
            H.pon((f"{nombre} return per unit of fall", f"{nombre} return per fall"),
                  "n/a" if x["rpc"] is None else formas_num(x["rpc"]), palabra=x["rpc"] is None)
    elif formato == "boleta":
        H.pon(("week",), {str(w), f"Week {w}"})
        ag = ((((d.get("marcador") or {}).get("mesas") or {}).get("piloto") or {}).get("aprendizaje") or {}).get("agentes") or {}
        pm = ag.get("pm") or {}
        for etqs, v in ((("brier", "brier score"), pm.get("brier")), (("brier skill", "brier skill score", "bss"), pm.get("bss")),
                        (("lambda", "λ"), pm.get("lam"))):
            H.pon(etqs, "n/a" if v is None else formas_num(v, (2, 3)), palabra=v is None, req=etqs[0] == "brier")
        if pm.get("n") is not None:
            H.pon(("brier n", "calls scored"), str(int(pm["n"])))
        # the week's rows (boleta.py): closed from the later of Day 1's start and the close 7 days back, to the close, so no
        # close falls between two cards (Day 7's are in the second); a call is a row with odds (stated.p_win), and a row of the
        # default or of a standing plan has none: counted apart, never in the calls, the hits or the expected hits
        desde = max(ini, fin - dt.timedelta(days=7))
        en_semana = [x for x in d.get("postmortems") or [] if de_iso(x.get("closed")) and desde <= de_iso(x.get("closed")) < fin]
        filas = [x for x in en_semana if (x.get("stated") or {}).get("p_win") is not None]
        H.pon(("days",), f"{dia_de(desde, ini)[0]} to {n}")
        H.pon(("calls closed",), str(len(filas)))
        H.pon(("hits",), str(sum(1 for x in filas if x.get("y"))))
        ps = [float(x["stated"]["p_win"]) for x in filas]
        H.pon(("expected hits", "hits the odds expected"), {f"{sum(ps):.1f}", f"{sum(ps):.2f}"})
        H.pon(("closed with no odds",), str(len(en_semana) - len(filas)))
        for x in d.get("postmortems") or []:
            p = (x.get("stated") or {}).get("p_win")
            f = {"odds": ({"n/a"} if p is None else {pct_entero(p)}, p is None),
                 "outcome": (SI_NO[bool(x.get("y"))], True), "what happened": (SI_NO[bool(x.get("y"))], True),
                 "market": ({activo(x.get("inst"))}, True), "side": ({str(x.get("side"))}, True)}
            dias = {str(dia_de(de_iso(x[c]), ini)[0]) for c in ("opened", "closed") if de_iso(x.get(c))}
            f["day"] = (dias | {f"Day {k}" for k in dias}, False)
            for c in ("signal_id", "trade_id"):
                if x.get(c):
                    H.filas[str(x[c])] = f
        H.R.append([("odds@fila",)])
    return H


# ---------- the number check ----------

def _norm(s):
    return re.sub(r"-(?=[\$\d])", MINUS, str(s))


def _cifra(s):
    return _norm(str(s)).replace(" ", "")


def _palabra(s):
    return " ".join(str(s).replace("_", " ").replace("’", "'").replace("*", "").split()).lower().rstrip(".")


def figuras(nj):
    """[(label, value, source or None, row or None)] of what the frame draws, from either numeros.json shape: pairs [label,
    value], triples [label, value, source], or {"que", "valor", "fuente", "dibujado", "fila"} (dibujado false: not drawn)."""
    out = []
    for x in nj.get("numeros") or []:
        if isinstance(x, dict):
            if x.get("dibujado") is False or x.get("valor") is None:
                continue
            out.append((str(x.get("que")), str(x["valor"]), x.get("fuente") or None, x.get("fila")))
        elif isinstance(x, (list, tuple)) and len(x) >= 2 and x[1] is not None:
            out.append((str(x[0]), str(x[1]), (str(x[2]) if len(x) > 2 and x[2] else None), None))
    return out


def aviso_de(nj):
    """(whether the renderer says every output draws the legal line, the text it reports): "aviso_en_cuadro" true or
    {"ok": true, "lineas": [{"t": ...}]}, the text from "aviso" or those lines."""
    a = nj.get("aviso_en_cuadro")
    ok = a is True or (isinstance(a, dict) and a.get("ok") is True)
    txt = str(nj.get("aviso") or "")
    if isinstance(a, dict):
        txt += " " + " ".join(str(l.get("t") if isinstance(l, dict) else l) for l in a.get("lineas") or [])
    return ok, " ".join(txt.split())


def leer_srt(ruta):
    out, cur = [], []
    try:
        with open(ruta, encoding="utf-8") as f:
            lineas = f.read().splitlines()
    except OSError:
        return []
    for l in lineas + [""]:
        l = l.strip()
        if not l:
            if cur:
                out.append(" ".join(cur))
            cur = []
        elif "-->" in l or (l.isdigit() and not cur):
            continue
        else:
            cur.append(l)
    return out


def captions_de(nj, srt=None):
    """The burned captions: numeros.json "captions" [[start, end, text]], else the .srt beside it."""
    caps = [str(c[2]) for c in nj.get("captions") or [] if isinstance(c, (list, tuple)) and len(c) > 2]
    return caps or (leer_srt(srt) if srt else [])


def texto_base(nj, caps=()):
    """The renderer's post text (texto_post or caption_post, else its burned captions joined), without the closing line."""
    base = str(nj.get("texto_post") or nj.get("caption_post") or " ".join(str(c).replace("*", "") for c in caps)).strip()
    if base.endswith(COLA_TEXTO):
        base = base[: -len(COLA_TEXTO)].rstrip()
    return base


def lleva_pie(texto):
    return "link in bio" in " ".join((texto or "").split()).lower()


def texto_para(salida, nj, caps=(), titulo=""):
    """The post text of one output: the renderer's text, "Link in bio." on Instagram when it lacks it (ig.py refuses a Reel
    or a carousel without it), then the demo line and the disclaimer. A Reel's text opens with the Short's title when it
    lacks it (aprobar.fallas_de: a Reel's caption carries the title of its Short). A Story has no text: the API takes no
    caption, so its demo line and disclaimer are on the frame (aviso_en_cuadro)."""
    if salida == "ig_historia":
        return ""
    base = texto_base(nj, caps)
    partes = [base] if base else []
    if salida == "ig_reel" and titulo and " ".join(titulo.split()).casefold() not in " ".join(base.split()).casefold():
        partes.insert(0, titulo)
    if salida.startswith("ig_") and not lleva_pie(base):
        partes.append(PIE_IG)
    return "\n\n".join(partes + [COLA_TEXTO])


def en(valor, permitidos, palabra):
    if palabra:
        return _palabra(valor) in {_palabra(v) for v in permitidos}
    return _cifra(valor) in {_cifra(v) for v in permitidos}


def chequeo(formato, nj, t, d, textos, vivo=False, caps=(), notas=None):
    """Failures, one line each; [] when every check passes. It fails closed. textos: [(where, text)] that go out with the
    piece (the post texts, the title). notas: a list that gets the figures accepted on the renderer's named source only."""
    fallas = []
    ok, txt = aviso_de(nj)
    if not ok:
        fallas.append("the frame does not draw the legal line (numeros.json aviso_en_cuadro is not true)")
    elif DEMO.lower() not in txt.lower() or AVISO.lower() not in txt.lower():
        fallas.append(f"the legal line the frame draws ({txt!r}) lacks {DEMO!r} or {AVISO!r}")
    for fuente, s in textos:
        if fuente.startswith("post text") and not s.rstrip().endswith(COLA_TEXTO):
            fallas.append(f"the {fuente} does not end with the demo line and the disclaimer")
    if isinstance(nj.get("reglas"), dict) and nj["reglas"].get("pasa") is False:
        fallas.append("the frames fail the reel rules (reglas_reel.mjs)")
    seco = nj.get("seco") or nj.get("fixture")
    if vivo and seco:
        fallas.append(f"a dry render ({seco}) never goes out live")
    try:
        H = esperado(formato, t, d)
    except (KeyError, TypeError, ValueError, AttributeError, ZeroDivisionError, StopIteration) as e:
        return fallas + [f"the 1v1 files cannot carry the check ({type(e).__name__}: {e})"]
    figs = figuras(nj)
    vistos = set()
    for etq, v, fuente, fila in figs:
        k = clave_etq(etq)
        if fila is not None and H.filas:
            f = H.filas.get(str(fila))
            if f is None:
                fallas.append(f"{etq}: row {fila!r} is not in piloto/postmortems.jsonl")
            elif k in f:
                if not en(v, *f[k]):
                    fallas.append(f"{etq} (row {fila}): frame {v!r} vs postmortems.jsonl {sorted(f[k][0])[0]!r}")
                vistos.add(k + "@fila")
                continue
        if formato == "boleta" and k in ("odds", "outcome", "what happened") and fila is None:
            fallas.append(f"{etq}: the frame draws {v!r} without its postmortem row (numeros.json \"fila\")")
            continue
        vistos.add(k)
        if k in H.E:
            if not en(v, *H.E[k]):
                fallas.append(f"{etq}: frame {v!r} vs the 1v1 files {sorted(H.E[k][0])[0]!r}")
            continue
        if any(p.match(k) for p in H.cerrados):
            fallas.append(f"{etq}: the frame draws {v!r} and the 1v1 files hold no such figure for this slot")
            continue
        m = next(((p, t0) for p, t0 in H.patrones if p.match(k)), None)
        if m:
            hh, mm = (int(x) for x in m[0].match(k).groups())
            w = m[1].replace(hour=hh, minute=mm)
            w = w if w >= m[1] else w + dt.timedelta(days=1)
            if not en(v, {reloj_txt(w)}, True):
                fallas.append(f"{etq}: frame {v!r} vs {reloj_txt(w)!r}")
            continue
        if re.search(r"\d", v):
            if fuente:
                if notas is not None:
                    notas.append(f"{etq} = {v} (the renderer's source: {str(fuente)[:160]})")
            else:
                fallas.append(f"{etq}: the frame draws {v!r} and neither the sender nor the renderer names its source")
    for alts in H.R:
        if not any(all(k in vistos for k in alt) for alt in alts):
            fallas.append(f"{' or '.join(' + '.join(alt) for alt in alts)}: not drawn")
    def llano(x):
        return _cifra(x).lstrip("+").replace("$", "").rstrip(",.;:")  # "$3,665," in a sentence is $3,665

    fuentes_txt = [v for _, v, _, _ in figs] + sorted(H.todos())
    dib = {llano(v) for v in fuentes_txt} | {llano(x) for v in fuentes_txt for x in CIFRA.findall(_norm(v))}
    for fuente, s in [("caption", c) for c in caps] + list(textos):
        for x in CIFRA.findall(s):
            dw = re.fullmatch(r"(Day|Week) (\d+)", x)
            if dw:
                if int(dw.group(2)) not in (H.dias if dw.group(1) == "Day" else H.semanas):
                    fallas.append(f"{fuente} names {x!r}, not this piece's day or week")
            elif llano(x) not in dib:
                fallas.append(f"{fuente} figure {x!r} is not one the frame draws or the 1v1 files give")
    return fallas


# ---------- outputs per platform ----------

def a_jpeg(png, jpg):
    from PIL import Image
    Image.open(png).convert("RGB").save(jpg, "JPEG", quality=92)
    return jpg


def sondear(mp4):
    """{'w', 'h', 'dur', 'vcodec', 'acodec'} or None."""
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,codec_name,width,height",
                        "-show_entries", "format=duration", "-of", "json", mp4], capture_output=True, text=True,
                       env=registro.entorno_limpio())
    try:
        j = json.loads(r.stdout or "{}")
        v = next(s for s in j["streams"] if s.get("codec_type") == "video")
        a = next((s for s in j["streams"] if s.get("codec_type") == "audio"), {})
        return {"w": int(v["width"]), "h": int(v["height"]), "dur": float(j["format"]["duration"]),
                "vcodec": v.get("codec_name"), "acodec": a.get("codec_name")}
    except (ValueError, KeyError, StopIteration):
        return None


def _orden_lamina(p):
    m = re.search(r"-feed-?(\d+)\.png$", p)
    return (int(m.group(1)) if m else 0, p)


def salidas_de(salidas, carpeta, ident, textos, titulo):
    """{output: {'archivos': [...], 'fallas': [...]}} from the renderer's files, with the line's own platform checks."""
    import aprobar
    mp4 = os.path.join(carpeta, ident + ".mp4")
    feeds = sorted(glob.glob(os.path.join(carpeta, ident + "-feed*.png")), key=_orden_lamina)
    out = {}
    for s in salidas:
        texto = textos[s]
        f = []
        if s == "ig_historia":  # one Story image, no caption (aprobar: a Story with a caption is a Fix)
            jpg = os.path.join(carpeta, ident + ".jpg")
            out[s] = ({"archivos": [jpg], "fallas": (["a Story carries no text"] if texto else []) + registro.fallas_historia(jpg)}
                      if os.path.exists(jpg) else {"archivos": [], "fallas": [f"the renderer wrote no Story image ({ident}.jpg)"]})
            continue
        if s.startswith("ig_"):
            if len(texto) > 2200:
                f.append(f"caption of {len(texto)} characters (Instagram's cap is 2,200)")
            if len(re.findall(r"#\w+", texto)) > 30:
                f.append("more than 30 hashtags")
            if not lleva_pie(texto):
                f.append('the caption lacks "link in bio" (ig.py refuses it)')
        if s == "ig_carrusel":
            jpgs = [a_jpeg(p, os.path.join(carpeta, f"{k}.jpg")) for k, p in enumerate(feeds, 1)]
            if len(jpgs) >= 2:
                out[s] = {"archivos": jpgs, "fallas": f + registro.fallas_laminas(jpgs)}
            elif jpgs:
                out["ig_imagen"] = {"archivos": jpgs[:1], "fallas": f + registro.fallas_imagen(jpgs[0])}
                textos["ig_imagen"] = texto
            else:
                out[s] = {"archivos": [], "fallas": ["the renderer wrote no feed image"]}
        elif s in ("ig_reel", "yt_short"):
            if not os.path.exists(mp4):
                out[s] = {"archivos": [], "fallas": ["no MP4"]}
                continue
            p = sondear(mp4)
            if not p:
                f.append("ffprobe cannot read the MP4")
            else:
                if abs(p["w"] / p["h"] - 9 / 16) > 0.02:
                    f.append(f"{p['w']}x{p['h']} is not 9:16")
                if p["vcodec"] not in ("h264", "hevc"):
                    f.append(f"video codec {p['vcodec']}, not H.264 or HEVC")
                if p["acodec"] and p["acodec"] != "aac":
                    f.append(f"audio codec {p['acodec']}, not AAC")
                if p["dur"] < 3:
                    f.append(f"it runs {p['dur']:.1f} s (3 s at least)")
                if s == "ig_reel" and p["dur"] > 90:
                    f.append(f"the Reel runs {p['dur']:.0f} s (90 s at most)")
                if s == "yt_short" and p["dur"] > 180:
                    f.append(f"the Short runs {p['dur']:.0f} s (a Short is 3 minutes at most)")
            if s == "ig_reel" and aprobar.moov_al_final(mp4):
                f.append("moov at the end (no faststart); fix with ffmpeg -c copy -movflags +faststart")
            if s == "yt_short" and not 0 < len(titulo) <= 100:
                f.append(f"a YouTube title of {len(titulo)} characters (1 to 100)")
            if s == "yt_short" and len(texto) > 5000:
                f.append(f"a description of {len(texto)} characters (YouTube's cap is 5,000)")
            out[s] = {"archivos": [mp4], "fallas": f}
        else:
            out[s] = {"archivos": [], "fallas": [f"unknown output {s!r}"]}
    return out


# ---------- the gate ----------

def permiso(formato, tiempos, si):
    """(standing row, '') when one row of si_permanente.json "filas" covers the format at every time in tiempos (the slot
    and the latest a platform posts it); else (None, why). si_permanente_borrador.json is never read: a draft is not N's word."""
    tiempos = tiempos if isinstance(tiempos, (list, tuple)) else [tiempos]
    for f in sorted(si.get("filas") or [], key=lambda x: x.get("tipo") != "permanente"):
        filas = [registro.fila_permanente(f.get("id"), formato, t, ruta=si.get("_ruta"))[0] for t in tiempos]
        if all(filas):
            return filas[0], ""
    return None, (f"no standing row of si_permanente.json covers {formato} at {iso(tiempos[0])}: it needs N's word "
                  "(SY-3 is a draft until he signs it)")


def pin_plantilla(fila, formato, version):
    """'' when the standing row names this template version for the format; else why the piece waits for N. A v2 format
    posts only on a template N approved by name after seeing its first instance (SY-3)."""
    v = (((fila or {}).get("plantillas") or {}).get(formato) or {}).get("version")
    if not v:
        return (f"the standing row {(fila or {}).get('id')} names no approved template version for {formato}: N approves its "
                "first instance, then the row names the version")
    if v != version:
        return (f"the template changed: version {version} is not the {v} N approved in {fila.get('id')}; it needs N's "
                "approval of one new instance")
    return ""


def valvula(entorno, suponer=None):
    """('on'|'off'|'unset', where it came from). The valve is N's repo variable; a dry run may suppose it open, never a live one."""
    v = (entorno.get(VALVULA) or "").strip().lower()
    if v:
        return v, "environment"
    if suponer:
        return suponer, "supposed for this dry run (the session cannot read the repo variable)"
    return "unset", "not in this environment"


# ---------- live hand-off ----------

def slug_de(t, formato, salida):
    """The piece's slug, the same in every run for the same slot, so the line's claim tag stops a second post."""
    return f"ha-{t.astimezone(NY).strftime('%Y%m%d-%H%M')}-{formato.replace('_', '-')}-{salida.replace('_', '-')}"


def escenificar(slug, salida, archivos, formato, texto, t, titulo, datos_utc, sintetico=True, cola=COLA):
    """One piece per platform in cola/aprobar/<slug>/ (pieza.json and its files), the way aprobar.cargar reads it. t is when
    it is staged; it goes 2 minutes later on Instagram, with publishAt 30 minutes later on YouTube (sale_de); datos_utc is
    the time of the numbers; "sintetico" carries N's AI info to the line (Meta is_ai_generated, YouTube containsSyntheticMedia)."""
    d = os.path.join(cola, slug)
    os.makedirs(d, exist_ok=True)
    sale = sale_de(salida, t)
    p = {"slug": slug, "titulo": titulo, "sale_utc": iso(sale), "caption": texto, "marca": "mercury", "formato_marca": formato,
         "origen": "remitente de marcas (v2)", "descripcion": texto, "datos_utc": datos_utc, "sintetico": bool(sintetico)}
    if salida == "ig_carrusel":
        nombres = []
        for k, a in enumerate(archivos, 1):
            shutil.copy(a, os.path.join(d, f"{k}.jpg"))
            nombres.append(f"{k}.jpg")
        p.update(canales=["carrusel"], laminas=nombres)
    elif salida == "ig_imagen":
        shutil.copy(archivos[0], os.path.join(d, "imagen.jpg"))
        p.update(canales=["imagen"], archivo="imagen.jpg")
    elif salida == "ig_historia":  # aprobar: a Story is one file, "historia.jpg", and goes alone, with no caption
        shutil.copy(archivos[0], os.path.join(d, "historia.jpg"))
        p.update(canales=["historia"], archivo="historia.jpg", caption="", descripcion="")
    else:
        shutil.copy(archivos[0], os.path.join(d, "video.mp4"))
        p.update(canales=["reel" if salida == "ig_reel" else "short"], video="video.mp4", portada="portada.jpg")
    with open(os.path.join(d, "pieza.json"), "w", encoding="utf-8") as f:
        json.dump(p, f, indent=1, ensure_ascii=False)
    return p


def aprobar_permanente(slug, fila_si, cola=COLA, publicados=None, cuando=None, plantilla=""):
    """estado.json to aprobado with aprobacion 'permanente' and one row per channel signed 'permanente', naming the
    standing row, N's words and the template. It is the standing yes applied to this file (its hash), never N's approval of it."""
    import aprobar
    e = aprobar.preparar(slug, cola)
    cita = (f"permanente {fila_si['id']}: N, {fila_si['dicho_utc']}, \"{fila_si['palabras']}\" ({fila_si['fuente']}); "
            f"applied by the mark sender to this file, number check passed" + (f"; template {plantilla}" if plantilla else ""))
    ahora = registro.a_utc(cuando or registro.ahora())
    sale = registro.de_utc(e["sale_utc"])
    for canal in e["canales"]:
        registro.anotar({"slug": slug, "canal": canal, "issue": "", "version": e["version"], "aprobado_por": registro.VIA_PERMANENTE,
                         "aprobado_utc": ahora, "via": registro.VIA_PERMANENTE, "cita": cita, "hash": e["hashes"][canal],
                         "sale_utc": e["sale_utc"], "vence_utc": registro.a_utc(sale + registro.GRACIA)}, publicados)
    e.update(estado="aprobado", aprobacion=registro.VIA_PERMANENTE, permanente={"fila": fila_si["id"], "registrado_utc": ahora})
    aprobar.guardar_estado(e, cola)
    return e, cita


def sale_de(salida, t):
    """When a staged piece goes: Instagram 2 minutes after t; a Short's publishAt MARGEN_YT after it."""
    return t.astimezone(UTC) + (MARGEN_YT if salida.startswith("yt_") else dt.timedelta(minutes=2))


def donde_de_salida(salida):
    return "youtube" if salida.startswith("yt_") else "instagram"


def campos_linea(slug, salida, sale):
    """The inputs of publicar.yml for one staged piece: the line itself reads the valve, N's rows and main when it runs."""
    return [("slug", slug), ("canal", CANAL), ("donde", donde_de_salida(salida)), ("cuando", iso(sale)), ("modo", "publicar"),
            ("seco", "false")]


# ---------- the dispatch: a run of publicar.yml (or of marcas.yml for a slot), found, watched, and dispatched again when its
# concurrency group replaced it while it waited ----------

OCUPADA = ("queued", "in_progress", "pending", "waiting", "requested")
DESPACHOS_MAX = 6


def repo_gh():
    return os.environ.get("GITHUB_REPOSITORY") or "hardlypythonnmr/cpe-engine"


def _gh(gh, argv, timeout=120):
    try:
        r = gh(["gh"] + argv, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return None
    return r


def _gh_json(gh, argv):
    r = _gh(gh, argv)
    if r is None or r.returncode:
        return None
    try:
        return json.loads(r.stdout or "null")
    except ValueError:
        return None


def despachar(flujo, campos, ficha, hasta, gh=subprocess.run, dormir=time.sleep, reloj=None, repo=None, esperar_libre=False,
              mirar_s=2700):
    """Dispatches flujo with campos ([(input, value)]) on main, finds the new run by ficha (a word of its title: the slug for
    publicar.yml, the slot for marcas.yml), watches it to its end and returns {"run", "conclusion", "url", "despachos"}.
    publicar.yml has one concurrency group for every post, where a waiting run is replaced by the next one: with
    esperar_libre it dispatches only when no run of it is queued or going, and a run that was cancelled before any of its
    jobs started is dispatched again, never after hasta. Nothing is dispatched after hasta."""
    reloj = reloj or (lambda: dt.datetime.now(UTC))
    repo = repo or repo_gh()
    vistos, n, out = set(), 0, {"run": None, "conclusion": "", "url": "", "despachos": 0}
    while n < DESPACHOS_MAX:
        if esperar_libre:
            while reloj() < hasta:
                runs = _gh_json(gh, ["run", "list", "-R", repo, "--workflow", flujo, "--limit", "20", "--json", "status"])
                if runs is not None and not any((x or {}).get("status") in OCUPADA for x in runs):
                    break
                dormir(15)
        if reloj() >= hasta:
            out.update(conclusion="too late", detalle=f"its window closed {iso(hasta)}; nothing is dispatched after it"
                       + (f" (run {out['run']} was replaced while it waited)" if out.get("run") else ""))
            return out
        n += 1
        t0 = reloj()
        argv = ["workflow", "run", flujo, "-R", repo, "--ref", "main"] + [x for c, v in campos for x in ("-f", f"{c}={v}")]
        r = _gh(gh, argv)
        if r is None or r.returncode:
            out.update(conclusion="not dispatched", detalle=((r.stderr if r else "timeout") or "").strip()[-300:])
            dormir(10 * n)
            continue
        out["despachos"] = n
        run = None
        for _ in range(20):
            dormir(6)
            runs = _gh_json(gh, ["run", "list", "-R", repo, "--workflow", flujo, "--event", "workflow_dispatch", "--limit", "30",
                                 "--json", "databaseId,createdAt,displayTitle"]) or []
            nuevos = sorted((x for x in runs if x.get("databaseId") not in vistos and ficha in str(x.get("displayTitle") or "").split()
                             and (de_iso(x.get("createdAt")) or t0) >= t0 - dt.timedelta(seconds=60)), key=lambda x: x.get("createdAt") or "")
            if nuevos:
                run = nuevos[0]["databaseId"]
                break
        if not run:
            out.update(conclusion="not found", detalle=f"{flujo} was dispatched for {ficha} and its run did not show in 2 minutes")
            return out
        vistos.add(run)
        out["run"] = run
        _gh(gh, ["run", "watch", str(run), "-R", repo, "--exit-status", "--interval", "30"], timeout=mirar_s)
        v = _gh_json(gh, ["run", "view", str(run), "-R", repo, "--json", "status,conclusion,url,jobs"]) or {}
        out.update(conclusion=v.get("conclusion") or v.get("status") or "unknown", url=v.get("url") or "")
        empezo = any((j or {}).get("steps") for j in v.get("jobs") or [])
        if out["conclusion"] == "cancelled" and not empezo:
            out["detalle"] = f"run {run} was replaced while it waited (the concurrency group of {flujo}); dispatched again"
            continue
        out.pop("detalle", None)
        return out
    return out


def linea(t, cola_marcas, cfg, gh=subprocess.run, dormir=time.sleep, reloj=None, repo=None):
    """For the Action, after the slot's commit to main: every piece the slot staged (its queue entries' "despacho") goes to
    publicar.yml, one at a time and Instagram first, each only inside its window (the slot's tarde_max_min; a Short also 16
    minutes before its publishAt). The result of each run goes into the queue entry. 0 when every run succeeded, else 1."""
    t = t.astimezone(NY)
    fin = t.astimezone(UTC) + dt.timedelta(minutes=cfg["reglas"]["tarde_max_min"])
    rc = 0
    for ruta in sorted(glob.glob(os.path.join(cola_marcas, t.strftime("%Y-%m-%d"), t.strftime("%H%M") + "-*.json"))):
        e = cargar(ruta)
        if not e.get("despacho") or e.get("linea_resultado"):
            continue
        res = {}
        for d in e["despacho"]:
            sale = de_iso(d["cuando"])
            hasta = min(fin, sale - dt.timedelta(minutes=16)) if d["donde"] == "youtube" else fin
            r = despachar("publicar.yml", campos_linea(d["slug"], d["salida"], sale), d["slug"], hasta, gh=gh, dormir=dormir,
                          reloj=reloj, repo=repo, esperar_libre=True)
            res[d["slug"]] = r
            print(f"{d['slug']} ({d['donde']}): publicar.yml run {r.get('run') or '-'}: {r.get('conclusion')}"
                  + (f" ({r['detalle']})" if r.get("detalle") else "") + (f" {r['url']}" if r.get("url") else ""))
        e["linea_resultado"] = res
        if any(r.get("conclusion") != "success" for r in res.values()):
            e["resultado"], rc = "error", 1
        with open(ruta, "w", encoding="utf-8") as f:
            json.dump(e, f, indent=1, ensure_ascii=False)
    return rc


# ---------- one slot ----------

def anotar_libro(fila, ruta):
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    nuevo = not os.path.exists(ruta)
    cols = ["utc", "canal", "slug", "plataforma", "modo", "cuando", "resultado", "detalle"]
    with open(ruta, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        if nuevo:
            w.writeheader()
        w.writerow({c: fila.get(c, "") for c in cols})


def sha(ruta):
    h = hashlib.sha256()
    with open(ruta, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


class Remitente:
    def __init__(self, a, cfg, si, entorno, correr=subprocess.run, ahora=None):
        self.a, self.cfg, self.si, self.entorno, self.correr = a, cfg, si, entorno, correr
        self.ahora = ahora or (lambda: dt.datetime.now(UTC))
        vivo = bool(a.de_verdad)
        self.cola_marcas = COLA_MARCAS if vivo else os.path.join(a.salida, "cola")
        self.cola = COLA if vivo else os.path.join(a.salida, "aprobar")  # a dry run never stages a piece for the line
        self.libro = LIBRO if vivo else os.path.join(a.salida, "publicar-seco.csv")
        self.renders = os.path.join(a.salida, "render")
        self.hechos = hechos_de_cola(self.cola_marcas, self.ahora().astimezone(NY).date()) if vivo else set()
        self.reintentar = []

    def despertar(self, t, ultimo=True):
        """Every entry of the slot t. A slot whose files are not fresh yet is left for the next checkout (self.reintentar)
        unless this is the last try."""
        t = t.astimezone(NY)
        out = []
        for formato in debidas(t, self.cfg):
            if clave(t, formato) in self.hechos:
                continue
            e = self.una(t, formato, ultimo)
            if e is None:
                self.reintentar.append(formato)
                continue
            self.hechos.add(clave(t, formato))
            out.append(e)
        return out

    def base(self, t, formato):
        return {"marca_ny": t.strftime("%Y-%m-%d %H:%M"), "marca_utc": iso(t), "formato": formato,
                "nombre": self.cfg["formatos"][formato]["nombre"], "datos": {"carpeta": self.a.datos},
                "sintetico": bool(self.cfg.get("sintetico"))}

    def tarde(self, t, minutos):
        """A live run that reaches its slot more than tarde_max_min late refuses it: a slot is never back-filled."""
        t, out = t.astimezone(NY), []
        for formato in debidas(t, self.cfg):
            if clave(t, formato) not in self.hechos:
                self.hechos.add(clave(t, formato))
                out.append(self.cerrar(dict(self.base(t, formato), decision="no", resultado="rechazado",
                                            razon=f"REFUSED: this run reached the slot {minutos:.0f} min late (more than "
                                                  f"{self.cfg['reglas']['tarde_max_min']}); a slot is never back-filled"), t, formato))
        return out

    def una(self, t, formato, ultimo):
        fcfg = self.cfg["formatos"][formato]
        base = self.base(t, formato)
        ruta, dcl, falta = renderer_de(formato, self.a.renderers, fcfg.get("renderer"))
        if falta and fcfg.get("sin_renderer") == "saltar" and "has not landed" in falta:
            return self.cerrar(dict(base, decision="no", resultado="saltado", razon="skipped: " + falta +
                                    " (plan v2.1: until it lands, the sender skips the format)"), t, formato)
        if falta:
            return self.cerrar(dict(base, decision="no", resultado="rechazado", razon="REFUSED: " + falta), t, formato)
        base["plantilla"] = {"renderer": os.path.basename(ruta), "version": version_plantilla(ruta, dcl, self.a.renderers)}
        d = leer_1v1(self.a.datos)
        motivo, puede = frescura(formato, t, d, self.cfg)
        if motivo:
            if puede and not ultimo:
                print(f"not fresh yet for {formato} at {t.strftime('%H:%M')} New York: {motivo}; a later checkout tries again")
                return None
            return self.cerrar(dict(base, decision="no", resultado="rechazado", razon="REFUSED: " + motivo), t, formato)
        if formato == "historia_punto":  # the time of the figures: the newest equity row read (aprobar checks its age)
            base["datos"]["hora"] = iso(hora_punto(d, t))
        else:
            base["datos"]["hora"] = (d.get("marcador") or {}).get("hora") if formato != "primera_llamada" else iso(t)
        carpeta = os.path.join(self.renders, t.strftime("%Y%m%d-%H%M"), formato)
        video = any(s in ("ig_reel", "yt_short") for s in fcfg["salidas"])
        argv = orden_render(ruta, formato, t, self.a.datos, carpeta, self.cfg, video)
        r = renderizar(argv, carpeta, self.correr)
        e = dict(base, render={"orden": " ".join(argv[1:]), "rc": r["rc"]})
        if "rechazo" in r:
            return self.cerrar(dict(e, decision="no", resultado="rechazado", razon="REFUSED by the renderer: " + r["rechazo"]), t, formato)
        if "error" in r:
            return self.cerrar(dict(e, decision="no", resultado="error", razon="render error: " + r["error"]), t, formato)
        nj = cargar(r["numeros"])
        caps = captions_de(nj, os.path.join(carpeta, r["id"] + ".srt"))
        titulo = " ".join(str(nj.get("titulo") or f"Hallucinated Alpha · {fcfg['nombre']}").split())[:100]
        textos = {s: texto_para(s, nj, caps, titulo) for s in fcfg["salidas"]}
        revisar = [(f"post text ({s})", x) for s, x in textos.items() if s != "ig_historia"] + [("title", titulo)]  # a Story has no text
        notas = []
        fallas = chequeo(formato, nj, t, d, revisar, vivo=self.a.de_verdad, caps=caps, notas=notas)
        sal = salidas_de(fcfg["salidas"], carpeta, r["id"], textos, titulo)
        e.update(id=r["id"], seco=nj.get("seco") or nj.get("fixture"), titulo=titulo, textos={k: textos[k] for k in sal},
                 chequeo="ok" if not fallas else fallas, solo_fuente_del_renderer=notas,
                 salidas={k: {"archivos": [os.path.relpath(x, self.a.salida) + f" sha256:{sha(x)}" for x in v["archivos"]],
                              "fallas": v["fallas"]} for k, v in sal.items()})
        self.decidir(e, t, formato, sal, fallas, textos, titulo)
        return self.cerrar(e, t, formato)

    def decidir(self, e, t, formato, sal, fallas, textos, titulo):
        """The decision: the outputs whose checks pass go when the valve is on, a standing row covers the format and the
        template is the one the row names."""
        v, fuente = valvula(self.entorno, None if self.a.de_verdad else self.a.suponer_valvula)
        cuando = max(t.astimezone(UTC), self.ahora())
        fila, razon = permiso(formato, [t.astimezone(UTC), cuando + MARGEN_YT], self.si)
        pin = pin_plantilla(fila, formato, e["plantilla"]["version"]) if fila else ""
        e["valvula"] = f"{v} ({fuente})"
        e["permiso"] = f"{fila['id']}: \"{fila['palabras']}\"" if fila else razon
        buenas = {k: x for k, x in sal.items() if not x["fallas"]}
        e["no_salen"] = {k: x["fallas"] for k, x in sal.items() if x["fallas"]}
        if fallas:
            e.update(decision="no", resultado="rechazado", razon="REFUSED: number check failed: " + "; ".join(fallas))
        elif not buenas:
            e.update(decision="no", resultado="rechazado", razon="REFUSED: platform check failed: " + json.dumps(e["no_salen"], ensure_ascii=False))
        elif v != "on":
            e.update(decision="no", resultado="retenido", razon=f"the valve {VALVULA} is {v}")
        elif not fila:
            e.update(decision="no", resultado="retenido", razon=razon)
        elif pin:
            e.update(decision="no", resultado="retenido", razon=pin)
        else:
            e["decision"] = "enviar" if self.a.de_verdad else "enviaria"
            e["resultado"] = e["decision"]
            e["sale"] = sorted(buenas, key=lambda k: k.startswith("yt_"))  # Instagram first: the Short carries its publishAt
            e["linea"] = {k: "publicar.yml " + " ".join(f"{c}={v}" for c, v in campos_linea(slug_de(t, formato, k), k, sale_de(k, cuando)))
                          for k in e["sale"]}
            if self.a.de_verdad:
                e["envios"], e["despacho"] = self.enviar(e, t, formato, {k: buenas[k] for k in e["sale"]}, fila, textos, titulo, cuando)
                if any(x["rc"] for x in e["envios"].values()):
                    e["resultado"] = "error"

    def enviar(self, e, t, formato, sal, fila, textos, titulo, cuando):
        """Live: one piece per platform with the standing row applied, staged in this checkout and never posted from here.
        The Action commits the pieces to main and then dispatches publicar.yml for each, one at a time, Instagram first
        (remitente.py linea): the line reads the valve, N's rows and main at the minute it posts. Never runs in a dry run.
        Returns ({output: {rc, fin}}, [the pieces for the line, in order])."""
        hechos, despacho = {}, []
        plantilla = f"{e['plantilla']['renderer']} {e['plantilla']['version']}"
        for k, x in sal.items():
            slug = slug_de(t, formato, k)
            try:
                p = escenificar(slug, k, x["archivos"], formato, textos[k], cuando, titulo, e["datos"].get("hora") or iso(t),
                                sintetico=bool(self.cfg.get("sintetico")), cola=self.cola)
                aprobar_permanente(slug, fila, cola=self.cola, plantilla=plantilla)
                hechos[k] = {"rc": 0, "fin": "staged; publicar.yml posts it after the commit to main"}
                despacho.append({"slug": slug, "salida": k, "donde": donde_de_salida(k), "cuando": p["sale_utc"]})
            except SystemExit as ex:  # aprobar stops with sys.exit: record it and go on with the other platform
                hechos[k] = {"rc": 2, "fin": f"stopped before the line: {ex}"[:200]}
        return hechos, despacho

    def cerrar(self, e, t, formato):
        """The queue entry and the ledger rows of one slot."""
        for k in e.get("salidas") or {"-": None}:
            va = e.get("decision", "").startswith("envi") and k in e.get("sale", [])
            anotar_libro({"utc": iso(self.ahora()), "canal": CANAL, "slug": slug_de(t, formato, k) if k != "-" else "",
                          "plataforma": k, "modo": "marca" + ("" if self.a.de_verdad else "-seco"), "cuando": iso(t),
                          "resultado": e["decision"] if va else "no",
                          "detalle": (e.get("permiso") if va else "; ".join((e.get("no_salen") or {}).get(k, [])) or e.get("razon") or "")[:400]},
                         self.libro)
        d = os.path.join(self.cola_marcas, t.strftime("%Y-%m-%d"))
        os.makedirs(d, exist_ok=True)
        e["_ruta"] = os.path.join(d, f"{t.strftime('%H%M')}-{formato}.json")
        self.guardar(e)
        return e

    @staticmethod
    def guardar(e):
        with open(e["_ruta"], "w", encoding="utf-8") as f:
            json.dump({k: v for k, v in e.items() if k != "_ruta"}, f, indent=1, ensure_ascii=False)


# ---------- reports ----------

def recuento(entradas):
    """What would go out per platform, to set against the limits (Meta: 100 API posts in 24 hours; YouTube: 100
    videos.insert a day and 10,000 units a day on DD's own Google project)."""
    sale = [k for e in entradas if e.get("decision", "").startswith("envi") for k in e.get("sale", [])]
    yt = sum(1 for k in sale if k.startswith("yt_"))
    return {"ig": sum(1 for k in sale if k.startswith("ig_")), "yt_inserts": yt, "yt_unidades": yt * UNIDADES_SHORT}


def plena(fecha, cfg):
    """The day's posts if every slot passed, from marcas.json alone."""
    sal = [s for _, f in slots(fecha, cfg) for s in cfg["formatos"][f]["salidas"]]
    yt = sum(1 for s in sal if s.startswith("yt_"))
    return {"ig": sum(1 for s in sal if s.startswith("ig_")), "yt_inserts": yt, "yt_unidades": yt * UNIDADES_SHORT}


def tabla(entradas):
    filas = ["| NY | format | renderer | check | outputs | gate | result |", "|---|---|---|---|---|---|---|"]
    for e in entradas:
        sal = ", ".join(e.get("sale") or []) or "-"
        if e.get("no_salen"):
            sal += " (held: " + ", ".join(e["no_salen"]) + ")"
        ch = e.get("chequeo")
        ch = "-" if ch is None else "ok" if ch == "ok" else f"{len(ch)} fail"
        p = e.get("plantilla") or {}
        rnd = f"{p['renderer']} {p['version']}" if p else "missing"
        res = e["decision"] if e["decision"] != "no" else f"no ({e.get('resultado')}): " + (e.get("razon") or "")[:200]
        filas.append(f"| {e['marca_ny'][11:]} | {e['formato']} | {rnd} | {ch} | {sal} | {(e.get('permiso') or '-').split(':')[0]} | {res} |")
    return "\n".join(filas)


def codigo_salida(entradas):
    r = {e.get("resultado") for e in entradas}
    return 1 if "error" in r else 3 if "rechazado" in r else 0


def salida_github(linea):
    print(linea)
    if os.environ.get("GITHUB_OUTPUT") and "\n" not in linea:
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
            f.write(linea + "\n")


def leer_objetivo(s, ahora):
    if re.fullmatch(r"\d\d:\d\d", s or ""):
        return en_ny(ahora.astimezone(NY).date(), s)
    t = de_iso(s)
    return t.astimezone(NY) if t else None


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("orden", choices=["marcas", "plan", "esperar", "carpetas", "plantillas", "despertar", "dia", "disparos",
                                      "pieza", "ticks", "faltan", "linea", "despachar"])
    ap.add_argument("fecha", nargs="?", help="New York date for dia and marcas (YYYY-MM-DD)")
    ap.add_argument("--objetivo", help="the slot: ISO UTC, or HH:MM New York today")
    ap.add_argument("--datos", default=None, help="the contest folder (read only), or a fixture's")
    ap.add_argument("--renderers", default=None, help="the renderers folder (read only)")
    ap.add_argument("--salida", default=None, help="dry runs: renders, queue entries and the dry ledger go here")
    ap.add_argument("--suponer-valvula", choices=["on", "off"], help="dry runs only: the valve to suppose")
    ap.add_argument("--de-verdad", action="store_true", help="live: post what passes. Stops unless the valve is on")
    ap.add_argument("--ultimo", action="store_true", help="the last try: stale files are refused, never left for later")
    ap.add_argument("--antes", type=float, default=0, help="esperar: wait until this many minutes before the slot (5 hours at most)")
    ap.add_argument("--raiz", default=None, help="disparos, pieza, ticks: the cpe-engine checkout the ticks are in (default: this one)")
    ap.add_argument("--desde", help="disparos: the first HH:MM New York (default: all the date's slots)")
    ap.add_argument("--hasta", help="disparos: the last HH:MM New York")
    ap.add_argument("--slug", help="pieza: the approved piece (cola/aprobar/<slug>)")
    ap.add_argument("--donde", help="pieza: youtube, instagram, facebook, or instagram,facebook (one run, Facebook after Instagram)")
    ap.add_argument("--cuando", help="pieza: the time N approved for that platform, ISO UTC or HH:MM New York today")
    ap.add_argument("--hasta-min", type=int, default=60, help="pieza (Instagram, Facebook): the minutes after cuando it may still go")
    ap.add_argument("--intento", type=int, default=1, choices=list(INTENTOS),
                    help="disparos, pieza: 2 to 9 runs a tick again inside its window (a job that died before the queue held it)")
    ap.add_argument("--lista", help="ticks: a file with the tick paths of the push, one a line, relative to the repo")
    ap.add_argument("--tick", help="despachar: one checked tick, as JSON (the Action's matrix item)")
    a = ap.parse_args(argv)
    a.renderers = os.path.abspath(a.renderers or renderers_por_defecto())
    a.datos = os.path.abspath(a.datos or os.path.join(n_system(), CONTIENDA_REL))
    cfg = cargar(MARCAS)
    ahora = dt.datetime.now(UTC)
    if a.orden == "marcas":
        f = dt.date.fromisoformat(a.fecha)
        for h, fm in slots(f, cfg):
            print(f"{h} New York  {iso(en_ny(f, h))}  {fm} ({cfg['formatos'][fm]['nombre']}): {', '.join(cfg['formatos'][fm]['salidas'])}")
        return 0
    if a.orden == "plan":  # for the Action, before any n-system checkout: is a slot due? (GITHUB_OUTPUT lines)
        hechos = hechos_de_cola(COLA_MARCAS, ahora.astimezone(NY).date())
        t = leer_objetivo(a.objetivo, ahora) if a.objetivo else objetivo(ahora, cfg, hechos)
        que = debidas(t, cfg) if t else []
        nuevos = [f for f in que if clave(t, f) not in hechos]
        print(f"marca={iso(t) if t else ''}")
        print(f"marca_ny={t.strftime('%Y-%m-%d %H:%M') if t else ''}")
        print(f"hay={'true' if nuevos else 'false'}")
        print(f"prefijo={'ha-' + t.strftime('%Y%m%d-%H%M') + '-' if t else ''}")  # the slugs this slot stages (slug_de)
        print(f"que={','.join(nuevos) or ('already in the queue: ' + ','.join(que) if que else 'no v2 slot')}")
        return 0
    if a.orden == "esperar":
        t = leer_objetivo(a.objetivo, ahora)
        meta = t - dt.timedelta(minutes=a.antes) if t else None
        espera = (meta - dt.datetime.now(UTC)).total_seconds() if meta else 0
        if espera > ESPERA_SLOT_MAX_MIN * 60:
            print(f"the slot {t.strftime('%H:%M')} New York is {espera / 60:.0f} min ahead: a run waits {ESPERA_SLOT_MAX_MIN} min at most")
            return 1
        if espera > 0:
            print(f"waiting {espera / 60:.1f} min, until {a.antes:g} min before the slot {t.strftime('%H:%M')} New York")
            time.sleep(espera)
        return 0
    if a.orden == "disparos":  # for the pusher: the ticks of a New York date's slots, written into a cpe-engine checkout
        f = dt.date.fromisoformat(a.fecha)
        raiz = os.path.join(os.path.abspath(a.raiz or REPO), TICKS_REL)
        for h, fm in slots(f, cfg):
            if (a.desde and h < a.desde) or (a.hasta and h > a.hasta):
                continue
            t = en_ny(f, h)
            print(escribir_tick(ruta_tick(t, fm, raiz), tick_marca(t, fm, cfg, a.intento)))
        return 0
    if a.orden == "pieza":  # for the main desk, after N's word in the batch: one tick per approved post and time
        t = leer_objetivo(a.cuando, ahora) if a.cuando else None
        donde = donde_de(a.donde)
        if not (t and a.slug and SLUG.fullmatch(a.slug) and donde and 1 <= a.hasta_min <= HASTA_MAX_MIN):
            print("pieza needs --slug (a-z, 0-9, -), --donde (youtube, instagram, facebook or instagram,facebook), --cuando, "
                  f"and --hasta-min from 1 to {HASTA_MAX_MIN}")
            return 2
        raiz = os.path.join(os.path.abspath(a.raiz or REPO), TICKS_REL)
        print(escribir_tick(ruta_tick(t, nombre_pieza(a.slug, donde), raiz), tick_pieza(a.slug, donde, t, a.hasta_min, a.intento)))
        return 0
    if a.orden == "ticks":  # for the Action (GITHUB_OUTPUT lines on stdout): a push's ticks, checked; or a dispatched slot
        marcas_, ticks, malos = [], [], []
        if a.objetivo:  # workflow_dispatch: N's own slot, as a tick that was never written
            t = leer_objetivo(a.objetivo, ahora)
            for fm in debidas(t, cfg) if t else []:
                marcas_.append({"tipo": "marca", "formato": fm, "marca_utc": iso(t), "clave": f"{t:%Y-%m-%d-%H%M}-{fm}",
                                "hasta_utc": tick_marca(t, fm, cfg)["hasta_utc"], "ruta": "workflow_dispatch"})
            if not marcas_:
                malos.append(f"{a.objetivo}: no v2 slot at that minute")
        raiz_repo = os.path.abspath(a.raiz or REPO)
        for r in ([l.strip() for l in open(a.lista, encoding="utf-8") if l.strip()] if a.lista else []):
            item, por_que = leer_tick(r if os.path.isabs(r) else os.path.join(raiz_repo, r), cfg, ahora, raiz_repo)
            if por_que:
                malos.append(por_que)
            else:
                ticks.append(item)
        for m in malos:
            print(f"::error::tick refused: {m}", file=sys.stderr)
        print("ticks=" + json.dumps(ticks, separators=(",", ":")))
        print("marcas=" + json.dumps(marcas_, separators=(",", ":")))
        print(f"malos={len(malos)}")
        return 0
    if a.orden == "faltan":  # for the pusher: the slots of a date that closed with no queue entry (report them; never back-fill)
        f = dt.date.fromisoformat(a.fecha)
        perdidas = faltan(f, cfg, COLA_MARCAS, ahora)
        for t, fm in perdidas:
            print(f"MISSED: {fm} at {t:%Y-%m-%d %H:%M} New York: no queue entry and its window closed; it is never back-filled")
        return 3 if perdidas else 0
    if a.orden == "linea":  # for the Action, after the slot's commit to main: publicar.yml for each staged piece
        t = leer_objetivo(a.objetivo, ahora) if a.objetivo else None
        if not t:
            print("linea needs --objetivo (the slot)")
            return 2
        return linea(t, COLA_MARCAS, cfg)
    if a.orden == "despachar":  # for the Action's disparar job: one checked tick's run, dispatched and watched
        try:
            x = json.loads(a.tick or "")
        except ValueError:
            x = None
        if not isinstance(x, dict):
            print("despachar needs --tick (a checked tick, as JSON)")
            return 2
        hasta = de_iso(x.get("hasta_utc"))
        if x.get("tipo") == "marca":
            t = de_iso(x.get("marca_utc"))
            if not (t and hasta and debidas(t, cfg)):
                print("despachar: the tick names no v2 slot")
                return 2
            flujo, campos, ficha, libre, mirar = "marcas.yml", [("marca", iso(t))], iso(t), False, 6000
        elif x.get("tipo") == "pieza":
            slug, donde, cuando = str(x.get("slug") or ""), donde_de(x.get("donde")), de_iso(x.get("cuando"))
            if not (SLUG.fullmatch(slug) and donde and donde == x.get("donde") and cuando and hasta):
                print("despachar: the tick is not a valid piece")
                return 2
            flujo, ficha, libre, mirar = "publicar.yml", slug, True, 2700
            campos = [("slug", slug), ("canal", CANAL), ("donde", donde), ("cuando", iso(cuando)), ("modo", "publicar"), ("seco", "false")]
        else:
            print("despachar: tipo must be marca or pieza")
            return 2
        if libre:  # the job's 6 hours: the wait for its minute, then a free line, then the run
            hasta = min(hasta, ahora + dt.timedelta(minutes=LIBRE_MAX_MIN))
        r = despachar(flujo, campos, ficha, hasta, esperar_libre=libre, mirar_s=mirar)
        print(f"{flujo} for {ficha}: run {r.get('run') or '-'}, {r.get('conclusion')}" + (f" ({r['detalle']})" if r.get("detalle") else "")
              + (f", {r['url']}" if r.get("url") else "") + (f", dispatched {r['despachos']} times" if r.get("despachos", 0) > 1 else ""))
        return 0 if r.get("conclusion") == "success" else 1
    if a.orden == "carpetas":  # for the Action: the sparse checkout list (GITHUB_OUTPUT, multi-line)
        lista, malas = carpetas(cfg, a.renderers)
        for m in malas:
            print(f"::warning::a renderer asks for a folder the sender never checks out: {m}", file=sys.stderr)
        print("lista<<FIN_DE_LISTA\n" + "\n".join(lista) + "\nFIN_DE_LISTA")
        return 0
    if a.orden == "plantillas":
        for fm in cfg["formatos"]:
            ruta, dcl, falta = renderer_de(fm, a.renderers, cfg["formatos"][fm].get("renderer"))
            print(f"{fm}: " + (falta if falta else f"{os.path.basename(ruta)} version {version_plantilla(ruta, dcl, a.renderers)}"))
        return 0
    if a.de_verdad:
        v, _ = valvula(os.environ)
        if v != "on":
            print(f"NOT LIVE: the valve {VALVULA} is {v} in this environment. Nothing was rendered or posted.")
            return 1
        a.salida = a.salida or os.environ.get("REMITENTE_TRABAJO") or os.path.join(os.path.dirname(REPO), "remitente-trabajo")
    elif not a.salida:
        print("dry runs need --salida (renders, queue entries and the dry ledger go there, outside the repo)")
        return 2
    a.salida = os.path.abspath(a.salida)
    si = cargar(SI)
    si["_ruta"] = SI
    rem = Remitente(a, cfg, si, os.environ)
    if a.orden == "despertar":
        t = leer_objetivo(a.objetivo, ahora) if a.objetivo else None
        if not t:
            print("despertar needs --objetivo (the slot, ISO UTC or HH:MM New York)")
            return 2
        tarde = (dt.datetime.now(UTC) - t).total_seconds() / 60
        if tarde > 2 and a.de_verdad:
            print(f"LATE: this run reached the slot {t.strftime('%Y-%m-%d %H:%M')} New York {tarde:.0f} min after it")
        if a.de_verdad and tarde > cfg["reglas"]["tarde_max_min"]:
            entradas = rem.tarde(t, tarde)
        else:
            entradas = rem.despertar(t, ultimo=a.ultimo or not a.de_verdad)
        for e in entradas:
            e["tarde_min"] = round(max(tarde, 0), 1) if a.de_verdad else None
            rem.guardar(e)
        if rem.reintentar:
            salida_github("reintentar=true")
    else:
        f = dt.date.fromisoformat(a.fecha)
        entradas = []
        for h, _ in slots(f, cfg):
            entradas += rem.despertar(en_ny(f, h), ultimo=True)
    print(tabla(entradas))
    c = recuento(entradas)
    print(f"\nthis run would post: Instagram {c['ig']}, YouTube {c['yt_inserts']} uploads ({c['yt_unidades']} units)")
    if a.orden == "dia":
        p = plena(f, cfg)
        print(f"full volume if every slot passed: Instagram {p['ig']} of {LIMITES['meta_24h']} in 24 h; YouTube {p['yt_inserts']} of "
              f"{LIMITES['yt_inserts_dia']} inserts, {p['yt_unidades']} of {LIMITES['yt_unidades_dia']:,} units")
    for e in entradas:
        if e.get("resultado") == "rechazado":
            print(f"REFUSED: {e['formato']} at {e['marca_ny']} New York: {e.get('razon', '')[:400]}")
    return codigo_salida(entradas)


if __name__ == "__main__":
    sys.exit(main())
