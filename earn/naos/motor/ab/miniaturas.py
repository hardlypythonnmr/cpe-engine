#!/usr/bin/env python3
"""miniaturas.py: the B and C thumbnails of an A/B set, drawn in code from the piece's own frames (Pillow, no image model).

Arm B (hypothesis "concreto"): the piece's most detailed frame, full bleed, cropped on its subject, no text.
Arm C (hypothesis "tu"): another frame of the piece, plus a 2 to 5 word label in one flat box (one weight of Inter Display
Bold, sentence case, no gradient, no shadow, no italics). Arm A is never drawn here: it is the portada N approved.

Sizes: a Short gets 1080x1920 (9:16, what YouTube shows on Shorts surfaces); a long gets 1280x720 (16:9; Test & compare
downscales every option to 480p if one is under 720p). The label stays out of the zones YouTube covers: the lower third
of a Short (title and buttons) and the bottom-right corner of a long (the duration badge).

Frames come from the caller: the piece's video (ffmpeg, `cuadros_de_video`) or, for a public video, YouTube's own frames
of it (i.ytimg.com oar1-3 for a Short, maxres1-3 for a long; `cuadros_publicos`). Every frame keeps its origin, and the
set records it, so a thumbnail can always be traced to the piece (that is the "no AI faces" check: nothing is generated).
"""
import hashlib, io, os, subprocess, urllib.request

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageStat

FUENTE = os.environ.get("AB_FUENTE", "/usr/share/fonts/opentype/inter/InterDisplay-Bold.otf")
TAM = {"short": (1080, 1920), "largo": (1280, 720)}
CALIDAD = 88
TOPE_BYTES = 2 * 1024 * 1024  # thumbnails.set takes 2 MiB for the Movies category; stay under it for every video
VERSION = "miniaturas v1"


class ErrorMiniatura(Exception):
    pass


def sha256(datos):
    return hashlib.sha256(datos).hexdigest()


def sha_archivo(ruta):
    with open(ruta, "rb") as f:
        return sha256(f.read())


def fuente(tam):
    if not os.path.exists(FUENTE):
        raise ErrorMiniatura(f"falta la fuente {FUENTE} (apt: fonts-inter); sin ella el rótulo no se dibuja igual en todas partes")
    return ImageFont.truetype(FUENTE, tam)


# ---------- frames ----------

def cuadros_de_video(video, carpeta, n=7, duracion=None):
    """n frames spread between 12 % and 88 % of the video, as PNG (no scaling, so the pixels are the piece's own).
    Returns [(path, origin)]."""
    if duracion is None:
        r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", video],
                           capture_output=True, text=True, timeout=60)
        try:
            duracion = float(r.stdout.strip())
        except ValueError:
            raise ErrorMiniatura(f"ffprobe no leyó la duración de {video}")
    os.makedirs(carpeta, exist_ok=True)
    out = []
    for i in range(n):
        t = duracion * (0.12 + 0.76 * i / max(1, n - 1))
        dest = os.path.join(carpeta, f"cuadro-{i}.png")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{t:.2f}", "-i", video, "-frames:v", "1", dest],
                       check=True, timeout=120)
        if os.path.exists(dest):
            out.append((dest, f"{os.path.basename(video)}@{t:.2f}s"))
    if not out:
        raise ErrorMiniatura(f"ffmpeg no sacó cuadros de {video}")
    return out


def cuadros_publicos(video_id, formato, carpeta, bajar=None):
    """YouTube's own frames of a public video (at about 25, 50 and 75 % of it): oar1-3 (1080x1920) for a Short,
    maxres1-3 (1280x720) for a long, hq1-3 as the fallback of a long. Returns [(path, origin)]."""
    bajar = bajar or _bajar
    os.makedirs(carpeta, exist_ok=True)
    nombres = ["oar1", "oar2", "oar3"] if formato == "short" else ["maxres1", "maxres2", "maxres3"]
    out = []
    for n in nombres:
        url = f"https://i.ytimg.com/vi/{video_id}/{n}.jpg"
        datos = bajar(url)
        if datos:
            dest = os.path.join(carpeta, f"{n}.jpg")
            open(dest, "wb").write(datos)
            out.append((dest, f"youtube:{video_id}/{n}.jpg"))
    if not out and formato != "short":
        return cuadros_publicos_hq(video_id, carpeta, bajar)
    return out


def cuadros_publicos_hq(video_id, carpeta, bajar):
    out = []
    for n in ("hq1", "hq2", "hq3"):
        datos = bajar(f"https://i.ytimg.com/vi/{video_id}/{n}.jpg")
        if datos:
            dest = os.path.join(carpeta, f"{n}.jpg")
            open(dest, "wb").write(datos)
            out.append((dest, f"youtube:{video_id}/{n}.jpg"))
    return out


def _bajar(url):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "cpe-ab/1"}), timeout=30) as r:
            return r.read() if r.status == 200 else None
    except Exception:  # noqa: BLE001  404 (no such frame) or network: the caller decides with what it got
        return None


# ---------- measures ----------

def detalle(im):
    """How much there is to see: mean edge strength plus colour spread, on a small grey copy. Flat or empty frames score low."""
    g = im.convert("L").resize((270, 480) if im.height > im.width else (480, 270))
    bordes = ImageStat.Stat(g.filter(ImageFilter.FIND_EDGES)).mean[0]
    color = sum(ImageStat.Stat(im.convert("RGB").resize((64, 64))).stddev) / 3
    return round(bordes * 2 + color, 2)


def dhash(im, lado=8):
    g = im.convert("L").resize((lado + 1, lado), Image.LANCZOS)
    p = list(g.get_flattened_data() if hasattr(g, "get_flattened_data") else g.getdata())
    bits = 0
    for y in range(lado):
        for x in range(lado):
            bits = (bits << 1) | (p[y * (lado + 1) + x] > p[y * (lado + 1) + x + 1])
    return bits


def distancia(a, b):
    return bin(dhash(a) ^ dhash(b)).count("1")


def caja_sujeto(im):
    """Bounding box of what differs from the frame's dominant colour (the background), on a small copy, scaled back."""
    p = im.convert("RGB").resize((96, int(96 * im.height / im.width)) if im.width >= im.height else (int(96 * im.width / im.height), 96))
    fondo = max(p.getcolors(p.width * p.height), key=lambda c: c[0])[1]
    w, h = p.size
    xs, ys = [], []
    for y in range(h):
        for x in range(w):
            c = p.getpixel((x, y))
            if sum(abs(c[i] - fondo[i]) for i in range(3)) > 60:
                xs.append(x)
                ys.append(y)
    if not xs:
        return (0, 0, im.width, im.height)
    k = im.width / w
    return (int(min(xs) * k), int(min(ys) * k), int((max(xs) + 1) * k), int((max(ys) + 1) * k))


def recorte(im, tam, acercar=1.0):
    """Cover-crop to the target aspect, centred on the subject box, then resize. acercar > 1 crops tighter on the subject
    (arm B shows the thing up close), never past the point where the subject box would be cut."""
    W, H = tam
    objetivo = W / H
    w, h = im.size
    if w / h > objetivo:
        cw, ch = int(h * objetivo), h
    else:
        cw, ch = w, int(w / objetivo)
    x0, y0, x1, y1 = caja_sujeto(im)
    if acercar > 1:
        sw, sh = max(1, x1 - x0), max(1, y1 - y0)
        k = min(acercar, cw / (sw * 1.15), ch / (sh * 1.15))
        if k > 1:
            cw, ch = int(cw / k), int(ch / k)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    left = int(min(max(cx - cw / 2, 0), w - cw))
    top = int(min(max(cy - ch / 2, 0), h - ch))
    return im.crop((left, top, left + cw, top + ch)).resize(tam, Image.LANCZOS)


def centro_de_control(im, formato):
    """The control thumbnail as YouTube serves it publicly (maxresdefault, 16:9). For a Short the 9:16 picture sits in the
    middle with bars at the sides: keep that middle."""
    if formato != "short" or im.width <= im.height:
        return im
    w = int(im.height * 9 / 16)
    x = (im.width - w) // 2
    return im.crop((x, 0, x + w, im.height))


def luminancia(rgb):
    def canal(c):
        c = c / 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (canal(x) for x in rgb[:3])
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contraste(a, b):
    la, lb = sorted((luminancia(a), luminancia(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


# ---------- drawing ----------

def _lineas(texto, f, ancho_max, dibujo, maximo=3):
    """Balanced lines (unslop move 16: no orphan word): the fewest lines that fit, with the longest line as short as it
    can be."""
    palabras = texto.split()
    ancho = lambda ps: dibujo.textlength(" ".join(ps), font=f)  # noqa: E731
    for n in range(1, min(maximo, len(palabras)) + 1):
        mejor = None
        for cortes in _particiones(len(palabras), n):
            lineas = [palabras[a:b] for a, b in zip((0,) + cortes, cortes + (len(palabras),))]
            peor = max(ancho(l) for l in lineas)
            if peor <= ancho_max and (mejor is None or peor < mejor[0]):
                mejor = (peor, [" ".join(l) for l in lineas])
        if mejor:
            return mejor[1]
    return [" ".join(palabras)]


def _particiones(n, partes):
    """Every way to cut n words into `partes` non-empty lines: tuples of cut positions."""
    if partes == 1:
        return [()]
    out = []
    def rec(inicio, quedan, acc):
        if quedan == 1:
            out.append(tuple(acc))
            return
        for c in range(inicio + 1, n - quedan + 2):
            rec(c, quedan - 1, acc + [c])
    rec(0, partes, [])
    return out


def rotular(im, texto, formato):
    """One flat box with the label. Dark box and white type on a light frame, the reverse on a dark frame."""
    W, H = im.size
    d = ImageDraw.Draw(im)
    tam = int(H * (0.058 if formato == "short" else 0.105))
    ancho_max = int(W * (0.84 if formato == "short" else 0.62))
    while True:
        f = fuente(tam)
        lineas = _lineas(texto, f, ancho_max, d)
        if max(d.textlength(l, font=f) for l in lineas) <= ancho_max or tam < 40:
            break
        tam = int(tam * 0.92)
    pad = int(tam * 0.42)
    alto_linea = int(tam * 1.12)
    ancho = max(int(d.textlength(l, font=f)) for l in lineas)
    caja_w, caja_h = ancho + 2 * pad, alto_linea * len(lineas) + 2 * pad - int(tam * 0.12)
    if formato == "short":  # upper third, left: Shorts put the title and the buttons on the lower third
        x0, y0 = int(W * 0.07), int(H * 0.14)
    else:  # lower left: the duration badge sits bottom right
        x0, y0 = int(W * 0.05), H - caja_h - int(H * 0.08)
    zona = im.crop((x0, y0, x0 + caja_w, y0 + caja_h)).convert("L")
    claro = ImageStat.Stat(zona).mean[0] > 128
    fondo, tinta = ((17, 17, 17), (255, 255, 255)) if claro else ((250, 248, 242), (17, 17, 17))
    d.rectangle((x0, y0, x0 + caja_w, y0 + caja_h), fill=fondo)
    y = y0 + pad - int(tam * 0.06)
    for l in lineas:
        d.text((x0 + pad, y), l, font=f, fill=tinta)
        y += alto_linea
    return {"tam_letra": tam, "lineas": lineas, "caja": [x0, y0, caja_w, caja_h], "contraste": round(contraste(fondo, tinta), 1)}


def guardar_jpg(im, ruta):
    calidad = CALIDAD
    while True:
        b = io.BytesIO()
        im.convert("RGB").save(b, "JPEG", quality=calidad, optimize=True, progressive=True)
        datos = b.getvalue()
        if len(datos) <= TOPE_BYTES or calidad <= 60:
            break
        calidad -= 6
    if len(datos) > TOPE_BYTES:
        raise ErrorMiniatura(f"{ruta} pesa {len(datos)} bytes, más que {TOPE_BYTES}")
    with open(ruta, "wb") as f:
        f.write(datos)
    return sha256(datos)


def elegir(cuadros):
    """[(path, origin)] -> (best, second): best = most detail; second = the most detailed of the rest that looks clearly
    different from best (dHash distance >= 10), else the most different one."""
    medidos = []
    for ruta, origen in cuadros:
        im = Image.open(ruta).convert("RGB")
        medidos.append((detalle(im), ruta, origen, im))
    if not medidos:
        raise ErrorMiniatura("no hay cuadros")
    medidos.sort(key=lambda m: -m[0])
    mejor = medidos[0]
    resto = medidos[1:] or medidos
    distintos = [m for m in resto if distancia(m[3], mejor[3]) >= 10]
    segundo = distintos[0] if distintos else max(resto, key=lambda m: distancia(m[3], mejor[3]))
    return mejor, segundo


def hacer(cuadros, formato, rotulo, carpeta, control=None, umbral=10):
    """Draws b.jpg and c.jpg in `carpeta`. `control` (optional) is the control thumbnail as an image path: B and C must
    look clearly different from it and from each other (dHash distance >= umbral), or this fails. Returns the arms'
    thumbnail records for ab.json."""
    if formato not in TAM:
        raise ErrorMiniatura(f"formato desconocido {formato}")
    mejor, segundo = elegir(cuadros)
    os.makedirs(carpeta, exist_ok=True)
    tam = TAM[formato]
    ctl = centro_de_control(Image.open(control).convert("RGB"), formato) if control else None
    # When the cover is itself one of the frames (a static piece, or a cover drawn from the best frame), look for the pair of
    # frames and zooms that differ from it and from each other; the order is fixed, so the same input gives the same set.
    medidos = sorted(((detalle(Image.open(r).convert("RGB")), r, o, Image.open(r).convert("RGB")) for r, o in cuadros),
                     key=lambda m: -m[0])
    pares = [(mejor, 1.6, segundo, 1.0)] + [(x, zb, y, zc) for zb in (1.6, 2.2) for zc in (1.0, 1.35)
                                            for x in medidos for y in medidos if y[1] != x[1]]
    for x, zb, y, zc in pares:
        b = recorte(x[3], tam, acercar=zb)
        c = recorte(y[3], tam, acercar=zc)
        info_c = rotular(c, rotulo, formato)
        distancias = {"b_c": distancia(b, c)}
        if ctl is not None:
            distancias.update(a_b=distancia(ctl, b), a_c=distancia(ctl, c))
        cerca = {k: v for k, v in distancias.items() if v < umbral}
        if not cerca:
            mejor, segundo, acercar_b, acercar_c = x, y, zb, zc
            break
    if cerca:
        raise ErrorMiniatura(f"miniaturas demasiado parecidas (dHash < {umbral}): {cerca}")
    sb = guardar_jpg(b, os.path.join(carpeta, "b.jpg"))
    sc = guardar_jpg(c, os.path.join(carpeta, "c.jpg"))
    return {
        "b": {"miniatura": "b.jpg", "sha256": sb, "tam": list(tam), "rotulo": None,
              "fuente": {"origen": mejor[2], "sha256_cuadro": sha_archivo(mejor[1]), "detalle": mejor[0], "acercar": acercar_b}},
        "c": {"miniatura": "c.jpg", "sha256": sc, "tam": list(tam), "rotulo": rotulo, "rotulo_info": info_c,
              "fuente": {"origen": segundo[2], "sha256_cuadro": sha_archivo(segundo[1]), "detalle": segundo[0], "acercar": acercar_c},
              "letra": {"archivo": os.path.basename(FUENTE), "sha256": sha_archivo(FUENTE)}},
        "generador": f"ab/{VERSION} (Pillow; sin modelo de imagen)",
        "distancias": distancias,
    }
