#!/usr/bin/env python3
"""ab.py: A/B tests of YouTube titles and thumbnails for every channel of the line (naos, deedee). Stdlib, plus Pillow for
drawing. N, 15-dec-2026 ~23:45Z: "Everything that posts in YouTube should have like A/B testing with at least 3 different
thumbnails and 3 different titles. If not, set it up in everything that's on YouTube for every channel right now."

Every YouTube video gets a SET: three arms, each a title and a thumbnail. Arm a is the control (the approved title and
portada); b and c each test one hypothesis (regla.json, "hipotesis"): b "concreto", c "tu". A set lives in the piece's
folder (cola/aprobar/<slug>/ab/) or, for an uploaded video with no piece folder, in earn/naos/ab/sueltos/<video id>/.
`aprobar.py preparar` refuses a YouTube piece without a valid set.

Two ways to run the test, chosen per video:
  - Longs: YouTube's own Test & compare in Studio (desktop, "Title and thumbnail", the three arms). `lista` writes a one-page
    checklist per long and the tracker (earn/naos/ab/NATIVO.md, earn/naos/medicion/ab-nativo.csv). Private videos and Shorts
    cannot be tested there.
  - Shorts, and longs until N starts his test: the ROTATION. A fixed, pre-registered schedule (regla.json) swaps title and
    thumbnail every 2 Pacific days in a Latin square (abc, bca, cab), judged by thumbnail impressions CTR from the Reporting
    API. YouTube itself refuses title and thumbnail changes while a Test & compare runs; the rotation reads that refusal,
    marks the video "nativo" and never touches it again.

  python3 ab.py validar (--slug S | --carpeta DIR | --todas)        checks sets; exit 1 if one fails
  python3 ab.py hacer --slug S [--b "..." --c "..." --rotulo "..."]  draws a set from the piece's own video (titles from the
                                                                       flags or pieza.json "ab_titulos")
  python3 ab.py lote ARCHIVO.json [--solo-publicos]                 many sets at once (existing videos); frames from the piece's
                                                                       video when it is here, else YouTube's own frames of it
  python3 ab.py inventario --canal naos|deedee [--salida F]         read-only: every video of the channel with its state
  python3 ab.py plan --canal C --inventario F [--alcance DIR] [--inicio YYYY-MM-DD]   writes earn/naos/ab/plan-<canal>.json and
                                                                       PLAN-<canal>.md, inactive; nothing touches YouTube
  python3 ab.py rotar --canal C [--de-verdad] [--hoy YYYY-MM-DD]    today's swaps of the plan; dry by default (reads only)
  python3 ab.py leer --canal C [--crear-trabajo]                    reach report and Analytics: per-arm numbers, verdicts, series
  python3 ab.py lista                                               checklists of the longs and the tracker
  python3 ab.py latido [--de-verdad]                                (latido.yml) dispatches ab.yml rotar once per Pacific day

Live writes need three things: `--de-verdad`, the plan's "activo": true (set by commit after N's word on the plan file),
and no stop file (earn/naos/ab/PARAR stops every channel, PARAR-<canal> one). Publicar's valves are never read. Quota: one swap is
thumbnails.set 50 + videos.update 50 + 1 read; at most 2,000 units a channel and Pacific day, and never when the day would
keep less than 6,000 for uploads (regla.json, "cuota"). Every swap is a row of earn/naos/medicion/ab-rotacion.csv and of
the channel's quota ledger. Raw API answers never go to git (developer policies III.E.4).
"""
import argparse, csv, datetime as dt, difflib, hashlib, json, math, os, re, subprocess, sys, tempfile, unicodedata
import urllib.error, urllib.parse, urllib.request

AQUI = os.path.dirname(os.path.abspath(__file__))
MOTOR = os.path.dirname(AQUI)
NAOS = os.path.dirname(MOTOR)
REPO = os.path.dirname(os.path.dirname(NAOS))
COLA = os.path.join(NAOS, "cola", "aprobar")
CARPETA_AB = os.path.join(NAOS, "ab")
SUELTOS = os.path.join(CARPETA_AB, "sueltos")
MEDICION = os.path.join(NAOS, "medicion")
LIBRO = os.path.join(MEDICION, "ab-rotacion.csv")
LECTURAS = os.path.join(MEDICION, "ab-lecturas.csv")
NATIVO_CSV = os.path.join(MEDICION, "ab-nativo.csv")
NATIVO_MD = os.path.join(CARPETA_AB, "NATIVO.md")
REGLA = os.path.join(AQUI, "regla.json")
PUBLICADOS = os.path.join(MOTOR, "instagram", "publicados.csv")
RAW = "https://raw.githubusercontent.com/hardlypythonnmr/cpe-engine/main/"
STUDIO = "https://studio.youtube.com/video/{}/edit"
BRAZOS = ("a", "b", "c")
HIPOTESIS = {"a": "control", "b": "concreto", "c": "tu"}
CANALES = {"naos": "naos", "deedee": "mercury"}  # line channel -> engine channel (motor/canales.json canal_motor)
CAMPOS_LIBRO = ["utc", "fecha_pacifico", "canal", "video", "slug", "de", "a", "titulo_ok", "miniatura_ok", "unidades",
                "resultado", "detalle", "regla", "plan", "run"]
CAMPOS_NATIVO = ["canal", "video", "slug", "titulo_a", "lista", "estado", "iniciado_utc", "resultado", "brazo", "nota"]
UTC = dt.timezone.utc
NATIVO_MARCA = "UPDATE_TITLE_NOT_ALLOWED_DURING_TEST_AND_COMPARE"


class ErrorAB(Exception):
    pass


# ---------- small helpers ----------

def ahora():
    return dt.datetime.now(UTC)


def iso(t):
    return t.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def fecha_pacifica(t=None):
    t = t or ahora()
    try:
        from zoneinfo import ZoneInfo
        return t.astimezone(ZoneInfo("America/Los_Angeles")).date()
    except Exception:  # noqa: BLE001  without tzdata: PST, right from November to March
        return (t - dt.timedelta(hours=8)).date()


def hora_pacifica(t=None):
    t = t or ahora()
    try:
        from zoneinfo import ZoneInfo
        return t.astimezone(ZoneInfo("America/Los_Angeles")).hour
    except Exception:  # noqa: BLE001
        return (t - dt.timedelta(hours=8)).hour


def sha256_bytes(b):
    return hashlib.sha256(b).hexdigest()


def sha_archivo(ruta):
    h = hashlib.sha256()
    with open(ruta, "rb") as f:
        for bloque in iter(lambda: f.read(1 << 20), b""):
            h.update(bloque)
    return h.hexdigest()


def canonico(o):
    return json.dumps(o, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def hash_regla(ruta=None):
    return sha256_bytes(open(ruta or REGLA, "rb").read())[:16]


def regla(ruta=None):
    return json.load(open(ruta or REGLA, encoding="utf-8"))


def git_oid(ruta):
    """The git blob id of a tracked file at HEAD, read from the tree (no blob is fetched)."""
    try:
        r = subprocess.run(["git", "-C", os.path.dirname(ruta) or ".", "ls-tree", "HEAD", os.path.basename(ruta)],
                           capture_output=True, text=True, timeout=30)
        partes = r.stdout.split()
        return partes[2] if len(partes) >= 3 and partes[1] == "blob" else None
    except (OSError, subprocess.SubprocessError):
        return None


def oid_de_archivo(ruta):
    r = subprocess.run(["git", "hash-object", ruta], capture_output=True, text=True, timeout=60)
    return r.stdout.strip() or None


# ---------- text checks (N's voice rules and unslop) ----------

_RAYAS = ("—", "–", "―")
_NO_X_ES_Y = [
    re.compile(r"\b(it'?s|it is|this is|that'?s|that is|he'?s|she'?s|they'?re)\s+not\b[^.?!]{0,60}[,;:]\s*(it'?s|it is|this is|that'?s|they'?re|but)\b", re.I),
    re.compile(r"\b(isn'?t|aren'?t|wasn'?t)\b[^.?!]{0,60}[,;:]\s*(it'?s|it is|they'?re|but)\b", re.I),
    re.compile(r"\bnot\s+(about|just|only|because)\b[^.?!]{0,60}\b(it'?s|but)\b", re.I),
    re.compile(r"\bno es\b[^.?!]{0,60}[,;:]\s*es\b", re.I),
    re.compile(r"\bno se trata de\b[^.?!]{0,60}\bsino\b", re.I),
]
_CEBO = re.compile(r"(you won'?t believe|shocking|gone wrong|not clickbait|must see|insane|jaw.?dropping|mind.?blowing|"
                   r"\bomg\b|\bwtf\b|no vas a creer|impactante)", re.I)
_EMOJI = re.compile("[\U0001F300-\U0001FAFF☀-➿]")


def normal(t):
    t = unicodedata.normalize("NFKD", t or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", t).strip()


def fallas_texto(t, rotulo=False):
    """Why a title (or a thumbnail label) cannot go out. Empty list = it passes."""
    f = []
    t = t or ""
    if not t.strip():
        return ["vacío"]
    if t != t.strip() or "  " in t:
        f.append("espacios de más")
    if len(t) > 100:
        f.append(f"{len(t)} caracteres (YouTube admite 100)")
    if "<" in t or ">" in t:
        f.append("lleva < o > (YouTube los rechaza en el título)")
    if any(r in t for r in _RAYAS):
        f.append("raya larga (regla de voz de N)")
    if any(p.search(t) for p in _NO_X_ES_Y):
        f.append("forma 'no es X, es Y' (regla de voz de N)")
    if t.rstrip().endswith(".") and not t.rstrip().endswith("..."):
        f.append("punto final (unslop, señal 20)")
    if _CEBO.search(t):
        f.append("cebo (políticas de YouTube: título engañoso)")
    if _EMOJI.search(t):
        f.append("emoji")
    if "#" in t:
        f.append("hashtag en el título")
    largas = [w for w in re.findall(r"[A-Za-z]{4,}", t) if w.isupper()]
    if len(largas) > 1:
        f.append("palabras en mayúsculas sostenidas (unslop, señal 18)")
    if rotulo:
        n = len(t.split())
        if n < 2 or n > 5:
            f.append(f"el rótulo tiene {n} palabras (2 a 5)")
    return f


# C7 (N, 9-nov-2026): the same closed list as aprobar.DUELO. A variant never brings grief or loneliness into a title or label
# that the approved title does not carry (the help line lives in the approved description, written for the approved title).
DUELO = ("grief", "grieving", "mourning", "funeral", "died", "passed away", "death", "miss you", "lost someone", "lonely",
         "empty chair", "no one", "duelo", "luto", "falleci", "extrano", "extraño", "soledad", "sin nadie", "ofrenda",
         "bereave", "loss of", "heartbreak", "breakup", "break-up", "suicid", "self-harm", "self harm", "crisis", "ruptura",
         "feel alone", "feels alone", "feeling alone", "felt alone", "so alone", "not alone")


def duelo_nuevo(t, a):
    """DUELO words in t that the approved title a does not have."""
    def en(x, d):
        return re.search(r"(?<!\w)" + re.escape(d), (x or "").lower())
    return [d for d in DUELO if en(t, d) and not en(a, d)]


def parecidos(a, b):
    return difflib.SequenceMatcher(None, normal(a), normal(b)).ratio()


def fallas_titulos(titulos):
    f = []
    for k in BRAZOS:
        for x in fallas_texto(titulos.get(k)) if k != "a" else ([] if (titulos.get("a") or "").strip() else ["vacío"]):
            f.append(f"título {k}: {x}")
    for k in ("b", "c"):
        if duelo_nuevo(titulos.get(k), titulos.get("a")):
            f.append(f"título {k}: trae duelo o soledad que el título aprobado no trae (C7): {duelo_nuevo(titulos.get(k), titulos.get('a'))}")
    for x, y in (("a", "b"), ("a", "c"), ("b", "c")):
        if titulos.get(x) and titulos.get(y):
            r = parecidos(titulos[x], titulos[y])
            if r >= 0.85:
                f.append(f"títulos {x} y {y} casi iguales ({r:.2f}); Test & compare pide opciones distintas")
    return f


# ---------- where sets live ----------

def carpeta_de_pieza(slug, cola=None):
    return os.path.join(cola or COLA, slug, "ab")


def carpeta_suelta(video):
    return os.path.join(SUELTOS, video)


def video_a_slug(ruta=None):
    """YouTube video id -> slug, from the line's ledger (url_short of N's approval rows)."""
    out = {}
    try:
        for r in csv.DictReader(open(ruta or PUBLICADOS, encoding="utf-8")):
            m = re.search(r"(?:shorts/|v=|youtu\.be/|/live/)([A-Za-z0-9_-]{11})", r.get("url_short") or "")
            if m:
                out[m.group(1)] = r["slug"]
    except OSError:
        pass
    return out


def carpeta_de_video(video, slugs=None, cola=None):
    """The set's folder for an uploaded video: its piece's ab/ when the piece folder exists, else sueltos/<id>."""
    slug = (slugs if slugs is not None else video_a_slug()).get(video)
    if slug and os.path.isdir(os.path.join(cola or COLA, slug)):
        return carpeta_de_pieza(slug, cola), slug
    return carpeta_suelta(video), slug


def leer_set(carpeta):
    try:
        return json.load(open(os.path.join(carpeta, "ab.json"), encoding="utf-8"))
    except (OSError, ValueError):
        return None


def hash_set(s):
    nucleo = {k: {"titulo": s["brazos"][k].get("titulo"), "miniatura": s["brazos"][k].get("miniatura"),
                  "sha256": s["brazos"][k].get("sha256"), "git_oid": s["brazos"][k].get("git_oid")} for k in BRAZOS}
    return sha256_bytes(canonico(nucleo).encode())[:16]


def ruta_miniatura(carpeta, brazo):
    m = brazo.get("miniatura")
    return os.path.normpath(os.path.join(carpeta, m)) if m else None


def fallas_set(carpeta, formato=None, pieza=None, archivos=True):
    """Why the set in `carpeta` is not valid. archivos=False skips reading the image files (a checkout without media)."""
    s = leer_set(carpeta)
    if not s:
        return [f"no hay set en {os.path.relpath(carpeta, REPO) if carpeta.startswith(REPO) else carpeta} (ab.json)"]
    f = []
    if s.get("version") != 1:
        f.append(f"versión de set desconocida {s.get('version')}")
    br = s.get("brazos") or {}
    if set(br) != set(BRAZOS):
        return f + [f"el set necesita los brazos a, b y c (tiene {sorted(br)})"]
    for k in BRAZOS:
        if br[k].get("hipotesis") != HIPOTESIS[k]:
            f.append(f"brazo {k}: hipótesis {br[k].get('hipotesis')!r}, debe ser {HIPOTESIS[k]!r}")
    titulos = {k: br[k].get("titulo") for k in BRAZOS}
    f += fallas_titulos(titulos)
    if pieza is not None and (pieza.get("titulo") or "").strip() != (titulos["a"] or "").strip():
        f.append("el título a no es el título aprobado de pieza.json")
    for k in ("b", "c"):
        if not (s.get("porque") or {}).get(k):
            f.append(f"brazo {k}: falta el porqué (la hipótesis en una línea)")
    rot = br["c"].get("rotulo")
    for x in fallas_texto(rot, rotulo=True) + (["trae duelo o soledad (C7)"] if duelo_nuevo(rot, titulos["a"]) else []):
        f.append(f"rótulo de c: {x}")
    if br["b"].get("rotulo"):
        f.append("el brazo b no lleva texto (hipótesis concreto)")
    fmt = formato or s.get("formato")
    if fmt not in ("short", "largo"):
        f.append(f"formato {fmt!r}: short o largo")
    for k in ("b", "c"):
        fu = br[k].get("fuente") or {}
        if not fu.get("origen") or not fu.get("sha256_cuadro"):
            f.append(f"brazo {k}: sin origen del cuadro (de dónde sale la imagen)")
    if "sin modelo de imagen" not in (s.get("generador") or ""):
        f.append("el generador no dice 'sin modelo de imagen' (sin caras de IA: solo cuadros de la pieza)")
    if not (br["a"].get("miniatura") or br["a"].get("sin_miniatura")):
        f.append("brazo a: sin miniatura ni nota de por qué")
    if archivos:
        from PIL import Image
        for k in BRAZOS:
            r = ruta_miniatura(carpeta, br[k])
            if not r:
                continue
            if not os.path.exists(r):
                # a sparse checkout without media: arm a's cover counts when git has exactly the recorded blob
                if not (k == "a" and br[k].get("git_oid") and git_oid(r) == br[k]["git_oid"]):
                    f.append(f"brazo {k}: falta {os.path.basename(r)}")
                continue
            if k == "a":
                if br[k].get("sha256") and sha_archivo(r) != br[k]["sha256"]:
                    f.append("brazo a: la portada cambió desde que se hizo el set")
                continue
            if sha_archivo(r) != br[k].get("sha256"):
                f.append(f"brazo {k}: {os.path.basename(r)} no es el archivo del set (sha256)")
            if os.path.getsize(r) > 2 * 1024 * 1024:
                f.append(f"brazo {k}: pesa más de 2 MiB")
            try:
                im = Image.open(r)
                esperado = (1080, 1920) if fmt == "short" else (1280, 720)
                if im.size != esperado:
                    f.append(f"brazo {k}: {im.size[0]}x{im.size[1]}, debe ser {esperado[0]}x{esperado[1]}")
            except OSError:
                f.append(f"brazo {k}: no es una imagen")
    if s.get("hash") != hash_set(s):
        f.append("el hash del set no cuadra (se editó a mano)")
    return f


def falla_para_preparar(p, carpeta_pieza):
    """What `aprobar.py preparar` runs for a YouTube piece: '' when its set is valid, else the reason."""
    fmt = "short" if (p.get("formato") or "short") == "short" else "largo"
    f = fallas_set(os.path.join(carpeta_pieza, "ab"), fmt, pieza=p)
    if not f:
        return ""
    return ("le falta su set A/B válido (3 títulos y 3 miniaturas; N, 15-dic-2026: \"Everything that posts in YouTube "
            "should have like A/B testing\"): " + "; ".join(f[:6]) + (f" (y {len(f) - 6} más)" if len(f) > 6 else "") +
            f". Hacelo con: python3 earn/naos/motor/ab/ab.py hacer --slug {p.get('slug')} --b \"...\" --c \"...\" --rotulo \"...\"")


# ---------- making a set ----------

def escribir_set(carpeta, s):
    s["hash"] = hash_set(s)
    os.makedirs(carpeta, exist_ok=True)
    with open(os.path.join(carpeta, "ab.json"), "w", encoding="utf-8") as f:
        json.dump(s, f, ensure_ascii=False, indent=1)
        f.write("\n")
    return s


def hacer_set(carpeta, formato, titulos, rotulo, porque, cuadros, control=None, slug=None, videos=None, canal=None,
              miniatura_a=None, nota_a=None):
    """Draws b.jpg and c.jpg from `cuadros` ([(path, origin)]) and writes ab.json. titulos: {a, b, c}. control: an image
    of the control thumbnail for the distance check (optional). miniatura_a: path of arm a's thumbnail relative to
    `carpeta` (the piece's portada: '../portada.jpg'), or None with nota_a saying why."""
    import miniaturas
    f = fallas_titulos(titulos) + [f"rótulo: {x}" for x in fallas_texto(rotulo, rotulo=True)]
    if f:
        raise ErrorAB("; ".join(f))
    dibujo = miniaturas.hacer(cuadros, formato, rotulo, carpeta, control=control)
    a = {"hipotesis": "control", "titulo": titulos["a"]}
    if miniatura_a:
        a["miniatura"] = miniatura_a
        r = os.path.normpath(os.path.join(carpeta, miniatura_a))
        if os.path.exists(r) and not _es_puntero(r):
            a["sha256"] = sha_archivo(r)
        oid = git_oid(r)
        if oid:
            a["git_oid"] = oid
    else:
        a["sin_miniatura"] = nota_a or "la miniatura aprobada no está en git"
    s = {"version": 1, "slug": slug, "videos": videos or [], "canal": canal, "formato": formato, "hecho_utc": iso(ahora()),
         "brazos": {"a": a,
                    "b": {"hipotesis": "concreto", "titulo": titulos["b"], **dibujo["b"]},
                    "c": {"hipotesis": "tu", "titulo": titulos["c"], **dibujo["c"]}},
         "porque": porque, "generador": dibujo["generador"], "distancias": dibujo["distancias"], "regla": hash_regla()}
    escribir_set(carpeta, s)
    falla = fallas_set(carpeta, formato)
    if falla:
        raise ErrorAB("el set quedó inválido: " + "; ".join(falla))
    return s


def _es_puntero(ruta):
    try:
        return open(ruta, "rb").read(48).startswith(b"version https://git-lfs")
    except OSError:
        return True


def formato_de_pieza(p):
    return "short" if (p.get("formato") or "short") == "short" else "largo"


def ruta_video_pieza(p, carpeta):
    v = p.get("video_externo") or os.path.join(carpeta, p.get("video") or "video.mp4")
    return v if os.path.isabs(v) else os.path.join(carpeta, v)


def cmd_hacer(a):
    import miniaturas
    carpeta = os.path.join(a.cola or COLA, a.slug)
    p = json.load(open(os.path.join(carpeta, "pieza.json"), encoding="utf-8"))
    if "short" not in (p.get("canales") or []):
        sys.exit(f"{a.slug} no va a YouTube (canales {p.get('canales')}): no necesita set")
    at = p.get("ab_titulos") or {}
    titulos = {"a": p["titulo"], "b": a.b or at.get("b"), "c": a.c or at.get("c")}
    rotulo = a.rotulo or at.get("rotulo")
    porque = {"b": a.porque_b or at.get("porque_b") or "lo concreto que se ve, sin texto",
              "c": a.porque_c or at.get("porque_c") or "le habla a quien mira, con un rótulo corto"}
    if not (titulos["b"] and titulos["c"] and rotulo):
        sys.exit("faltan --b, --c y --rotulo (o pieza.json \"ab_titulos\": {\"b\", \"c\", \"rotulo\"})")
    video = a.video or ruta_video_pieza(p, carpeta)
    if not os.path.exists(video) or _es_puntero(video):
        sys.exit(f"no está el video de la pieza ({video}): corré esto donde esté el archivo")
    with tempfile.TemporaryDirectory() as tmp:
        cuadros = miniaturas.cuadros_de_video(video, tmp)
        portada = os.path.join(carpeta, p.get("portada") or "portada.jpg")
        control = portada if os.path.exists(portada) and not _es_puntero(portada) else None
        s = hacer_set(os.path.join(carpeta, "ab"), formato_de_pieza(p), titulos, rotulo, porque, cuadros, control=control,
                      slug=a.slug, canal=a.canal, miniatura_a="../" + (p.get("portada") or "portada.jpg"))
    print(f"set de {a.slug}: hash {s['hash']}\n  a: {titulos['a']}\n  b: {titulos['b']}\n  c: {titulos['c']} [{rotulo}]")


def cmd_lote(a):
    """ARCHIVO: [{"video", "canal", "formato", "a", "b", "c", "rotulo", "porque_b", "porque_c", "estado"}]. For each video:
    frames from its piece's video when the file is here, else YouTube's public frames (public videos only)."""
    import miniaturas
    filas = json.load(open(a.archivo, encoding="utf-8"))
    slugs = video_a_slug()
    hechos, fallas = 0, []
    for x in filas:
        vid = x["video"]
        carpeta, slug = carpeta_de_video(vid, slugs, a.cola)
        if leer_set(carpeta) and not a.rehacer and not fallas_set(carpeta, archivos=False):
            continue
        if a.solo_publicos and x.get("estado") != "publico":
            continue
        titulos = {"a": x["a"], "b": x["b"], "c": x["c"]}
        porque = {"b": x.get("porque_b") or "", "c": x.get("porque_c") or ""}
        pieza_dir = os.path.dirname(carpeta) if slug and carpeta.endswith(os.sep + "ab") else None
        with tempfile.TemporaryDirectory() as tmp:
            try:
                cuadros, control = [], None
                if pieza_dir:
                    p = json.load(open(os.path.join(pieza_dir, "pieza.json"), encoding="utf-8"))
                    v = ruta_video_pieza(p, pieza_dir)
                    if os.path.exists(v) and not _es_puntero(v):
                        cuadros = miniaturas.cuadros_de_video(v, tmp)
                    port = os.path.join(pieza_dir, p.get("portada") or "portada.jpg")
                    if os.path.exists(port) and not _es_puntero(port):
                        control = port
                if not cuadros and x.get("estado") == "publico":
                    cuadros = miniaturas.cuadros_publicos(vid, x["formato"], tmp)
                if not cuadros:
                    fallas.append((vid, "sin cuadros: ni el video de la pieza aquí ni cuadros públicos"))
                    continue
                if control is None and x.get("estado") == "publico":
                    d = miniaturas._bajar(f"https://i.ytimg.com/vi/{vid}/maxresdefault.jpg")
                    if d:
                        control = os.path.join(tmp, "control.jpg")
                        open(control, "wb").write(d)
                mini_a, nota = (("../portada.jpg", None) if pieza_dir else
                                (None, "video sin carpeta de pieza: la portada aprobada no está en git; la rotación no lo toma"))
                if pieza_dir and not git_oid(os.path.join(pieza_dir, "portada.jpg")) and not os.path.exists(os.path.join(pieza_dir, "portada.jpg")):
                    mini_a, nota = None, "la pieza no tiene portada.jpg en git"
                hacer_set(carpeta, x["formato"], titulos, x["rotulo"], porque, cuadros, control=control, slug=slug,
                          videos=[vid], canal=x.get("canal"), miniatura_a=mini_a, nota_a=nota)
                hechos += 1
                print(f"ok {vid} {slug or '-'} -> {os.path.relpath(carpeta, REPO)}")
            except Exception as e:  # noqa: BLE001  one video's failure never stops the batch; it is reported
                fallas.append((vid, str(e)[:200]))
    for v, e in fallas:
        print(f"FALLA {v}: {e}")
    print(f"lote: {hechos} sets hechos, {len(fallas)} fallas")
    return 1 if fallas else 0


def cmd_validar(a):
    carpetas = []
    if a.slug:
        carpetas = [(carpeta_de_pieza(a.slug, a.cola), a.slug)]
    elif a.carpeta:
        carpetas = [(a.carpeta, a.carpeta)]
    else:
        for raiz in (a.cola or COLA,):
            for s in sorted(os.listdir(raiz)):
                if os.path.exists(os.path.join(raiz, s, "ab", "ab.json")):
                    carpetas.append((os.path.join(raiz, s, "ab"), s))
        if os.path.isdir(SUELTOS):
            carpetas += [(os.path.join(SUELTOS, v), v) for v in sorted(os.listdir(SUELTOS))]
    malos = 0
    for c, nombre in carpetas:
        f = fallas_set(c, archivos=not a.sin_archivos)
        if f:
            malos += 1
            print(f"NO {nombre}: " + "; ".join(f))
    print(f"validar: {len(carpetas) - malos} de {len(carpetas)} sets válidos")
    return 1 if malos else 0


# ---------- the YouTube API (writes only through here) ----------

class ErrorYT(Exception):
    def __init__(self, codigo, razon, mensaje):
        super().__init__(f"HTTP {codigo} {razon}: {mensaje}")
        self.codigo, self.razon, self.mensaje = codigo, razon, mensaje

    def es_nativo(self):
        texto = f"{self.razon} {self.mensaje}".lower()
        return NATIVO_MARCA.lower() in texto or (self.codigo == 403 and ("a/b" in texto or "experiment" in texto or "test" in texto))

    def es_tope_miniaturas(self):
        return self.codigo == 429 or "uploadratelimitexceeded" in (self.razon or "").lower()


class Api:
    """Real calls with the channel's OAuth token (ytapi.Cliente refreshes it; nothing is printed)."""

    def __init__(self, canal):
        sys.path.insert(0, os.path.join(MOTOR, "youtube"))
        import ytapi
        self.cliente = ytapi.Cliente(CANALES[canal])

    def llamar(self, metodo, url, params=None, cuerpo=None, cabeceras=None):
        if params:
            url += ("&" if "?" in url else "?") + urllib.parse.urlencode(params)
        h = {"Authorization": "Bearer " + self.cliente.token(), **(cabeceras or {})}
        if isinstance(cuerpo, dict):
            cuerpo = json.dumps(cuerpo, ensure_ascii=False).encode("utf-8")
            h.setdefault("Content-Type", "application/json; charset=UTF-8")
        try:
            with urllib.request.urlopen(urllib.request.Request(url, data=cuerpo, headers=h, method=metodo), timeout=120) as r:
                crudo = r.read()
        except urllib.error.HTTPError as e:
            texto = e.read().decode("utf-8", "replace")
            try:
                err = json.loads(texto)["error"]
                razon = ((err.get("errors") or [{}])[0].get("reason")) or err.get("status") or ""
                msg = err.get("message", "") + " " + json.dumps(err.get("details") or "")
            except (ValueError, KeyError, TypeError):
                razon, msg = "", texto[:300]
            raise ErrorYT(e.code, razon, msg.strip()[:400])
        if not crudo:
            return {}
        try:
            return json.loads(crudo)
        except ValueError:
            return {"_crudo": crudo}


DATA = "https://www.googleapis.com/youtube/v3"
SUBIDA = "https://www.googleapis.com/upload/youtube/v3"


def leer_snippets(api, ids):
    out = {}
    for k in range(0, len(ids), 50):
        r = api.llamar("GET", DATA + "/videos", {"part": "snippet,status", "id": ",".join(ids[k:k + 50])})
        for x in r.get("items", []):
            out[x["id"]] = x
    return out


ESCRIBIBLE = ("title", "description", "categoryId", "tags", "defaultLanguage", "defaultAudioLanguage")


def cuerpo_titulo(item, titulo):
    sn = item["snippet"]
    nuevo = {k: sn[k] for k in ESCRIBIBLE if k in sn}
    nuevo["title"] = titulo
    return {"id": item["id"], "snippet": nuevo}


# ---------- quota ----------

def libro_cuota(canal):
    c = json.load(open(os.path.join(MOTOR, "youtube", "canales.json"), encoding="utf-8"))["canales"][CANALES[canal]]
    return os.path.join(NAOS, c["cuota_libro"])


def gastado_hoy(canal, t=None, ruta=None):
    """(total of the channel's project today, the rotation's part) from the channel's quota ledger, Pacific day."""
    dia = fecha_pacifica(t).isoformat()
    total = ab = 0
    try:
        for r in csv.reader(open(ruta or libro_cuota(canal), encoding="utf-8")):
            if len(r) >= 5 and r[0] == dia and r[4].isdigit():
                total += int(r[4])
                ab += int(r[4]) if r[3].startswith("ab ") else 0
    except OSError:
        pass
    return total, ab


def cabe(costo, total, ab, rg):
    q = rg["cuota"]
    return ab + costo <= q["tope_dia_por_canal"] and 10_000 - total - costo >= q["reserva_para_subidas"]


def anotar_cuota(canal, operacion, unidades, ruta=None, t=None):
    sys.path.insert(0, MOTOR)
    import cuota_yt
    previa = os.environ.get("NAOS_CUOTA_YT")
    os.environ["NAOS_CUOTA_YT"] = ruta or libro_cuota(canal)
    try:
        cuota_yt.anotar("margen", "ab " + operacion, unidades, ahora=t)
    finally:
        if previa is None:
            os.environ.pop("NAOS_CUOTA_YT", None)
        else:
            os.environ["NAOS_CUOTA_YT"] = previa


# ---------- the schedule (pure) ----------

def brazo_en(entrada, dia, rg):
    """Which arm the plan wants live on Pacific `dia` for one video (or None before it starts). After the last cycle, or once
    the entry has a decision, the decided arm ('a' by default)."""
    inicio = dt.date.fromisoformat(entrada["inicio"])
    if dia < inicio:
        return None
    if entrada.get("decision"):
        return entrada["decision"]
    n = (dia - inicio).days // rg["periodo_dias_pacifico"]
    orden = rg["orden_ciclos"]
    ciclo, pos = divmod(n, len(BRAZOS))
    if ciclo >= rg["ciclos_max"]:
        return "a"
    return orden[ciclo % len(orden)][pos]


def ciclo_de(entrada, dia, rg):
    inicio = dt.date.fromisoformat(entrada["inicio"])
    return ((dia - inicio).days // rg["periodo_dias_pacifico"]) // len(BRAZOS)


# ---------- the ledger ----------

def leer_libro(ruta=None):
    try:
        return list(csv.DictReader(open(ruta or LIBRO, encoding="utf-8")))
    except OSError:
        return []


def anotar_libro(fila, ruta=None):
    r = ruta or LIBRO
    nuevo = not os.path.exists(r)
    os.makedirs(os.path.dirname(r), exist_ok=True)
    with open(r, "a", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, CAMPOS_LIBRO)
        if nuevo:
            w.writeheader()
        w.writerow({k: fila.get(k, "") for k in CAMPOS_LIBRO})


def estado_en_libro(filas, canal, video):
    """(arm live per the ledger, paused?, reason). Never touched: ('a', False, '')."""
    vivo, pausa, motivo = "a", False, ""
    for r in filas:
        if r["canal"] != canal or r["video"] != video:
            continue
        if r["resultado"] == "cambiado" and r["titulo_ok"] == "si" and r["miniatura_ok"] == "si":
            vivo = r["a"]
        elif r["resultado"] in ("nativo", "pausa", "fuera", "medio"):
            pausa, motivo = True, r["resultado"] + (": " + r["detalle"] if r["detalle"] else "")
        elif r["resultado"] == "reanudar":
            pausa, motivo = False, ""
    return vivo, pausa, motivo


# ---------- plan ----------

def plan_ruta(canal):
    return os.path.join(CARPETA_AB, f"plan-{canal}.json")


def leer_plan(canal, ruta=None):
    try:
        return json.load(open(ruta or plan_ruta(canal), encoding="utf-8"))
    except (OSError, ValueError):
        return None


def hash_plan(p):
    nucleo = {"regla": p["regla"], "videos": [{k: v.get(k) for k in ("video", "inicio", "set_hash", "titulos")} for v in p["videos"]]}
    return sha256_bytes(canonico(nucleo).encode())[:16]


def es_short(v):
    vert = not v.get("ancho") or (v.get("alto") or 0) >= (v.get("ancho") or 0)
    return v.get("seg", 0) <= 180 and vert


def estado_video(v, t=None):
    if v.get("privacidad") == "public":
        return "publico"
    if v.get("privacidad") == "private" and v.get("publishAt") and v["publishAt"] > iso(t or ahora()):
        return "programado"
    return v.get("privacidad") or "?"


def impresiones_por_video(carpeta):
    """{video: thumbnail impressions per day} from reach report CSVs in `carpeta` (outside git)."""
    tot, dias = {}, set()
    if not carpeta or not os.path.isdir(carpeta):
        return {}
    for n in sorted(os.listdir(carpeta)):
        if not n.endswith(".csv"):
            continue
        for r in csv.DictReader(open(os.path.join(carpeta, n), encoding="utf-8")):
            dias.add(r["date"])
            tot[r["video_id"]] = tot.get(r["video_id"], 0) + int(r["video_thumbnail_impressions"] or 0)
    return {v: round(i / max(1, len(dias)), 2) for v, i in tot.items()}


def hacer_plan(canal, inventario, alcance, inicio, rg, slugs=None, cola=None, nativos=None, maximo=None):
    """The rotation plan (pure but for reading the sets). Returns (plan, exclusions)."""
    slugs = video_a_slug() if slugs is None else slugs
    nativos = nativos or set()
    candidatos, fuera = [], []
    for v in inventario:
        vid = v["id"]
        est = estado_video(v)
        carpeta, slug = carpeta_de_video(vid, slugs, cola)
        s = leer_set(carpeta)
        motivo = None
        if est != "publico":
            motivo = f"{est}: entra cuando sea público" if est == "programado" else f"{est}: no está a la vista"
        elif v.get("ninos"):
            motivo = "hecho para niños"
        elif vid in nativos:
            motivo = "en Test & compare de N"
        elif not s:
            motivo = "sin set"
        elif fallas_set(carpeta, archivos=False):
            motivo = "set inválido: " + "; ".join(fallas_set(carpeta, archivos=False))[:120]
        elif not s["brazos"]["a"].get("miniatura"):
            motivo = "sin la miniatura a en git (no se podría volver a la aprobada)"
        if motivo:
            fuera.append({"video": vid, "slug": slug, "titulo": v.get("titulo"), "motivo": motivo})
            continue
        candidatos.append((alcance.get(vid, 0.0), v, carpeta, slug, s))
    candidatos.sort(key=lambda c: (-c[0], c[1]["id"]))
    tope = maximo or rg["max_videos_a_la_vez"]
    videos = []
    for i, (imp, v, carpeta, slug, s) in enumerate(candidatos):
        if i >= tope:
            fuera.append({"video": v["id"], "slug": slug, "titulo": v.get("titulo"),
                          "motivo": f"fuera del cupo ({tope} a la vez por la cuota); entra cuando se libere uno"})
            continue
        vivo = v.get("titulo") or s["brazos"]["a"]["titulo"]
        titulos = {"a": vivo, "b": s["brazos"]["b"]["titulo"], "c": s["brazos"]["c"]["titulo"]}
        e = {"video": v["id"], "slug": slug, "formato": "short" if es_short(v) else "largo",
             "inicio": (inicio + dt.timedelta(days=i % 2)).isoformat(), "fase": i % 2,
             "set": os.path.relpath(carpeta, REPO), "set_hash": s["hash"], "titulos": titulos,
             "titulo_a_aprobado": s["brazos"]["a"]["titulo"],
             "miniaturas": {k: os.path.relpath(ruta_miniatura(carpeta, s["brazos"][k]), REPO) for k in BRAZOS},
             "miniatura_sha": {k: s["brazos"][k].get("sha256") for k in BRAZOS},
             "miniatura_oid": {k: s["brazos"][k].get("git_oid") for k in BRAZOS if s["brazos"][k].get("git_oid")},
             "rotulo_c": s["brazos"]["c"].get("rotulo"), "impresiones_dia": imp}
        e["calendario"] = calendario(e, rg)
        videos.append(e)
    p = {"canal": canal, "regla": hash_regla(), "hecho_utc": iso(ahora()), "inicio": inicio.isoformat(), "activo": False,
         "nota": "Inactive until N's word on this list. ab.py rotar --de-verdad refuses while activo is false.",
         "videos": videos, "fuera": fuera}
    p["hash"] = hash_plan(p)
    return p


def reiniciar(p, inicio, rg, nota=""):
    """The same plan (videos, sets, titles) counted afresh from `inicio`: days before it are not read any more."""
    for e in p["videos"]:
        e["inicio"] = (inicio + dt.timedelta(days=e["fase"])).isoformat()
        e["calendario"] = calendario(e, rg)
    p["inicio"], p["reinicio"] = inicio.isoformat(), {"utc": iso(ahora()), "nota": nota}
    p["hash"] = hash_plan(p)
    return p


def cmd_reiniciar(a):
    p, rg = leer_plan(a.canal), regla()
    inicio = dt.date.fromisoformat(a.inicio)
    if inicio < fecha_pacifica():
        sys.exit("el reinicio no puede ser en el pasado")
    reiniciar(p, inicio, rg, a.nota)
    if a.seco:
        print(json.dumps({"inicio": p["inicio"], "hash": p["hash"], "videos": len(p["videos"])}))
        return 0
    json.dump(p, open(plan_ruta(a.canal), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    open(os.path.join(CARPETA_AB, f"PLAN-{a.canal}.md"), "w", encoding="utf-8").write(plan_md(p, rg))
    print(f"plan {a.canal}: cuenta de nuevo desde {p['inicio']}, hash {p['hash']}")
    return 0


def calendario(e, rg):
    """[(first Pacific day, arm)] of the whole test, cycle by cycle."""
    inicio = dt.date.fromisoformat(e["inicio"])
    out, n = [], rg["periodo_dias_pacifico"]
    for ciclo in range(rg["ciclos_max"]):
        for pos, b in enumerate(rg["orden_ciclos"][ciclo % len(rg["orden_ciclos"])]):
            out.append([(inicio + dt.timedelta(days=(ciclo * 3 + pos) * n)).isoformat(), b])
    out.append([(inicio + dt.timedelta(days=rg["ciclos_max"] * 3 * n)).isoformat(), "fin (ganador o a)"])
    return out


def plan_md(p, rg):
    L = [f"# A/B rotation plan, {p['canal']} ({'ACTIVE: ' + p.get('nota', '') if p.get('activo') else 'inactive until N' + chr(39) + 's word'})", "",
         f"Rule `earn/naos/motor/ab/regla.json` v{rg['version']} (hash {p['regla']}), plan hash {p['hash']}, made {p['hecho_utc']}.",
         f"Start {p['inicio']} (Pacific day). Every 2 Pacific days the arm changes in the order abc, bca, cab, at most 6 cycles "
         "(36 days); half the videos start one day later so swaps split across days. Swaps run at about 00:07 PT (08:07 UTC).",
         f"Videos in rotation: {len(p['videos'])}. Left out: {len(p['fuera'])} (reasons below). Quota: at most "
         f"{rg['cuota']['tope_dia_por_canal']} units a Pacific day for this channel, 101 per swap.", "",
         "| # | video | format | imp./day | a (live title) | b (concreto) | c (tu) and its label | first swaps |",
         "|---|---|---|---|---|---|---|---|"]
    for i, e in enumerate(p["videos"], 1):
        cal = ", ".join(f"{d[5:]} {b}" for d, b in e["calendario"][:4])
        L.append(f"| {i} | [{e['video']}](https://youtu.be/{e['video']}) | {e['formato']} | {e['impresiones_dia']} | "
                 f"{_md(e['titulos']['a'])} | {_md(e['titulos']['b'])} | {_md(e['titulos']['c'])} [{_md(e['rotulo_c'] or '')}] | {cal} |")
    L += ["", "Thumbnails of each video: `" + "`, `".join(["a", "b", "c"]) + "` in the set folder (column set of the JSON).", "",
          "## Left out", "", "| video | slug | why |", "|---|---|---|"]
    for f in p["fuera"]:
        L.append(f"| {f['video']} | {f.get('slug') or '-'} | {_md(f['motivo'])} |")
    return "\n".join(L) + "\n"


def _md(t):
    return (t or "").replace("|", "/").replace("\n", " ")


def cmd_plan(a):
    rg = regla()
    inv = json.load(open(a.inventario, encoding="utf-8"))
    inv = inv["videos"] if isinstance(inv, dict) else inv
    inicio = dt.date.fromisoformat(a.inicio) if a.inicio else fecha_pacifica() + dt.timedelta(days=1)
    nativos = {r["video"] for r in _leer_nativo() if r.get("estado") in ("en-curso", "terminado")}
    p = hacer_plan(a.canal, inv, impresiones_por_video(a.alcance), inicio, rg, nativos=nativos)
    if a.seco:
        print(json.dumps({"videos": len(p["videos"]), "fuera": len(p["fuera"]), "hash": p["hash"]}))
        return 0
    os.makedirs(CARPETA_AB, exist_ok=True)
    json.dump(p, open(plan_ruta(a.canal), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    open(os.path.join(CARPETA_AB, f"PLAN-{a.canal}.md"), "w", encoding="utf-8").write(plan_md(p, rg))
    print(f"plan {a.canal}: {len(p['videos'])} videos en rotación, {len(p['fuera'])} fuera, hash {p['hash']}, inactivo")
    return 0


# ---------- rotation ----------

def rotar(canal, plan, rg, api, hoy=None, de_verdad=False, libro=None, ruta_cuota=None, run="", sal=print, t=None):
    """Applies today's swaps. Returns a summary dict. Dry (de_verdad False): reads the live snippets, writes nothing."""
    hoy = hoy or fecha_pacifica(t)
    if plan.get("regla") != hash_regla():
        raise ErrorAB(f"el plan es de la regla {plan.get('regla')} y la regla vigente es {hash_regla()}: plan nuevo")
    if hash_plan(plan) != plan.get("hash"):
        raise ErrorAB("el plan se editó a mano después de hecho (hash)")
    if de_verdad and not plan.get("activo"):
        raise ErrorAB("el plan no está activo: falta la palabra de N sobre la lista (activo: true por commit)")
    filas = leer_libro(libro)
    pendientes = []
    for e in plan["videos"]:
        quiere = brazo_en(e, hoy, rg)
        if quiere is None:
            continue
        vivo, pausa, motivo = estado_en_libro(filas, canal, e["video"])
        if pausa:
            sal(f"{e['video']}: en pausa ({motivo}); no se toca")
            continue
        if quiere != vivo:
            pendientes.append((e, vivo, quiere))
    # The day's cap fits 19 swaps: whoever has waited longest goes first, or the end of the list never gets a turn.
    ultimo = {f["video"]: f["utc"] for f in sorted(filas, key=lambda f: f["utc"]) if f["canal"] == canal and f["resultado"] == "cambiado"}
    pendientes.sort(key=lambda x: ultimo.get(x[0]["video"], ""))
    resumen = {"dia": hoy.isoformat(), "pendientes": len(pendientes), "cambiados": 0, "unidades": 0, "saltados": []}
    if not pendientes:
        sal(f"{canal} {hoy}: nada que cambiar hoy")
        return resumen
    vivos = leer_snippets(api, [e["video"] for e, _, _ in pendientes])
    lectura = 1 + len(pendientes) // 50
    if de_verdad:
        anotar_cuota(canal, "videos.list", lectura, ruta_cuota, t)
    resumen["unidades"] += lectura
    total, ab = gastado_hoy(canal, t, ruta_cuota)
    for e, de, a_ in pendientes:
        vid = e["video"]
        item = vivos.get(vid)
        fila = {"utc": iso(t or ahora()), "fecha_pacifico": hoy.isoformat(), "canal": canal, "video": vid, "slug": e.get("slug") or "",
                "de": de, "a": a_, "titulo_ok": "no", "miniatura_ok": "no", "unidades": 0, "regla": plan["regla"],
                "plan": plan["hash"], "run": run}
        if not item:
            fila.update(resultado="pausa", detalle="el video no se encontró con el token del canal")
            _salta(resumen, fila, de_verdad, libro, sal)
            continue
        if (item.get("status") or {}).get("privacyStatus") != "public":
            fila.update(resultado="pausa", detalle=f"ya no es público ({item['status'].get('privacyStatus')})")
            _salta(resumen, fila, de_verdad, libro, sal)
            continue
        esperado = e["titulos"][de]
        if item["snippet"]["title"] != esperado:
            fila.update(resultado="fuera", detalle=f"el título vivo no es el que dejó la rotación ({de}); se pausa y no se pisa")
            _salta(resumen, fila, de_verdad, libro, sal)
            continue
        if not cabe(rg["cuota"]["costo_cambio"] - 1, total, ab, rg):
            fila.update(resultado="cuota", detalle=f"hoy van {total} unidades del proyecto ({ab} de la rotación)")
            _salta(resumen, fila, de_verdad, libro, sal)
            break
        miniatura = os.path.join(REPO, e["miniaturas"][a_])
        if not de_verdad:
            sal(f"SECO {vid}: {de} -> {a_}: título «{e['titulos'][a_]}», miniatura {e['miniaturas'][a_]} (100 unidades)")
            resumen["cambiados"] += 1
            total, ab = total + 100, ab + 100
            continue
        try:
            if not os.path.exists(miniatura):
                _traer([miniatura])
            datos = open(miniatura, "rb").read()
            if _es_puntero(miniatura):
                raise ErrorAB(f"{e['miniaturas'][a_]} es un puntero de LFS, no la imagen")
            sha = (e.get("miniatura_sha") or {}).get(a_)
            oid = (e.get("miniatura_oid") or {}).get(a_)
            if sha and sha256_bytes(datos) != sha:
                raise ErrorAB("la miniatura cambió desde el plan (sha256)")
            if not sha and oid and oid_de_archivo(miniatura) != oid:
                raise ErrorAB("la miniatura cambió desde el plan (git)")
            if not sha and not oid:
                raise ErrorAB("el plan no fija la huella de esta miniatura")
            api.llamar("POST", SUBIDA + "/thumbnails/set", {"videoId": vid, "uploadType": "media"}, datos,
                       {"Content-Type": "image/jpeg"})
            fila["miniatura_ok"] = "si"
            fila["unidades"] += 50
            anotar_cuota(canal, "thumbnails.set", 50, ruta_cuota, t)
        except ErrorYT as x:
            fila.update(resultado="nativo" if x.es_nativo() else ("tope-miniaturas" if x.es_tope_miniaturas() else "error"),
                        detalle=str(x)[:200])
            _salta(resumen, fila, True, libro, sal)
            if x.es_tope_miniaturas():
                break
            continue
        except (OSError, ErrorAB) as x:
            fila.update(resultado="error", detalle=str(x)[:200])
            _salta(resumen, fila, True, libro, sal)
            continue
        try:
            api.llamar("PUT", DATA + "/videos", {"part": "snippet"}, cuerpo_titulo(item, e["titulos"][a_]))
            fila["titulo_ok"] = "si"
            fila["unidades"] += 50
            anotar_cuota(canal, "videos.update", 50, ruta_cuota, t)
            fila.update(resultado="cambiado", detalle="")
        except ErrorYT as x:
            fila.update(resultado="nativo" if x.es_nativo() else "medio",
                        detalle="miniatura puesta, título no: " + str(x)[:180])
        anotar_libro(fila, libro)
        total, ab = total + fila["unidades"], ab + fila["unidades"]
        resumen["unidades"] += fila["unidades"]
        if fila["resultado"] == "cambiado":
            resumen["cambiados"] += 1
            sal(f"{vid}: {de} -> {a_} hecho")
        else:
            resumen["saltados"].append((vid, fila["resultado"]))
            sal(f"{vid}: {fila['resultado']} ({fila['detalle']})")
    sal(f"{canal} {hoy}: {resumen['cambiados']} cambios {'hechos' if de_verdad else '(seco)'}, {len(resumen['saltados'])} saltados, "
        f"{resumen['unidades']} unidades{' gastadas' if de_verdad else ' leídas'}")
    return resumen


def _salta(resumen, fila, escribir, libro, sal):
    resumen["saltados"].append((fila["video"], fila["resultado"]))
    sal(f"{fila['video']}: {fila['resultado']} ({fila['detalle']})")
    if escribir:
        anotar_libro(fila, libro)


def _traer(rutas):
    """A checkout without the images (the Action's sparse clone): fetch just these files from HEAD (registro.materializar)."""
    sys.path.insert(0, os.path.join(MOTOR, "aprobar"))
    import registro
    return registro.materializar(rutas)


PARAR = os.path.join(CARPETA_AB, "PARAR")


def valvula_abierta(canal):
    """The A/B stop: a file earn/naos/ab/PARAR (any content) stops every live swap of every channel; a file PARAR-<canal>
    stops one channel. The rotation never reads publicar's valves (PUBLICAR_*): those belong to posting."""
    return not (os.path.exists(PARAR) or os.path.exists(f"{PARAR}-{canal}"))


def cmd_rotar(a):
    rg = regla()
    p = leer_plan(a.canal)
    if not p:
        sys.exit(f"no hay plan de {a.canal} (ab.py plan)")
    if a.de_verdad and not valvula_abierta(a.canal):
        sys.exit(f"earn/naos/ab/PARAR (o PARAR-{a.canal}) existe: nada se cambia")
    hoy = dt.date.fromisoformat(a.hoy) if a.hoy else None
    api = Api(a.canal)
    r = rotar(a.canal, p, rg, api, hoy=hoy, de_verdad=a.de_verdad, run=os.environ.get("GITHUB_RUN_ID", ""))
    return 0 if not [s for s in r["saltados"] if s[1] in ("error", "medio")] else 1


# ---------- reading and judging ----------

def dias_por_brazo(filas_libro, canal, video, plan_entrada, rg, hasta):
    """{Pacific day: arm} for the days that count (regla 'dia_mixto'): the arm was fully live from before 01:00 PT."""
    cambios = sorted((r for r in filas_libro if r["canal"] == canal and r["video"] == video), key=lambda r: r["utc"])
    inicio = dt.date.fromisoformat(plan_entrada["inicio"])
    vivo, out, d = "a", {}, inicio
    por_dia = {}
    for r in cambios:
        por_dia.setdefault(r["fecha_pacifico"], []).append(r)
        if r["fecha_pacifico"] < plan_entrada["inicio"] and r["resultado"] == "cambiado":
            vivo = r["a"]  # a restarted plan begins with what was really live
    pausado = False
    while d <= hasta:
        del_dia = por_dia.get(d.isoformat(), [])
        mixto = False
        for r in del_dia:
            if r["resultado"] == "cambiado":
                vivo = r["a"]
                t = dt.datetime.strptime(r["utc"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)
                if hora_pacifica(t) >= 1:
                    mixto = True
            elif r["resultado"] in ("medio", "nativo", "fuera", "pausa"):
                pausado, mixto = True, True
        if not mixto and not pausado:
            out[d.isoformat()] = vivo
        d += dt.timedelta(days=1)
    return out


def z_una_cola(c1, n1, c2, n2):
    """One-sided z for p1 > p2 (pooled). Returns (z, p)."""
    if n1 == 0 or n2 == 0:
        return 0.0, 1.0
    p = (c1 + c2) / (n1 + n2)
    se = math.sqrt(p * (1 - p) * (1 / n1 + 1 / n2)) if 0 < p < 1 else 0
    if se == 0:
        return 0.0, 1.0
    z = (c1 / n1 - c2 / n2) / se
    return z, 0.5 * math.erfc(z / math.sqrt(2))


def veredicto(dias, brazos_dia, rg, ciclos_completos, duracion=None, formato="short"):
    """dias: {day: (impressions, clicks)}; brazos_dia: {day: arm}. Returns (verdict, detail): 'seguir', 'ganador:x' or
    'a:<why>'. duracion: {arm: averageViewDuration} for the guard of a long."""
    if ciclos_completos < rg["ciclos_min"]:
        return "seguir", f"{ciclos_completos} ciclos de {rg['ciclos_min']}"
    imp = {k: 0 for k in BRAZOS}
    clk = {k: 0 for k in BRAZOS}
    for d, b in brazos_dia.items():
        i, c = dias.get(d, (0, 0))
        imp[b] += i
        clk[b] += c
    falta = [k for k in BRAZOS if imp[k] < rg["impresiones_min_por_brazo"]]
    if falta:
        if ciclos_completos >= rg["ciclos_max"]:
            return "a:pocas-impresiones", f"impresiones {imp}"
        return "seguir", f"faltan impresiones en {falta}: {imp}"
    ctr = {k: clk[k] / imp[k] for k in BRAZOS}
    mejor = max(BRAZOS, key=lambda k: (ctr[k], k == "a"))
    alfa = rg["alfa"] / 2
    pasa = all(z_una_cola(clk[mejor], imp[mejor], clk[k], imp[k])[1] < alfa for k in BRAZOS if k != mejor)
    detalle = f"ctr {({k: round(v * 100, 2) for k, v in ctr.items()})} impresiones {imp}"
    if pasa and mejor != "a" and formato == "largo" and duracion:
        if (duracion.get(mejor) or 0) < 0.9 * (duracion.get("a") or 0):
            pasa = False
            detalle += " (guardia de duración)"
    if pasa:
        return f"ganador:{mejor}", detalle
    if ciclos_completos >= rg["ciclos_max"]:
        return "a:sin-ganador", detalle
    return "seguir", detalle


def ciclos_ganados(dias, brazos_dia, entrada, rg, brazo):
    ganados = 0
    por_ciclo = {}
    for d, b in brazos_dia.items():
        c = ciclo_de(entrada, dt.date.fromisoformat(d), rg)
        i, k = dias.get(d, (0, 0))
        x = por_ciclo.setdefault(c, {b2: [0, 0] for b2 in BRAZOS})
        x[b][0] += i
        x[b][1] += k
    for c, x in por_ciclo.items():
        ctr = {b: (x[b][1] / x[b][0]) if x[b][0] else -1 for b in BRAZOS}
        if max(ctr, key=ctr.get) == brazo and ctr[brazo] >= 0:
            ganados += 1
    return ganados


def cmh(tablas):
    """Cochran-Mantel-Haenszel for 2x2 tables [(clicks_x, imp_x, clicks_a, imp_a)] stratified by video. Returns (chi2, p,
    common odds ratio) or None when nothing can be said."""
    num = den = 0.0
    sum_a = sum_e = sum_v = 0.0
    for cx, nx, ca, na in tablas:
        n = nx + na
        if n < 2 or nx == 0 or na == 0:
            continue
        m1 = cx + ca
        m0 = n - m1
        sum_a += cx
        sum_e += nx * m1 / n
        sum_v += nx * na * m1 * m0 / (n * n * (n - 1))
        num += cx * (na - ca) / n
        den += (nx - cx) * ca / n
    if sum_v <= 0:
        return None
    chi2 = (abs(sum_a - sum_e) - 0.5) ** 2 / sum_v
    p = math.erfc(math.sqrt(max(chi2, 0) / 2))
    return round(chi2, 3), round(p, 4), (round(num / den, 3) if den else None)


def leer_alcance_api(api, canal, desde, crear=False, sal=print):
    """Reach report rows {(video, day): (impressions, clicks)} from the Reporting API (read only; crear=True creates the
    channel_reach_basic_a1 job when the channel has none: that is the only write here, and it is not public)."""
    base = "https://youtubereporting.googleapis.com/v1"
    jobs = api.llamar("GET", base + "/jobs").get("jobs", [])
    job = next((j for j in jobs if j["reportTypeId"] == "channel_reach_basic_a1"), None)
    if not job:
        if not crear:
            sal(f"{canal}: no hay trabajo channel_reach_basic_a1; con --crear-trabajo se crea (los informes llegan ~48 h después)")
            return {}
        job = api.llamar("POST", base + "/jobs", cuerpo={"reportTypeId": "channel_reach_basic_a1", "name": "cpe-ab-alcance"})
        sal(f"{canal}: trabajo de alcance creado ({job.get('id')})")
        return {}
    out, tok = {}, None
    vistos = {}
    while True:
        params = {"startTimeAtOrAfter": desde.strftime("%Y-%m-%dT00:00:00Z"), "pageSize": 100}
        if tok:
            params["pageToken"] = tok
        r = api.llamar("GET", f"{base}/jobs/{job['id']}/reports", params)
        for rep in r.get("reports", []):
            k = rep["startTime"]
            if k not in vistos or rep["createTime"] > vistos[k]["createTime"]:
                vistos[k] = rep
        tok = r.get("nextPageToken")
        if not tok:
            break
    for rep in vistos.values():
        crudo = api.llamar("GET", rep["downloadUrl"]).get("_crudo", b"")
        texto = crudo.decode("utf-8", "replace") if isinstance(crudo, bytes) else ""
        for f in csv.DictReader(texto.splitlines()):
            d = f["date"]
            dia = f"{d[:4]}-{d[4:6]}-{d[6:]}"
            i = int(f["video_thumbnail_impressions"] or 0)
            c = round(i * float(f["video_thumbnail_impressions_ctr"] or 0))
            out[(f["video_id"], dia)] = (i, c)
    return out


def cmd_leer(a):
    rg = regla()
    p = leer_plan(a.canal)
    api = Api(a.canal)
    if not p:
        leer_alcance_api(api, a.canal, ahora() - dt.timedelta(days=30), crear=a.crear_trabajo)
        print("sin plan: solo se miró el trabajo de alcance")
        return 0
    desde = dt.datetime.combine(dt.date.fromisoformat(p["inicio"]), dt.time(), UTC) - dt.timedelta(days=1)
    filas_alc = leer_alcance_api(api, a.canal, desde, crear=a.crear_trabajo)
    libro = leer_libro()
    hasta = max((dt.date.fromisoformat(d) for _, d in filas_alc), default=fecha_pacifica() - dt.timedelta(days=3))
    tablas = {"b": [], "c": []}
    salida = []
    for e in p["videos"]:
        bd = dias_por_brazo(libro, a.canal, e["video"], e, rg, hasta)
        dias = {d: filas_alc.get((e["video"], d), (0, 0)) for d in bd}
        completos = max(0, ciclo_de(e, hasta + dt.timedelta(days=1), rg))
        v, det = veredicto(dias, bd, rg, completos, formato=e["formato"])
        if v.startswith("ganador:") and ciclos_ganados(dias, bd, e, rg, v.split(":")[1]) < rg["ciclos_ganados_min"]:
            v, det = ("a:sin-ganador" if completos >= rg["ciclos_max"] else "seguir"), det + " (no gana 2 ciclos)"
        salida.append((e["video"], v, det))
        for x in ("b", "c"):
            ix = sum(dias[d][0] for d in bd if bd[d] == x)
            cx = sum(dias[d][1] for d in bd if bd[d] == x)
            ia = sum(dias[d][0] for d in bd if bd[d] == "a")
            ca = sum(dias[d][1] for d in bd if bd[d] == "a")
            tablas[x].append((cx, ix, ca, ia))
    finales = 0
    for vid, v, det in salida:
        print(f"{vid}: {v} ({det})")
        if a.anotar and v != "seguir":
            for e in p["videos"]:
                if e["video"] == vid and not e.get("decision"):
                    e["decision"] = v.split(":")[1] if v.startswith("ganador:") else "a"
                    e["decision_detalle"] = f"{v} {det} ({iso(ahora())})"
                    finales += 1
    if a.anotar and finales:
        json.dump(p, open(plan_ruta(a.canal), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print(f"{finales} decisiones anotadas en el plan; la rotación pone ese brazo y deja el video")
    for x in ("b", "c"):
        print(f"serie {HIPOTESIS[x]} contra control: {cmh(tablas[x]) or 'sin datos todavía'}")
    return 0


# ---------- checklists for longs (Test & compare) ----------

def _leer_nativo(ruta=None):
    try:
        return list(csv.DictReader(open(ruta or NATIVO_CSV, encoding="utf-8")))
    except OSError:
        return []


def lista_md(video, slug, carpeta, s, vivo=None):
    br = s["brazos"]
    rel = os.path.relpath(carpeta, REPO)
    links = {k: (RAW + os.path.relpath(ruta_miniatura(carpeta, br[k]), REPO)) if br[k].get("miniatura") else None for k in BRAZOS}
    t = {k: br[k]["titulo"] for k in BRAZOS}
    if vivo:
        t["a"] = vivo
    L = [f"# Test & compare: {t['a']}", "",
         f"Video `{video}`{' (' + slug + ')' if slug else ''}. Open: {STUDIO.format(video)}", "",
         "Do it on a computer, once the video is public (YouTube does not test private videos or Shorts).", "",
         "1. In the video's Details page, next to the thumbnail, click **A/B testing** (Test & compare).",
         "2. Choose **Title and thumbnail**.",
         f"3. Option 1 (control): title `{t['a']}` with thumbnail a: {links['a'] or 'the one already live'}",
         f"4. Option 2 (concreto): title `{t['b']}` with thumbnail b: {links['b']}",
         f"5. Option 3 (tu): title `{t['c']}` with thumbnail c: {links['c']}",
         "6. Start the test. YouTube picks the winner by watch time within about two weeks.",
         f"7. Tell Lauren \"test started {slug or video}\". The rotation stops by itself on this video: YouTube refuses "
         "title and thumbnail changes while a test runs, and the rotation marks it nativo.", "",
         f"Why b: {s.get('porque', {}).get('b', '')}", f"Why c: {s.get('porque', {}).get('c', '')}", "",
         f"Files: `{rel}/` (ab.json, b.jpg, c.jpg; a is the approved portada)."]
    return "\n".join(L) + "\n"


def cmd_lista(a):
    inv = []
    for f in a.inventario or []:
        x = json.load(open(f, encoding="utf-8"))
        inv += [dict(v, canal=x.get("canal")) for v in (x["videos"] if isinstance(x, dict) else x)]
    slugs = video_a_slug()
    previas = {r["video"]: r for r in _leer_nativo()}
    filas, md = [], ["# Test & compare tracker (longs)", "",
                     "One line per long on YouTube. N starts each test from its checklist (about a minute). Shorts and private "
                     "videos cannot be tested there; they go to the rotation (`earn/naos/ab/PLAN-<canal>.md`).", "",
                     "| channel | video | state | checklist | started | result |", "|---|---|---|---|---|---|"]
    for v in inv:
        if es_short(v) or estado_video(v) not in ("publico", "programado"):
            continue
        carpeta, slug = carpeta_de_video(v["id"], slugs)
        s = leer_set(carpeta)
        prev = previas.get(v["id"], {})
        if not s:
            estado, lista = "sin set", ""
        else:
            ruta = os.path.join(carpeta, "LISTA.md")
            if not a.seco:
                open(ruta, "w", encoding="utf-8").write(lista_md(v["id"], slug, carpeta, s, vivo=v.get("titulo")))
            lista = os.path.relpath(ruta, REPO)
            estado = prev.get("estado") or ("pendiente" if estado_video(v) == "publico" else "espera: aún privado")
        fila = {"canal": v.get("canal") or "", "video": v["id"], "slug": slug or "", "titulo_a": v.get("titulo"), "lista": lista,
                "estado": estado, "iniciado_utc": prev.get("iniciado_utc", ""), "resultado": prev.get("resultado", ""),
                "brazo": prev.get("brazo", ""), "nota": prev.get("nota", "")}
        filas.append(fila)
        enlace = f"[checklist](https://github.com/hardlypythonnmr/cpe-engine/blob/main/{lista})" if lista else "-"
        md.append(f"| {fila['canal']} | [{v['id']}]({STUDIO.format(v['id'])}) {_md(v.get('titulo'))[:60]} | {estado} | {enlace} | "
                  f"{fila['iniciado_utc']} | {fila['resultado']} |")
    if a.seco:
        print(f"lista: {len(filas)} largos (seco)")
        return 0
    with open(NATIVO_CSV, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, CAMPOS_NATIVO)
        w.writeheader()
        w.writerows(filas)
    os.makedirs(CARPETA_AB, exist_ok=True)
    open(NATIVO_MD, "w", encoding="utf-8").write("\n".join(md) + "\n")
    print(f"lista: {len(filas)} largos; {NATIVO_MD}")
    return 0


# ---------- inventory (read only) ----------

def inventario(canal, sal=print):
    sys.path.insert(0, os.path.join(MOTOR, "investigacion"))
    import yt
    yt.usar_canal(CANALES[canal])
    r = yt.yt("channels", oauth=True, part="contentDetails", mine="true")
    up = r["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
    ids, tok = set(), None
    for _ in range(40):
        p = yt.yt("playlistItems", oauth=True, part="contentDetails", playlistId=up, maxResults=50, pageToken=tok)
        ids |= {i["contentDetails"]["videoId"] for i in p.get("items", [])}
        tok = p.get("nextPageToken")
        if not tok:
            break
    ids |= set(video_a_slug())  # the line's own ledger: the uploads playlist pages are known to skip items
    ids = sorted(ids)
    canal_id = json.load(open(os.path.join(NAOS, "motor", "canales.json"), encoding="utf-8"))["canales"][canal]["plataformas"]["youtube"]["canal_id"]
    out = {}
    for k in range(0, len(ids), 50):
        v = yt.yt("videos", oauth=True, part="snippet,status,contentDetails,statistics", id=",".join(ids[k:k + 50]))
        for x in v.get("items", []):
            if x["snippet"].get("channelId") != canal_id:
                continue
            out[x["id"]] = {"id": x["id"], "titulo": x["snippet"].get("title"), "privacidad": x["status"].get("privacyStatus"),
                            "publishAt": x["status"].get("publishAt"), "publicado": x["snippet"].get("publishedAt"),
                            "seg": yt.iso_seg(x["contentDetails"].get("duration")), "ancho": None, "alto": None,
                            "ninos": x["status"].get("madeForKids"), "vistas": int((x.get("statistics") or {}).get("viewCount") or 0)}
    mios = sorted(out)
    for k in range(0, len(mios), 50):
        v = yt.yt("videos", oauth=True, part="fileDetails", id=",".join(mios[k:k + 50]))
        for x in v.get("items", []):
            vs = ((x.get("fileDetails") or {}).get("videoStreams") or [{}])[0]
            out[x["id"]]["ancho"], out[x["id"]]["alto"] = vs.get("widthPixels"), vs.get("heightPixels")
    return {"canal": canal, "leido_utc": iso(ahora()), "videos": list(out.values())}


def cmd_inventario(a):
    inv = inventario(a.canal)
    cuenta = {}
    for v in inv["videos"]:
        k = (estado_video(v), "short" if es_short(v) else "largo")
        cuenta[k] = cuenta.get(k, 0) + 1
    print(f"inventario {a.canal}: {len(inv['videos'])} videos; " + ", ".join(f"{e} {f}: {n}" for (e, f), n in sorted(cuenta.items())))
    if a.salida:
        json.dump(inv, open(a.salida, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    if a.listar:
        for v in sorted(inv["videos"], key=lambda v: v.get("publicado") or ""):
            print("\t".join([v["id"], estado_video(v), "short" if es_short(v) else "largo", str(v["seg"]), str(v["vistas"]),
                             v.get("publishAt") or "", (v.get("titulo") or "").replace("\t", " ")]))
    return 0


# ---------- the daily dispatch from latido.yml ----------

def cmd_latido(a):
    """In latido's beats from 00:00 to 01:59 PT: for each channel whose plan is active, dispatch ab.yml (modo rotar, seco
    false) once per Pacific day. Nothing to do otherwise."""
    if not 0 <= hora_pacifica() < 2:
        print("ab latido: fuera de la ventana 00:00 a 01:59 PT")
        return 0
    repo = os.environ.get("GITHUB_REPOSITORY", "hardlypythonnmr/cpe-engine")
    hoy = fecha_pacifica()
    for canal in CANALES:
        p = leer_plan(canal) or _plan_por_api(repo, canal)
        if not p or not p.get("activo"):
            print(f"ab latido {canal}: plan inactivo o ausente")
            continue
        if p.get("corre_en") == "sesion":
            print(f"ab latido {canal}: lo corre una sesión cada día, no GitHub")
            continue
        r = subprocess.run(["gh", "api", f"repos/{repo}/actions/workflows/ab.yml/runs?per_page=20"], capture_output=True,
                           text=True, timeout=60)
        corridas = json.loads(r.stdout or "{}").get("workflow_runs", []) if r.returncode == 0 else []
        ya = [x for x in corridas if f"rotar {canal}" in (x.get("display_title") or "") and "(seco)" not in (x.get("display_title") or "")
              and fecha_pacifica(dt.datetime.strptime(x["created_at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)) == hoy]
        if ya:
            print(f"ab latido {canal}: ya corrió hoy ({ya[0].get('html_url')})")
            continue
        cmd = ["gh", "workflow", "run", "ab.yml", "-R", repo, "-f", "modo=rotar", "-f", f"canal={canal}", "-f", "seco=false"]
        if a.de_verdad:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
            print(f"ab latido {canal}: {'despachado' if r.returncode == 0 else 'falló: ' + (r.stderr or '')[:200]}")
        else:
            print("ab latido (seco): " + " ".join(cmd))
    return 0


def _plan_por_api(repo, canal):
    """latido's checkout has no earn/naos/ab: read the plan from main through the API (read only)."""
    r = subprocess.run(["gh", "api", f"repos/{repo}/contents/earn/naos/ab/plan-{canal}.json?ref=main", "--jq", ".content"],
                       capture_output=True, text=True, timeout=60)
    if r.returncode:
        return None
    import base64
    try:
        return json.loads(base64.b64decode(r.stdout.strip()))
    except ValueError:
        return None


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--cola", help="the pieces folder (default cola/aprobar)")
    sub = ap.add_subparsers(dest="orden", required=True)
    v = sub.add_parser("validar")
    v.add_argument("--slug")
    v.add_argument("--carpeta")
    v.add_argument("--todas", action="store_true")
    v.add_argument("--sin-archivos", action="store_true", help="skip the image files (a checkout without media)")
    h = sub.add_parser("hacer")
    h.add_argument("--slug", required=True)
    h.add_argument("--b")
    h.add_argument("--c")
    h.add_argument("--rotulo")
    h.add_argument("--porque-b")
    h.add_argument("--porque-c")
    h.add_argument("--video", help="the piece's video when it is not in the folder")
    h.add_argument("--canal", default="naos", choices=sorted(CANALES))
    lo = sub.add_parser("lote")
    lo.add_argument("archivo")
    lo.add_argument("--solo-publicos", action="store_true")
    lo.add_argument("--rehacer", action="store_true")
    i = sub.add_parser("inventario")
    i.add_argument("--canal", required=True, choices=sorted(CANALES))
    i.add_argument("--salida")
    i.add_argument("--listar", action="store_true")
    pl = sub.add_parser("plan")
    pl.add_argument("--canal", required=True, choices=sorted(CANALES))
    pl.add_argument("--inventario", required=True)
    pl.add_argument("--alcance", help="folder of reach report CSVs (outside git)")
    pl.add_argument("--inicio")
    pl.add_argument("--seco", action="store_true")
    re_ = sub.add_parser("reiniciar", help="same plan, counted afresh from a day")
    re_.add_argument("--canal", required=True, choices=sorted(CANALES))
    re_.add_argument("--inicio", required=True)
    re_.add_argument("--nota", default="")
    re_.add_argument("--seco", action="store_true")
    r = sub.add_parser("rotar")
    r.add_argument("--canal", required=True, choices=sorted(CANALES))
    r.add_argument("--de-verdad", action="store_true")
    r.add_argument("--hoy")
    le = sub.add_parser("leer")
    le.add_argument("--canal", required=True, choices=sorted(CANALES))
    le.add_argument("--crear-trabajo", action="store_true")
    le.add_argument("--anotar", action="store_true", help="write final decisions into the plan")
    li = sub.add_parser("lista")
    li.add_argument("--inventario", nargs="*")
    li.add_argument("--seco", action="store_true")
    la = sub.add_parser("latido")
    la.add_argument("--de-verdad", action="store_true")
    a = ap.parse_args(argv)
    if getattr(a, "cola", None) is None:
        a.cola = None
    orden = {"validar": cmd_validar, "hacer": cmd_hacer, "lote": cmd_lote, "inventario": cmd_inventario, "plan": cmd_plan,
             "rotar": cmd_rotar, "leer": cmd_leer, "lista": cmd_lista, "latido": cmd_latido,
             "reiniciar": cmd_reiniciar}[a.orden]
    try:
        return orden(a) or 0
    except ErrorAB as e:
        sys.exit(f"ab: {e}")


if __name__ == "__main__":
    sys.exit(main())
