#!/usr/bin/env python3
"""remitente.py: the mark sender of Hallucinated Alpha (channel key deedee, valve PUBLICAR_DEEDEE).

  python3 earn/naos/motor/marcas/remitente.py despertar [--ahora ISO]            one wake (:00 or :30 New York)
  python3 earn/naos/motor/marcas/remitente.py dia 2026-12-14 --salida DIR        every wake of one New York day, dry
          [--datos <contienda folder>] [--desfase-dias N] [--suponer-valvula on]
  python3 earn/naos/motor/marcas/remitente.py marcas 2026-12-14                  the slots of a day, nothing else

Dry by default. Nothing reaches a platform without --de-verdad, and --de-verdad stops unless the valve is on.

At each wake (n-system RONDA-lauren-v1.md section 10.8):
  1. what is due: the marks of marcas.json at this minute (mark board, 08:30 roundup, 19:30 close, Sunday 20:00 weekly),
     the trade calls whose desk round filled (one per desk round, never per fill; a call waits for the next slot when
     one falls within 60 minutes of the fill, else goes at this wake), the call of the day (the first call whose fill
     lands in 07:00 to 10:00 on a weekday), and room-made pieces a room delivered for this slot
  2. the renderer (n-system channels/trading-desk/renderers, called as a CLI, never edited): exit 3 is a refusal (stale
     scoreboard, frozen desk, nothing to show) and means no post, with the reason logged
  3. the number check: every number the frame draws for the scoreboard, the reconciliation and the fill equals the source
     file, every figure in the captions is one the frame draws, and the post text carries the demo line and the disclaimer
  4. the outputs per platform: IG Story (the 1080x1920 still as JPEG), IG carousel (the 1080x1350 feed images; one image
     alone goes as a feed image), Reel and YouTube Short (the vertical MP4), each checked with registro's own
     platform checks (fallas_historia, fallas_laminas, fallas_imagen)
  5. a dated queue entry: cola/marcas/<New York date>/<HHMM>-<format>.json (dry: under --salida)
  6. the gate: the valve is on AND a row of si_permanente.json covers the format at that minute (N's standing yes for the
     code-made formats and the mark boards, or his dated preapproval until Mon 14 Dec 23:59 New York). Otherwise no post
  7. live only: one piece per platform in cola/aprobar/<slug>/, aprobar.preparar, one row signed "permanente" that names
     the standing row (registro.falla_fila_permanente), then publicar.py --modo publicar for that platform. The line runs
     every check again (valve, row, hash, claim)

The Action .github/workflows/marcas.yml wakes it 15 minutes before every :00 and :30 New York (`plan`, then
`despertar --esperar --de-verdad`); N chose that host on 11-dec-2026, round 27. It never edits the renderers and only
reads the contest folder."""
import argparse, csv, datetime as dt, glob, hashlib, importlib.util, json, os, re, shutil, subprocess, sys
from zoneinfo import ZoneInfo

sys.dont_write_bytecode = True  # importing the renderers' td.py must not leave __pycache__ in n-system
AQUI = os.path.dirname(os.path.abspath(__file__))
MOTOR = os.path.dirname(AQUI)
RAIZ = os.path.dirname(MOTOR)  # earn/naos
REPO = os.path.dirname(os.path.dirname(RAIZ))
for _p in (MOTOR, os.path.join(MOTOR, "aprobar"), os.path.join(MOTOR, "instagram"), os.path.join(MOTOR, "youtube")):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import registro  # noqa: E402

NY, UTC = ZoneInfo("America/New_York"), dt.timezone.utc
MARCAS = os.path.join(AQUI, "marcas.json")
SI = os.environ.get("NAOS_SI_PERMANENTE") or os.path.join(AQUI, "si_permanente.json")
COLA_MARCAS = os.path.join(RAIZ, "cola", "marcas")
COLA = os.path.join(RAIZ, "cola", "aprobar")
LIBRO = os.path.join(RAIZ, "medicion", "publicar.csv")
N_SYSTEM = os.environ.get("N_SYSTEM") or os.path.join(os.path.dirname(REPO), "n-system")
RENDERERS = os.environ.get("TD_RENDERERS") or os.path.join(N_SYSTEM, "earn/content-production-enterprise/channels/trading-desk/renderers")
CONTIENDA = os.path.join(N_SYSTEM, "earn/trading-desk/regimen5/mesa/contienda")
MESAS = ("equipo", "escaner", "mix", "libro16")
CANAL = "deedee"
VALVULA = "PUBLICAR_DEEDEE"
DEMO = "Four AI desks trade an OKX demo account, paper money, to 12 Jan."
AVISO = "Not financial advice. DYOR."
# YouTube units of one Short as subir.py logged each DD Short on 23-nov-2026 (cuota-yt-mercury.csv): channels.list 1,
# videos.insert 1, thumbnails.set 50, videos.list 1. videos.insert also counts in its own bucket of 100 a day (cuota_yt.py).
UNIDADES_SHORT = 53
UNIDADES_16X9 = 103  # the same plus playlistItems.insert 50 (subir.py, medium or long with a family)
LIMITES = {"meta_24h": 100, "yt_inserts_dia": 100, "yt_unidades_dia": 10_000}
VIEJA = dt.timedelta(hours=2)  # a round older than this at a wake is not looked at (first run, or after a gap)
MARGEN_YT = dt.timedelta(minutes=20)  # publishAt has to be 15 minutes ahead or more (publicar.MARGEN_YT)
CIFRA = re.compile(r"[−+-]?\$[\d,]+(?:\.\d+)?|[−+-]?\d[\d,]*\.\d+%?|[−+-]?\d+%")


# ---------- time and the marks ----------

def iso(t):
    return t.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def de_iso(s):
    t = registro.de_utc(s) if s else None
    return t.astimezone(UTC) if t else None


def cargar(ruta):
    with open(ruta, encoding="utf-8") as f:
        return json.load(f)


def slots(fecha, cfg):
    """{'HH:MM': [marks]} of one New York date (marcas.json; RONDA 10.2): morning marks Monday to Friday, evening marks
    Sunday to Thursday, Tuesday's true weekly open and the second Monday's true monthly open at 00:00, the holidays."""
    tmp = cfg["temporada"]
    if not (tmp["desde"] <= fecha.isoformat() <= tmp["hasta"]):
        return {}
    wd, out = fecha.weekday(), {}
    if wd <= 4:
        out.update({k: list(v) for k, v in cfg["marcas"]["manana"].items() if not k.startswith("_")})
    if wd in (6, 0, 1, 2, 3):
        out.update({k: list(v) for k, v in cfg["marcas"]["tarde"].items() if not k.startswith("_")})
    if "00:00" in out and wd == 1:
        out["00:00"].append("true weekly open")
    if "00:00" in out and wd == 0 and 8 <= fecha.day <= 14:
        out["00:00"].append("true monthly open")
    f = cfg.get("festivos", {}).get(fecha.isoformat())
    if f:
        if "solo" in f:
            out = {k: v for k, v in out.items() if k in f["solo"]}
        for k in f.get("quitar", []):
            out.pop(k, None)
        for k, v in f.get("anadir", {}).items():
            out.setdefault(k, []).append(v)
    return dict(sorted(out.items()))


def en_ny(fecha, hhmm):
    h, m = map(int, hhmm.split(":"))
    return dt.datetime(fecha.year, fecha.month, fecha.day, h, m, tzinfo=NY)


def siguiente_slot(t, cfg):
    """The first slot at or after t (New York), today or tomorrow."""
    t = t.astimezone(NY)
    for d in (t.date(), t.date() + dt.timedelta(days=1)):
        for h in slots(d, cfg):
            s = en_ny(d, h)
            if s >= t:
                return s
    return None


def debidas(t, cfg):
    """What the marks put due at wake t (New York): board or roundup, close, weekly, room-made."""
    t = t.astimezone(NY)
    f, h = t.date(), t.strftime("%H:%M")
    s, r, tmp = slots(f, cfg), cfg["reglas"], cfg["temporada"]
    domingo = f.weekday() == 6
    out = []
    if h in s and h != r["cierre_hora"] and not (domingo and h == "20:00"):
        out.append({"formato": "resumen" if h == r["resumen_hora"] and f.weekday() <= 4 else "tablero", "marcas": s[h], "t_marca": t})
    if h == r["cierre_hora"] and tmp["cierre_desde"] <= f.isoformat() <= tmp["hasta"]:
        out.append({"formato": "cierre", "marcas": s.get(h, []) + ["the close (posts at 19:30, 30 minutes after the contest day ends)"]})
    if domingo and h == "20:00" and f.isoformat() >= tmp["semana_desde"]:
        out.append({"formato": "semana", "marcas": s.get(h, []) + ["weekly scoreboard"]})
    for x in cfg.get("sala", []):
        if x["fecha"] == f.isoformat() and x["hora"] == h:
            out.append({"formato": "sala", "pieza": x["pieza"], "salidas": x["salidas"], "marcas": s.get(h, [])})
    return out


# ---------- the trade calls ----------

def leer_jsonl(ruta):
    out = []
    try:
        for l in open(ruta, encoding="utf-8"):
            try:
                out.append(json.loads(l))
            except ValueError:
                continue
    except OSError:
        pass
    return out


def rondas(datos):
    """Desk rounds whose orders filled on the account (tipo round, modo envio, fills), oldest fill first."""
    out = []
    for sub in MESAS:
        for x in leer_jsonl(os.path.join(datos, sub, "diario.jsonl")):
            if x.get("tipo") == "round" and x.get("fills") and x.get("modo") == "envio":
                fill = dt.datetime.fromtimestamp(max(int(f["ts"]) for f in x["fills"]) / 1000, UTC)
                out.append({"sub": sub, "hora": x["hora"], "fill": fill})
    return sorted(out, key=lambda r: r["fill"])


def llamadas(t, desfase, rs, hechas, cfg):
    """Rounds whose call is due at wake t (mark clock). A call waits for the next slot when one falls within the wait
    (60 minutes) of its fill; else it goes at the first wake after the fill."""
    espera = dt.timedelta(minutes=cfg["reglas"]["jugada_espera_min"])
    out = []
    for r in rs:
        if (r["sub"], r["hora"]) in hechas:
            continue
        fill = r["fill"] + desfase
        if fill > t or t - fill > VIEJA:  # an old round is never called (the renderer refuses a fill over 60 minutes)
            continue
        prox = siguiente_slot(fill, cfg)
        if prox and prox - fill <= espera and t < prox:
            continue
        out.append(dict(r, fill_marca=fill))
    return out


def es_del_dia(fill_marca, cfg):
    a, b = cfg["reglas"]["jugada_del_dia_ventana"]
    t = fill_marca.astimezone(NY)
    return t.weekday() <= 4 and a <= t.strftime("%H:%M") < b


# ---------- render ----------

def git_hash(carpeta):
    try:
        r = subprocess.run(["git", "-C", carpeta, "log", "-1", "--format=%h", "--", "."], capture_output=True, text=True, timeout=20)
        sucio = subprocess.run(["git", "-C", carpeta, "status", "--porcelain", "--", "."], capture_output=True, text=True, timeout=20)
        return (r.stdout.strip() or "?") + ("+cambios" if sucio.stdout.strip() else "")
    except (OSError, subprocess.SubprocessError):
        return "?"


def clave_marca(t, cfg):
    """cierre.py's --marca key for the slot at t (New York): the board's title."""
    if t is None:
        return None
    t = t.astimezone(NY)
    h = t.strftime("%H:%M")
    if h == "00:00" and t.weekday() == 1:
        return "true-weekly-open"
    if h == "00:00" and t.weekday() == 0 and 8 <= t.day <= 14:
        return "true-monthly-open"
    return cfg["marcas"].get("clave_renderer", {}).get(h)


def orden_render(formato, item, t_datos, datos, salida, cfg, video, renderers=RENDERERS, py=None):
    argv = [py or sys.executable, os.path.join(renderers, cfg["formatos"][formato]["renderer"]),
            "--datos", datos, "--ahora", iso(t_datos), "--salida", salida]
    if formato in ("tablero", "resumen"):
        argv += ["--cierre", iso(t_datos)]
        clave = clave_marca(item.get("t_marca"), cfg)
        if clave:
            argv += ["--marca", clave]
    elif formato == "cierre":
        argv += ["--cierre", iso(t_datos.astimezone(UTC).replace(hour=0, minute=0, second=0, microsecond=0))]
    elif formato in ("jugada", "jugada_del_dia"):
        argv += ["--mesa", item["sub"], "--hora", item["hora"]]
    if not video:
        argv.append("--sin-video")
    return argv


def renderizar(argv, salida, correr=subprocess.run):
    """{'rc', 'rechazo' or 'error', 'numeros' (path), 'id'}. Exit 3 is the renderer's refusal: no post."""
    os.makedirs(salida, exist_ok=True)
    try:
        r = correr(argv, capture_output=True, text=True, timeout=900)
    except subprocess.TimeoutExpired:
        return {"rc": -1, "error": "the renderer ran past 15 minutes"}
    out = {"rc": r.returncode}
    if r.returncode == 3:
        out["rechazo"] = next((l[len("REFUSED:"):].strip() for l in r.stdout.splitlines() if l.startswith("REFUSED:")), "refused")
        return out
    if r.returncode:
        out["error"] = ((r.stderr or r.stdout).strip().splitlines() or ["?"])[-1][:300]
        return out
    nj = sorted(glob.glob(os.path.join(salida, "*.numeros.json")), key=os.path.getmtime)
    if not nj:
        out["error"] = "the renderer wrote no numeros.json"
        return out
    out["numeros"] = nj[-1]
    out["id"] = os.path.basename(nj[-1])[: -len(".numeros.json")]
    return out


# ---------- the number check ----------

def cargar_td(renderers=RENDERERS):
    spec = importlib.util.spec_from_file_location("td_renderers", os.path.join(renderers, "td.py"))
    td = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(td)
    return td


def aviso_en_cuadro(nj):
    """True when the renderer says its Story still draws the demo line and DYOR (numeros.json "aviso_en_cuadro": true).
    TODO(studio, N 11-dec-2026 round 27: "Yes, draw them"): the n-system renderers draw both on the Story still and set
    the field. Until then every Story (mark boards and trade calls) is held here; carousels, Reels and Shorts carry the
    lines in their post text and go."""
    return nj.get("aviso_en_cuadro") is True


def texto_post(nj):
    """The post text: the renderer's captions, then the demo line and the disclaimer."""
    return " ".join(c[2] for c in nj.get("captions") or []) + "\n\n" + DEMO + "\n" + AVISO


def chequeo_numeros(formato, nj, datos, td, texto, vivo=False):
    """Failures, one line each; [] when every check passes."""
    fallas = []
    dib = dict((a, b) for a, b in nj.get("numeros") or [])
    todo = " ".join(dib.values())
    for c in nj.get("captions") or []:
        for x in CIFRA.findall(c[2]):
            if x.lstrip("+") not in todo:
                fallas.append(f"caption figure {x!r} is not one the frame draws")
    if DEMO not in texto or AVISO not in texto:
        fallas.append("the post text lacks the demo line or the disclaimer")
    if vivo and nj.get("seco"):
        fallas.append(f"a dry render ({nj['seco']}) never goes out live")

    def igual(etiqueta, esperado, obligatoria=True):
        if etiqueta not in dib:
            if obligatoria:
                fallas.append(f"{etiqueta}: not drawn")
            return
        if dib[etiqueta] != esperado:
            fallas.append(f"{etiqueta}: frame {dib[etiqueta]} vs source {esperado}")

    m = td.leer_json(os.path.join(datos, "marcador.json")) or {}
    if formato in ("tablero", "resumen", "cierre", "semana"):
        for sub, nombre in td.MESAS:
            f = td.fila_marcador(m, sub)
            if f is None:
                fallas.append(f"the scoreboard has no row for {sub}")
                continue
            igual(f"{nombre} equity", td.usd(float(f["equity"])))
            if not (f.get("sombra_na") or f.get("sombra_usd") is None):
                if formato != "semana":
                    igual(f"{nombre} ghost equity", td.usd(float(f["equity_inicio"]) + float(f["sombra_usd"])))
                igual(f"{nombre} agent minus ghost", td.usd_s(float(f["valor_agente_usd"])))
        q = (m.get("cuenta") or {}).get("cuadre")
        if q:
            igual("account", td.usd(float(m["cuenta"]["equidad"])), formato != "semana")
            igual("buffer", td.usd(float(q["colchon"])), formato != "semana")
            igual("books", td.usd(float(q["suma_libros"])), formato != "semana")
            igual("gap" if formato != "semana" else "gap now", td.usd_s(float(q["hueco"])))
    elif formato in ("jugada", "jugada_del_dia"):
        mm = re.match(r"td-race-call-([a-z0-9]+)-([a-z0-9]+)-", nj.get("id") or "")
        hora = next((re.search(r"\(round ([^)]+)\)", s).group(1) for s in nj.get("fuentes") or [] if "(round " in s), None)
        if not mm or not hora:
            return fallas + ["the call does not name its desk, asset and round"]
        sub, activo = mm.group(1), mm.group(2).upper()
        r = next((x for x in leer_jsonl(os.path.join(datos, sub, "diario.jsonl")) if x.get("tipo") == "round" and x.get("hora") == hora), None)
        if not r:
            return fallas + [f"round {hora} is not in {sub}/diario.jsonl"]
        inst = f"{activo}-USDT-SWAP"
        fills = [f for f in r.get("fills") or [] if f.get("instId") == inst]
        if not fills:
            return fallas + [f"no {inst} fill in {sub}'s round {hora}"]
        tam = sum(float(f["fillSz"]) for f in fills)
        px = sum(float(f["fillSz"]) * float(f["fillPx"]) for f in fills) / tam
        igual("fill size", f"{tam:g} contracts")
        igual("fill price", td.precio(px))
        igual("entry", td.precio(px))
        z = next((z for z in r.get("aceptadas") or [] if z.get("instId") == inst and z.get("stop") is not None), None)
        if z and "stop" in dib:
            igual("stop", td.precio(float(z["stop"])))
    return fallas


# ---------- outputs per platform ----------

def a_jpeg(png, jpg):
    from PIL import Image
    Image.open(png).convert("RGB").save(jpg, "JPEG", quality=92)
    return jpg


def sondear(mp4):
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
                        "-show_entries", "format=duration", "-of", "json", mp4], capture_output=True, text=True)
    try:
        j = json.loads(r.stdout)
        return int(j["streams"][0]["width"]), int(j["streams"][0]["height"]), float(j["format"]["duration"])
    except (ValueError, KeyError, IndexError):
        return None


def salidas_de(formato_cfg, carpeta, ident, quiero=None):
    """{output: {'archivos': [...], 'fallas': [...]}} from the renderer's files, checked with registro's own platform checks."""
    import aprobar
    still, mp4 = os.path.join(carpeta, ident + ".png"), os.path.join(carpeta, ident + ".mp4")
    feeds = sorted(glob.glob(os.path.join(carpeta, ident + "-feed*.png")))
    out = {}
    for s in quiero or formato_cfg["salidas"]:
        if s == "ig_historia":
            j = a_jpeg(still, os.path.join(carpeta, "historia.jpg"))
            out[s] = {"archivos": [j], "fallas": registro.fallas_historia(j)}
        elif s in ("ig_carrusel", "ig_imagen"):
            jpgs = [a_jpeg(p, os.path.join(carpeta, f"{k}.jpg")) for k, p in enumerate(feeds, 1)]
            if s == "ig_carrusel" and len(jpgs) >= 2:
                out[s] = {"archivos": jpgs, "fallas": registro.fallas_laminas(jpgs)}
            elif jpgs:
                out["ig_imagen"] = {"archivos": jpgs[:1], "fallas": registro.fallas_imagen(jpgs[0])}
            else:
                out[s] = {"archivos": [], "fallas": ["the renderer wrote no feed image"]}
        elif s in ("ig_reel", "yt_short"):
            if not os.path.exists(mp4):
                out[s] = {"archivos": [], "fallas": ["no MP4 (rendered with --sin-video)"]}
                continue
            f = []
            p = sondear(mp4)
            if not p or p[0] >= p[1]:
                f.append(f"the MP4 is not vertical ({p})")
            elif p[2] > 90 and s == "ig_reel":
                f.append(f"the Reel runs {p[2]:.0f} s")
            elif p[2] > 180:
                f.append(f"the Short runs {p[2]:.0f} s (a Short is 3 minutes at most)")
            if s == "ig_reel" and aprobar.moov_al_final(mp4):
                f.append("moov at the end (no faststart); fix with ffmpeg -c copy -movflags +faststart")
            out[s] = {"archivos": [mp4], "fallas": f}
    return out


# ---------- the gate ----------

def permiso(formato, t, si):
    """(standing row, '') when a row of si_permanente.json covers formato at t (permanent rows first); else (None, why)."""
    for f in sorted(si.get("filas") or [], key=lambda x: x.get("tipo") != "permanente"):
        fila, razon = registro.fila_permanente(f.get("id"), formato, t, ruta=si.get("_ruta"))
        if fila:
            return fila, ""
    return None, f"no standing row of si_permanente.json covers {formato} at {iso(t)}: it needs N's word"


def valvula(entorno, suponer=None):
    """('on'|'off'|'unset', where it came from). The valve is N's repo variable; a dry run may suppose it open, never a live one."""
    v = (entorno.get(VALVULA) or "").strip().lower()
    if v:
        return v, "environment"
    if suponer:
        return suponer, "supposed for this dry run (the session cannot read the repo variable)"
    return "unset", "not in this environment"


# ---------- live hand-off ----------

def slug_de(t, formato, salida, sub=None, ronda=None):
    """The piece's slug, so its claim tag is the same in every run: a mark's piece by the mark, a call by its round."""
    if ronda:
        r = re.sub(r"[^0-9]", "", ronda)[:14]
        return f"ha-{formato.replace('_', '-')}-{sub}-{r}-" + salida.replace("_", "-")
    return f"ha-{t.astimezone(NY).strftime('%Y%m%d-%H%M')}-{formato.replace('_', '-')}" + (f"-{sub}" if sub else "") + "-" + salida.replace("_", "-")


def escenificar(slug, salida, archivos, formato, texto, t, titulo, datos_utc, cola=COLA):
    """One piece per platform in cola/aprobar/<slug>/ (pieza.json and its files), the way aprobar.cargar reads it. A Story
    carries no caption through the API; datos_utc is the time of the numbers (the scoreboard or the fill)."""
    d = os.path.join(cola, slug)
    os.makedirs(d, exist_ok=True)
    sale = t + (MARGEN_YT if salida == "yt_short" else dt.timedelta(minutes=2))
    p = {"slug": slug, "titulo": titulo, "sale_utc": iso(sale), "caption": texto, "marca": "mercury", "formato_marca": formato,
         "origen": "remitente de marcas", "descripcion": texto, "datos_utc": datos_utc}
    if salida == "ig_historia":
        shutil.copy(archivos[0], os.path.join(d, "historia.jpg"))
        p.update(canales=["historia"], archivo="historia.jpg", caption="")
    elif salida == "ig_carrusel":
        nombres = []
        for k, a in enumerate(archivos, 1):
            shutil.copy(a, os.path.join(d, f"{k}.jpg"))
            nombres.append(f"{k}.jpg")
        p.update(canales=["carrusel"], laminas=nombres)
    elif salida == "ig_imagen":
        shutil.copy(archivos[0], os.path.join(d, "imagen.jpg"))
        p.update(canales=["imagen"], archivo="imagen.jpg")
    else:
        shutil.copy(archivos[0], os.path.join(d, "video.mp4"))
        p.update(canales=["reel" if salida == "ig_reel" else "short"], video="video.mp4", portada="portada.jpg")
    with open(os.path.join(d, "pieza.json"), "w", encoding="utf-8") as f:
        json.dump(p, f, indent=1, ensure_ascii=False)
    return p


def aprobar_permanente(slug, fila_si, cola=COLA, publicados=None, cuando=None):
    """estado.json to aprobado with aprobacion 'permanente' and one row per channel signed 'permanente', naming the
    standing row and N's words. It is the standing yes applied to this file (its hash), never N's approval of it."""
    import aprobar
    e = aprobar.preparar(slug, cola)
    cita = (f"permanente {fila_si['id']}: N, {fila_si['dicho_utc']}, \"{fila_si['palabras']}\" ({fila_si['fuente']}); "
            f"applied by the mark sender to this file, number check passed")
    ahora = registro.a_utc(cuando or registro.ahora())
    sale = registro.de_utc(e["sale_utc"])
    for canal in e["canales"]:
        registro.anotar({"slug": slug, "canal": canal, "issue": "", "version": e["version"], "aprobado_por": registro.VIA_PERMANENTE,
                         "aprobado_utc": ahora, "via": registro.VIA_PERMANENTE, "cita": cita, "hash": e["hashes"][canal],
                         "sale_utc": e["sale_utc"], "vence_utc": registro.a_utc(sale + registro.GRACIA)}, publicados)
    e.update(estado="aprobado", aprobacion=registro.VIA_PERMANENTE, permanente={"fila": fila_si["id"], "registrado_utc": ahora})
    aprobar.guardar_estado(e, cola)
    return e, cita


def orden_linea(slug, salida):
    donde = "youtube" if salida.startswith("yt_") else "instagram"
    return [sys.executable, os.path.join(MOTOR, "publicar.py"), "--slug", slug, "--canal", CANAL, "--donde", donde,
            "--modo", "publicar", "--de-verdad"]


# ---------- one wake ----------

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
    return h.hexdigest()[:16]


class Remitente:
    def __init__(self, a, cfg, si, entorno, correr=subprocess.run, td=None):
        self.a, self.cfg, self.si, self.entorno, self.correr = a, cfg, si, entorno, correr
        self.desfase = dt.timedelta(days=a.desfase_dias or 0)
        self.td = td or cargar_td(a.renderers)
        self.hechas, self.del_dia = set(), {}
        self.rs = rondas(a.datos)
        vivo = a.de_verdad or getattr(a, "orden", "") == "plan"  # plan reads the live queue and never posts
        self.cola_marcas = COLA_MARCAS if vivo else os.path.join(a.salida, "cola")
        self.libro = os.path.join(a.salida, "publicar-seco.csv") if not a.de_verdad else LIBRO
        self.renders = os.path.join(a.salida, "render")
        self.version = git_hash(a.renderers)
        self.hechos = set()  # (date, HHMM, format, desk) already in the queue: a rerun or a late run never repeats them
        if vivo:
            self.cargar_estado()

    def cargar_estado(self, hoy=None):
        """What earlier runs already did, from the queue on disk (today and yesterday, New York): the rounds whose call
        went, the day's call of the day, the marks already recorded. The Action starts fresh each time; the queue is its memory."""
        hoy = hoy or dt.datetime.now(NY).date()
        for d in (hoy - dt.timedelta(days=1), hoy):
            for ruta in sorted(glob.glob(os.path.join(self.cola_marcas, d.isoformat(), "*.json"))):
                try:
                    e = cargar(ruta)
                except (OSError, ValueError):
                    continue
                n = os.path.basename(ruta)[:-5].split("-", 2)
                self.hechos.add((d.isoformat(), n[0], e.get("formato"), e.get("sub")))
                if e.get("formato") in ("jugada", "jugada_del_dia") and e.get("sub") and e.get("ronda"):
                    self.hechas.add((e["sub"], e["ronda"]))
                if e.get("formato") == "jugada_del_dia":
                    self.del_dia[d.isoformat()] = e.get("sub")

    def pendientes(self, t):
        """The items due at wake t that no earlier run recorded (state is not changed)."""
        t = t.astimezone(NY)
        f, h = t.date().isoformat(), t.strftime("%H:%M").replace(":", "")
        items = [x for x in debidas(t, self.cfg) if (f, h, x["formato"], None) not in self.hechos]
        return items, llamadas(t, self.desfase, self.rs, self.hechas, self.cfg)

    def despertar(self, t):
        """Every entry of this wake, in order."""
        t = t.astimezone(NY)
        items, rs = self.pendientes(t)
        for r in rs:
            self.hechas.add((r["sub"], r["hora"]))
            dia = t.date().isoformat()
            del_dia = dia not in self.del_dia and es_del_dia(r["fill_marca"], self.cfg)
            if del_dia:
                self.del_dia[dia] = r["sub"]
            items.append({"formato": "jugada", "sub": r["sub"], "hora": r["hora"], "fill": iso(r["fill"]),
                          "marcas": [f"{r['sub']} round {r['hora']}"], "del_dia": del_dia})
        out = []
        for it in items:
            out += self.una(t, it)
        return out

    def una(self, t, it):
        formato, cfg = it["formato"], self.cfg
        fcfg = cfg["formatos"][formato]
        t_datos = t.astimezone(UTC) - self.desfase
        base = {"marca_ny": t.strftime("%Y-%m-%d %H:%M"), "marca_utc": iso(t), "marcas": it.get("marcas", []), "formato": formato,
                "origen": fcfg["origen"], "datos": {"carpeta": self.a.datos, "hora": iso(t_datos), "desfase_dias": self.a.desfase_dias or 0},
                "renderer_version": self.version}
        if formato == "sala":
            e = dict(base, pieza=it["pieza"], salidas_plan=it["salidas"])
            fila, razon = permiso("sala", t.astimezone(UTC), self.si)
            entregada = glob.glob(os.path.join(self.cola_marcas, "entregas", t.strftime("%Y-%m-%d"), t.strftime("%H%M") + "-*"))
            e["permiso"] = fila["id"] if fila else razon
            e.update(decision="no", razon="room-made piece not delivered to the sender (entregas/<date>/<HHMM>-<slug>/): nothing to post"
                     if not entregada else "room-made piece delivered: it goes through the line with its own gate row")
            return [self.guardar(e, t, formato)]
        sub = it.get("sub")
        carpeta = os.path.join(self.renders, t.strftime("%Y%m%d-%H%M"), formato + (f"-{sub}" if sub else ""))
        quiere = list(fcfg["salidas"]) + (list(cfg["formatos"]["jugada_del_dia"]["salidas"]) if it.get("del_dia") else [])
        video = any(s in ("ig_reel", "yt_short") for s in quiere)
        argv = orden_render(formato, it, t_datos, self.a.datos, carpeta, cfg, video, self.a.renderers)
        r = renderizar(argv, carpeta, self.correr)
        e = dict(base, sub=sub, ronda=it.get("hora"), fill_utc=it.get("fill"),
                 render={"orden": " ".join(argv[1:]).replace(self.a.renderers + "/", ""), "rc": r["rc"]})
        if "rechazo" in r or "error" in r:
            e.update(decision="no", razon=("REFUSED by the renderer: " + r["rechazo"]) if "rechazo" in r else ("render error: " + r["error"]))
            out = [self.guardar(e, t, formato, sub)]
            if it.get("del_dia"):
                out.append(self.guardar(dict(e, formato="jugada_del_dia"), t, "jugada_del_dia", sub))
            return out
        nj = cargar(r["numeros"])
        texto = texto_post(nj)
        fallas = chequeo_numeros(formato, nj, self.a.datos, self.td, texto, vivo=self.a.de_verdad)
        e.update(id=r["id"], seco=nj.get("seco"), texto=texto, chequeo="ok" if not fallas else fallas)
        out = []
        for fmt, salidas in [(formato, fcfg["salidas"])] + ([("jugada_del_dia", cfg["formatos"]["jugada_del_dia"]["salidas"])] if it.get("del_dia") else []):
            ef = dict(e, formato=fmt)
            sal = salidas_de({"salidas": salidas}, carpeta, r["id"])
            if "ig_historia" in sal and not aviso_en_cuadro(nj):
                sal["ig_historia"]["fallas"].append("a Story carries no text through the API, and the frame does not draw the "
                                                    "demo line and the disclaimer (numeros.json has no 'aviso')")
            ef["salidas"] = {k: {"archivos": [os.path.relpath(x, self.a.salida) + f" sha256:{sha(x)}" for x in v["archivos"]],
                                 "fallas": v["fallas"]} for k, v in sal.items()}
            self.decidir(ef, t, fmt, sal, fallas, texto)
            out.append(self.guardar(ef, t, fmt, sub))
        return out

    def decidir(self, e, t, formato, sal, fallas, texto):
        """The decision per output: the ones whose checks pass go when the valve is on and a standing row covers the format."""
        v, fuente = valvula(self.entorno, None if self.a.de_verdad else self.a.suponer_valvula)
        fila, razon = permiso(formato, t.astimezone(UTC), self.si)
        e["valvula"] = f"{v} ({fuente})"
        e["permiso"] = f"{fila['id']}: \"{fila['palabras']}\"" if fila else razon
        buenas = {k: x for k, x in sal.items() if not x["fallas"]}
        e["no_salen"] = {k: x["fallas"] for k, x in sal.items() if x["fallas"]}
        if fallas:
            e.update(decision="no", razon="number check failed: " + "; ".join(fallas))
        elif not buenas:
            e.update(decision="no", razon="platform check failed: " + json.dumps(e["no_salen"], ensure_ascii=False))
        elif v != "on":
            e.update(decision="no", razon=f"the valve {VALVULA} is {v}")
        elif not fila:
            e.update(decision="no", razon=razon)
        else:
            e["decision"] = "enviaria" if not self.a.de_verdad else "enviar"
            e["sale"] = list(buenas)
            e["linea"] = {k: " ".join(orden_linea(slug_de(t, formato, k, e.get("sub"), e.get("ronda")), k)[1:]) for k in buenas}
            if self.a.de_verdad:
                e["envios"] = self.enviar(e, t, formato, buenas, fila, texto)
        for k in sal or {"-": None}:
            va = e["decision"].startswith("envi") and k in e.get("sale", [])
            anotar_libro({"utc": iso(dt.datetime.now(UTC)), "canal": CANAL, "slug": slug_de(t, formato, k, e.get("sub"), e.get("ronda")) if k != "-" else "",
                          "plataforma": k, "modo": "marca" + ("" if self.a.de_verdad else "-seco"), "cuando": iso(t),
                          "resultado": e["decision"] if va else "no",
                          "detalle": (e["permiso"] if va else "; ".join(e["no_salen"].get(k, [])) or e.get("razon") or "")[:400]}, self.libro)

    def enviar(self, e, t, formato, sal, fila, texto):
        """Live: one piece per platform, the standing row applied, then the line. Never runs in a dry run."""
        hechos = {}
        for k, x in sal.items():
            slug = slug_de(t, formato, k, e.get("sub"), e.get("ronda"))
            escenificar(slug, k, x["archivos"], formato, texto, t.astimezone(UTC), f"Hallucinated Alpha · {self.cfg['formatos'][formato]['nombre']}",
                        e.get("fill_utc") or e["datos"]["hora"])
            aprobar_permanente(slug, fila)
            r = self.correr(orden_linea(slug, k), capture_output=True, text=True, timeout=1800)
            hechos[k] = {"rc": r.returncode, "fin": (r.stdout.strip().splitlines() or [""])[-1][:200]}
        return hechos

    def guardar(self, e, t, formato, sub=None):
        d = os.path.join(self.cola_marcas, t.strftime("%Y-%m-%d"))
        os.makedirs(d, exist_ok=True)
        ruta = os.path.join(d, f"{t.strftime('%H%M')}-{formato}" + (f"-{sub}" if sub else "") + ".json")
        with open(ruta, "w", encoding="utf-8") as f:
            json.dump(e, f, indent=1, ensure_ascii=False)
        e["_ruta"] = ruta
        return e


# ---------- the day report ----------

def recuento(entradas):
    """What would go out per platform, to set against the limits (Meta: 100 API posts in 24 hours, Stories counted;
    YouTube: 100 videos.insert a day and 10,000 units a day on DD's own Google project)."""
    sale = [k for e in entradas if e.get("decision", "").startswith("envi") for k in e.get("sale", [])]
    yt = sum(1 for k in sale if k.startswith("yt_"))
    return {"ig": sum(1 for k in sale if k.startswith("ig_")), "yt_inserts": yt, "yt_unidades": yt * UNIDADES_SHORT}


def plena(fecha, cfg, llamadas_n=(2, 15), tablero_short=False):
    """The full-volume count of a day if every mark passed (no refusals), from marcas.json alone."""
    ig = yt = un = 0
    s = slots(fecha, cfg)
    salas = [x["hora"] for x in cfg.get("sala", []) if x["fecha"] == fecha.isoformat()]
    for h in sorted(set(list(s) + [cfg["reglas"]["cierre_hora"], "20:00"] + salas)):
        t = en_ny(fecha, h)
        for it in debidas(t, cfg):
            sal = it["salidas"] if it["formato"] == "sala" else list(cfg["formatos"][it["formato"]]["salidas"])
            if it["formato"] in ("tablero", "resumen") and tablero_short:
                sal = sal + ["yt_short"]
            ig += sum(1 for x in sal if x.startswith("ig_"))
            yts = [x for x in sal if x.startswith("yt_")]
            yt += len(yts)
            un += sum(UNIDADES_16X9 if x == "yt_16x9" else UNIDADES_SHORT for x in yts)
    dd = 1 if fecha.weekday() <= 4 else 0  # the call of the day: Reel + Short
    return {"ig": (ig + llamadas_n[0] + dd, ig + llamadas_n[1] + dd), "yt_inserts": yt + dd, "yt_unidades": un + dd * UNIDADES_SHORT}


def tabla(entradas):
    filas = ["| NY | format | render | check | outputs | gate | result |", "|---|---|---|---|---|---|---|"]
    for e in entradas:
        sal = ", ".join(e.get("sale") or []) or "-"
        if e.get("no_salen"):
            sal += " (held: " + ", ".join(e["no_salen"]) + ")"
        ch = e.get("chequeo")
        ch = "-" if ch is None else "ok" if ch == "ok" else f"{len(ch)} fail"
        rnd = "refused" if (e.get("razon") or "").startswith("REFUSED") else ("ok" if e.get("id") else "-")
        res = e["decision"] if e["decision"] != "no" else "no: " + (e.get("razon") or "")[:150]
        if e["decision"] != "no" and e.get("no_salen"):
            res += "; Story held: no demo line or disclaimer on the frame" if "ig_historia" in e["no_salen"] else "; some outputs held"
        filas.append(f"| {e['marca_ny'][11:]} | {e['formato']}{' ' + e['sub'] if e.get('sub') else ''} | {rnd} | {ch} | {sal} | "
                     f"{(e.get('permiso') or '-').split(':')[0]} | {res} |")
    return "\n".join(filas)


def objetivo(ahora):
    """The mark a run is for: the :00 or :30 New York at or just after now + 15 minutes, floored. The cron fires 15
    minutes before each half hour; a run up to 30 minutes late still finds its own mark (and then posts at once)."""
    t = (ahora + dt.timedelta(minutes=15)).astimezone(NY)
    return t.replace(minute=0 if t.minute < 30 else 30, second=0, microsecond=0)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("orden", choices=["despertar", "dia", "marcas", "plan"])
    ap.add_argument("fecha", nargs="?", help="New York date for dia and marcas (YYYY-MM-DD)")
    ap.add_argument("--ahora", help="the wake's time (ISO); default: now, rounded down to :00 or :30 New York")
    ap.add_argument("--objetivo", help="the mark (ISO, or HH:MM New York today); default with --esperar: objetivo(now)")
    ap.add_argument("--esperar", action="store_true", help="sleep until the mark (at most 35 minutes); a late run goes at once")
    ap.add_argument("--datos", default=CONTIENDA, help="the contest folder (read only) or a fixture's contienda folder")
    ap.add_argument("--renderers", default=RENDERERS)
    ap.add_argument("--desfase-dias", type=int, default=0, help="replay: the renderers read the data this many days before the mark")
    ap.add_argument("--salida", default=None, help="dry runs: renders, queue entries and the dry ledger go here")
    ap.add_argument("--suponer-valvula", choices=["on", "off"], help="dry runs only: the valve to suppose when the session cannot read it")
    ap.add_argument("--de-verdad", action="store_true", help="live: post what passes. Stops unless the valve is on")
    a = ap.parse_args(argv)
    cfg = cargar(MARCAS)
    if a.orden == "marcas":
        f = dt.date.fromisoformat(a.fecha)
        for h, m in slots(f, cfg).items():
            print(f"{h}  {'; '.join(m)}  ->  {', '.join(x['formato'] for x in debidas(en_ny(f, h), cfg)) or '-'}")
        return 0
    if a.de_verdad:
        v, _ = valvula(os.environ)
        if v != "on":
            print(f"NOT LIVE: the valve {VALVULA} is {v} in this environment. Nothing was rendered or posted.")
            return 1
        if a.desfase_dias:
            print("NOT LIVE: a replay (--desfase-dias) never posts.")
            return 1
        a.salida = a.salida or os.environ.get("REMITENTE_TRABAJO") or os.path.join(os.path.dirname(REPO), "remitente-trabajo")
    elif a.orden == "plan":
        a.salida = a.salida or os.path.join(os.environ.get("RUNNER_TEMP") or "/tmp", "remitente-plan")
    elif not a.salida:
        print("dry runs need --salida (renders, queue entries and the dry ledger go there, outside the repo)")
        return 2
    si = cargar(SI)
    si["_ruta"] = SI
    rem = Remitente(a, cfg, si, os.environ)
    if a.orden in ("despertar", "plan"):
        ahora = dt.datetime.now(UTC)
        if a.objetivo and re.fullmatch(r"\d\d:\d\d", a.objetivo):
            t = en_ny(ahora.astimezone(NY).date(), a.objetivo)
        elif a.objetivo:
            t = de_iso(a.objetivo).astimezone(NY)
        elif a.ahora:
            t = de_iso(a.ahora).astimezone(NY)
            t = t.replace(minute=0 if t.minute < 30 else 30, second=0, microsecond=0)
        else:
            t = objetivo(ahora) if a.esperar or a.orden == "plan" else ahora.astimezone(NY).replace(
                minute=0 if ahora.astimezone(NY).minute < 30 else 30, second=0, microsecond=0)
        if a.orden == "plan":  # for the Action: is anything due at the mark? (GITHUB_OUTPUT lines)
            items, rs = rem.pendientes(t)
            print(f"marca={iso(t)}")
            print(f"marca_ny={t.strftime('%Y-%m-%d %H:%M')}")
            print(f"hay={'true' if items or rs else 'false'}")
            print(f"que={','.join([x['formato'] for x in items] + ['jugada ' + r['sub'] for r in rs]) or 'nothing'}")
            return 0
        espera = (t - dt.datetime.now(UTC)).total_seconds()
        if a.esperar and 0 < espera <= 35 * 60:
            print(f"waiting {espera / 60:.1f} min for the mark {t.strftime('%H:%M')} New York")
            import time
            time.sleep(espera)
        tarde = (dt.datetime.now(UTC) - t).total_seconds() / 60
        if tarde > 2:
            print(f"LATE: this run reached the mark {t.strftime('%Y-%m-%d %H:%M')} New York {tarde:.0f} min after it; it posts at once")
        entradas = rem.despertar(t)
        for e in entradas:
            e["tarde_min"] = round(max(tarde, 0), 1)
            if e.get("_ruta"):
                with open(e["_ruta"], "w", encoding="utf-8") as f:
                    json.dump({k: v for k, v in e.items() if k != "_ruta"}, f, indent=1, ensure_ascii=False)
    else:
        f = dt.date.fromisoformat(a.fecha)
        entradas = []
        for k in range(48):
            entradas += rem.despertar(en_ny(f, "00:00") + dt.timedelta(minutes=30 * k))
    print(tabla(entradas))
    c = recuento(entradas)
    print(f"\nthis run would post: Instagram {c['ig']}, YouTube {c['yt_inserts']} uploads ({c['yt_unidades']} units)")
    if a.orden == "dia":
        for corto in (False, True):
            p = plena(f, cfg, tablero_short=corto)
            print(f"full volume if every mark passed{' (boards also as Shorts)' if corto else ''}: Instagram {p['ig'][0]} to {p['ig'][1]} "
                  f"of {LIMITES['meta_24h']} in 24 h; YouTube {p['yt_inserts']} of {LIMITES['yt_inserts_dia']} inserts, "
                  f"{p['yt_unidades']} of {LIMITES['yt_unidades_dia']:,} units")
    return 0


if __name__ == "__main__":
    sys.exit(main())
