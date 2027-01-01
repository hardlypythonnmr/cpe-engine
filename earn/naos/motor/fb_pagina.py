#!/usr/bin/env python3
"""fb_pagina.py: publica en la Página de Facebook de una marca (Done Damages / Hallucinated Alpha por defecto, o Sara Salazar) una
pieza de esa marca que ya tiene el 👍 de N y ya salió en Instagram (imagen o carrusel), y lee cuánto rindió.

  python3 fb_pagina.py publicar <slug> [--marca dd|sara]               SECO (por defecto): imprime lo que haría, sin llamar a ninguna API
  python3 fb_pagina.py publicar <slug> [--marca dd|sara] --de-verdad   publica en la Página y anota el post en instagram/fb-publicados.csv
  python3 fb_pagina.py leer <slug> [--marca dd|sara] [--de-verdad]     lee del post las métricas que la API deja leer (seco: imprime qué pediría)
  python3 fb_pagina.py etiquetar <slug> --marca sara [--de-verdad]     vuelve a poner la etiqueta de IA a un post ya anotado (si falló al publicar)

Marcas (tabla PAGINAS; el id de la Página de Sara sale de canales.json): dd (sin --marca, lo de siempre), naos (solo Reels, abajo) y
sara (imagen, carrusel y Reel, 16-dic-2026). Cada marca con su token, su variable de Página y su regla de slug; una pieza de una marca
nunca sale en la Página de otra, y la Página de una marca nunca puede ser la de otra (se compara con los ids de las demás).
Sara es una persona de IA (canales.json ia_obligatoria): su pieza.json debe decir "sintetico": true y, después de publicar, el post
recibe la etiqueta de IA de Meta con POST /{post_id} is_ai_generated=true (Graph API v27.0, 4-nov-2026: el parámetro existe solo al
EDITAR un post de Página, no al crearlo; no está probado en vivo todavía).

Por qué imagen y carrusel: la investigación de Opus 9 (empresa/evolucion/2026-11-09-limite/opus/9/paginas/INVESTIGACION.md, Socialinsider 2025)
midió que en Páginas de 1 a 5 K seguidores un álbum o una imagen rinden mucho más por post que un Reel (85 y 60 vistas contra 10).

Reels: publicar_reel(slug, marca, url_video, descripcion) (dd | naos | sara; Página por marca; tope 30 por API cada 24 h). Lo llama
publicar.py (paso facebook, `fb_pagina.py reel`). sara: slug sara-*, pieza.json "sintetico": true, primero Instagram (url_reel), y la
etiqueta de IA va en FINISH (is_ai_generated=true, guía de Reels de Meta); el mp4 va por su URL de Pages o, si Pages ya lo archivó,
como archivo local (--archivo). Escrito según la documentación; la primera corrida real de un Reel de Sara es la prueba en vivo.

Lo que se NIEGA (y no sale nada):
  - la pieza no tiene fila en publicados.csv con aprobado_por (el 👍 de N, no la del VP ni la del agente) y la huella vigente
    (registro.hash_imagen / hash_carrusel de los archivos y el caption de hoy; cruce con estado.json y aprobador.txt),
  - la pieza no es de la marca (dd: pieza.json canal = difficult-decision, o slug dd-*, y nunca una pieza "marca": "sara";
    sara: pieza.json "marca": "sara", slug que no empieza con dd- y nada que delate a Mercury),
  - sara: pieza.json no dice "sintetico": true; falta el id de su Página (SARA_FB_PAGE_ID o canales.json) o es el de otra Página;
    SARA_PAGES_BASE falta o apunta al sitio de NAOS o al de otro canal,
  - no es una imagen ni un carrusel (canales = ["imagen"] o ["carrusel"]),
  - ese slug ya está en fb-publicados.csv (nunca dos veces),
  - (solo de verdad) la pieza todavía no salió en Instagram (la fila no trae url_reel) o una imagen no responde por su URL pública.

Endpoints (Graph API; fuentes en el informe y en los comentarios de cada función):
  imagen    POST /{page}/photos   url, caption, alt_text_custom   -> {id, post_id}
  carrusel  POST /{page}/photos   url, published=false (una por lámina) -> {id}; después POST /{page}/feed message, attached_media[i] -> {id}
  permalink GET  /{post_id}?fields=permalink_url
  leer      GET  /{post_id}/insights?metric=<una>&period=lifetime  (post_media_view, post_total_media_view_unique, post_reactions_by_type_total, post_clicks)
            GET  /{post_id}?fields=reactions.summary(true).limit(0),comments.summary(true).limit(0),shares

  etiqueta  POST /{post_id}  is_ai_generated=true  (v27.0; solo sara)

Las imágenes van por URL pública: las mismas que Instagram ya usó, <raíz de DD_PAGES_BASE>/assets/imagenes|carruseles/<slug>/<archivo>
(sara: <raíz de SARA_PAGES_BASE>/assets/..., su repo de Pages aparte).
Credenciales (solo del entorno; nunca se imprimen): DD_INSTAGRAM_TOKEN (o MERCURY_INSTAGRAM_TOKEN; el token de Meta del usuario del
sistema, del que sale el token de la Página, como en dd_perfil.py), DD_PAGES_BASE. Opcional: DD_FB_PAGE_ID (por defecto 1460531677137999).
Sara: SARA_INSTAGRAM_TOKEN, SARA_PAGES_BASE. Opcional: SARA_FB_PAGE_ID (por defecto el pagina_id de canales.json, 1566111673246442).
"""
import argparse, csv, datetime as dt, json, os, re, subprocess, sys, tempfile, urllib.parse, uuid

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
sys.path.insert(0, os.path.join(AQUI, "aprobar"))
sys.path.insert(0, os.path.join(AQUI, "investigacion"))
import dd_perfil as dp  # noqa: E402  (Meta, http_real, ErrorPerfil, limpiar, env, PAGINA_FB)
import registro  # noqa: E402

ErrorFb = dp.ErrorPerfil
GRAPH = "https://graph.facebook.com/" + (os.environ.get("DD_FB_GRAPH_VERSION") or "v25.0")
FB_PUBLICADOS = os.environ.get("DD_FB_PUBLICADOS") or os.path.join(AQUI, "instagram", "fb-publicados.csv")  # DD_FB_PUBLICADOS: solo pruebas
RUPLOAD = "https://rupload.facebook.com/video-upload/" + (os.environ.get("DD_FB_GRAPH_VERSION") or "v25.0")
TOPE_API_24H = 30  # Meta: 30 posts por API cada 24 h por Página (guía de Reels)
MARCAS = ("dd", "naos", "sara")  # las de los Reels (publicar_reel); imagen y carrusel: MARCAS_POST
MARCAS_POST = ("dd", "sara")
VERSION_IA = "v27.0"  # la etiqueta de IA de un post de Página (is_ai_generated) existe desde v27.0, solo al editar
SIN_PERMISO_EDITAR = "does not have the required permission"  # Meta (#100) on the confirm edit, POST /<post_id>
CANALES = os.path.join(AQUI, "canales.json")
SITIO_NAOS = "https://hardlypythonnmr.github.io/naos-site"  # si canales.json no se lee: el sitio de NAOS nunca aloja otra marca
# Una fila por marca: su canal en canales.json, sus tokens (el primero que esté), su variable de Página y su id por defecto
# (None: el pagina_id de canales.json), los ids que se le conocen (para que ninguna otra marca publique ahí), sus variables de base
# de Pages y si exige la etiqueta de IA.
PAGINAS = {
    "dd": {"nombre": "Done Damages (Hallucinated Alpha)", "canal": "deedee", "tokens": ("DD_INSTAGRAM_TOKEN", "MERCURY_INSTAGRAM_TOKEN"),
           "variable": "DD_FB_PAGE_ID", "defecto": dp.PAGINA_FB, "conocidas": (dp.PAGINA_FB,),
           "bases": ("DD_PAGES_BASE", "MERCURY_PAGES_BASE"), "ia": False},
    "naos": {"nombre": "NAOS", "canal": "naos", "tokens": ("DD_INSTAGRAM_TOKEN", "MERCURY_INSTAGRAM_TOKEN"),
             "variable": "NAOS_FB_PAGE_ID", "defecto": "", "conocidas": ("1475549812298550",),  # la Página "Naos" (fb_ronda.PAGINA_NAOS)
             "bases": ("NAOS_PAGES_BASE",), "ia": False},
    "sara": {"nombre": "Sara Salazar", "canal": "sara", "tokens": ("SARA_INSTAGRAM_TOKEN",),
             "variable": "SARA_FB_PAGE_ID", "defecto": None, "conocidas": (), "bases": ("SARA_PAGES_BASE",), "ia": True},
}
COLUMNAS = ["slug", "post_id", "permalink", "publicado_utc"]
SLUG = re.compile(r"^[a-z0-9][a-z0-9-]{0,80}$")
CARPETA = {"imagen": "imagenes", "carrusel": "carruseles"}  # assets/<carpeta>/<slug>/ del sitio de DD (lo mismo que sube accion_reel.py)
# Métricas de un post de Página que la referencia de Page Insights lista como vigentes (consultada 2026-11-13):
# https://developers.facebook.com/docs/graph-api/reference/page/insights/  "Page Post Media View", "Page Post Reactions", "Page Post Engagement".
# post_impressions* y post_impressions_unique* figuran "Deprecated above Graph API v25" (y Opus 9 midió que murieron el 15-nov-2025): no se piden.
METRICAS = ("post_media_view", "post_total_media_view_unique", "post_reactions_by_type_total", "post_clicks")


def ahora():
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# ---------------- el libro de la Página ----------------
def leer_fb(ruta=None):
    ruta = ruta or FB_PUBLICADOS
    if not os.path.exists(ruta):
        return []
    with open(ruta, newline="", encoding="utf-8") as f:
        return [{c: (r.get(c) or "") for c in COLUMNAS} for r in csv.DictReader(f)]


def anotar_fb(fila, ruta=None):
    """Suma el post al libro. Idempotente: un slug ya anotado no se duplica. True si lo sumó."""
    ruta = ruta or FB_PUBLICADOS
    filas = leer_fb(ruta)
    if any(r["slug"] == fila["slug"] for r in filas):
        return False
    filas.append({c: str(fila.get(c, "")) for c in COLUMNAS})
    os.makedirs(os.path.dirname(os.path.abspath(ruta)), exist_ok=True)
    tmp = ruta + ".tmp"
    with open(tmp, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNAS)
        w.writeheader()
        w.writerows(filas)
    os.replace(tmp, ruta)
    return True


# ---------------- la compuerta ----------------
def es_de_dd(slug, pieza):
    if registro.marca_de(pieza) in PAGINAS and registro.marca_de(pieza) not in ("dd", "naos"):
        return False  # una pieza de Sara (pieza.json "marca": "sara") nunca va a la Página de DD, diga lo que diga su canal
    return (pieza or {}).get("canal") == "difficult-decision" or slug.startswith("dd-")


def es_de_sara(slug, pieza):
    """pieza.json "marca": "sara", slug que no es de DD y nada que delate a Mercury (registro.marca_delatada)."""
    return (registro.marca_de(pieza) == "sara" and not slug.startswith("dd-")
            and not registro.marca_delatada(pieza, slug, registro.reglas_agente()))


def es_de_ha(slug, cola=None):
    """An HA piece by its own pieza.json: "marca": "mercury" (never a NAOS or Sara piece under an ha- name)."""
    try:
        with open(os.path.join(cola or registro.COLA_APROBAR, slug, "pieza.json"), encoding="utf-8") as f:
            return json.load(f).get("marca") == "mercury"
    except (OSError, ValueError):
        return False


def es_de_marca(marca, slug, pieza):
    return es_de_dd(slug, pieza) if marca == "dd" else es_de_sara(slug, pieza) if marca == "sara" else False


def registro_canales(ruta=None):
    """Los canales de canales.json, o {} si no se lee (entonces la Página de Sara solo sale de SARA_FB_PAGE_ID)."""
    try:
        with open(ruta or CANALES, encoding="utf-8") as f:
            c = json.load(f)["canales"]
        return c if isinstance(c, dict) else {}
    except (OSError, ValueError, KeyError, TypeError):
        return {}


def _fb_del_registro(marca, canales):
    return (((canales.get(PAGINAS[marca]["canal"]) or {}).get("plataformas") or {}).get("facebook") or {})


def paginas_ajenas(marca, entorno=None, canales=None):
    """Los ids de las Páginas de las OTRAS marcas: su variable en el entorno, los ids que se les conocen y su pagina_id de canales.json."""
    e = os.environ if entorno is None else entorno
    canales = registro_canales() if canales is None else canales
    ids = set()
    for otra, cfg in PAGINAS.items():
        if otra == marca:
            continue
        for v in ((e.get(cfg["variable"]) or "").strip(), *cfg["conocidas"], str(_fb_del_registro(otra, canales).get("pagina_id") or "").strip()):
            if v:
                ids.add(v)
    return ids


def tipo_de(pieza):
    canales = (pieza or {}).get("canales") or []
    return canales[0] if canales in (["imagen"], ["carrusel"]) else ""


def texto_facebook(caption):
    """El caption aprobado, sin la línea "Link in bio" (es de Instagram: en Facebook no hay bio con enlace). Lo demás no se toca."""
    lineas = [l for l in (caption or "").strip().splitlines() if not re.fullmatch(r"\s*(link in bio|more [a-z ]*on youtube: link in bio)\.?\s*", l, re.I)]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lineas)).strip()


def preparar(slug, de_verdad=False, cola=None, publicados=None, fb=None, base=None, marca="dd"):
    """Valida todo sin red. Devuelve un dict con tipo, archivos, urls, caption, alt y avisos; lanza ErrorFb con la razón si se niega."""
    if not SLUG.match(slug or ""):
        raise ErrorFb(f"slug raro: {slug!r}")
    if marca not in MARCAS_POST:
        raise ErrorFb(f"NO SE PUBLICA: la Página de {marca!r} no toma imágenes ni carruseles por aquí ({', '.join(MARCAS_POST)})")
    cola = cola or registro.COLA_APROBAR
    carpeta = os.path.join(cola, slug)
    ruta_pieza = os.path.join(carpeta, "pieza.json")
    if not os.path.isfile(ruta_pieza):
        raise ErrorFb(f"NO SE PUBLICA: no existe {ruta_pieza}")
    with open(ruta_pieza, encoding="utf-8") as f:
        pieza = json.load(f)
    if marca == "dd" and not es_de_dd(slug, pieza):
        raise ErrorFb(f"NO SE PUBLICA: {slug} no es de Done Damages (canal {pieza.get('canal')!r}); esta Página es solo de DD")
    if marca != "dd" and not es_de_marca(marca, slug, pieza):
        raise ErrorFb(f"NO SE PUBLICA: {slug} no es de {PAGINAS[marca]['nombre']} (pieza.json marca {pieza.get('marca')!r}); "
                      f"esta Página es solo de {PAGINAS[marca]['nombre']}")
    if PAGINAS[marca]["ia"] and pieza.get("sintetico") is not True:
        raise ErrorFb(f'NO SE PUBLICA: {PAGINAS[marca]["nombre"]} es una persona de IA y pieza.json de {slug} no dice "sintetico": true '
                      f'(dice {json.dumps(pieza.get("sintetico"))}): sin la etiqueta de IA no sale')
    tipo = tipo_de(pieza)
    if not tipo:
        raise ErrorFb(f"NO SE PUBLICA: {slug} es {pieza.get('canales')!r}; solo van a la Página las imágenes y los carruseles")
    if any(r["slug"] == slug for r in leer_fb(fb)):
        raise ErrorFb(f"NO SE PUBLICA: {slug} ya está en fb-publicados.csv; no se publica dos veces")
    nombres = list(pieza.get("laminas") or []) if tipo == "carrusel" else [pieza.get("archivo") or "imagen.jpg"]
    if not nombres:
        raise ErrorFb(f'NO SE PUBLICA: pieza.json del carrusel no trae "laminas"')
    archivos = [os.path.join(carpeta, n) for n in nombres]
    for a in archivos:
        if not os.path.isfile(a):
            raise ErrorFb(f"NO SE PUBLICA: no está {a}")
    caption = (pieza.get("caption") or "").strip()
    try:
        huella = registro.hash_imagen(archivos[0], caption) if tipo == "imagen" else registro.hash_carrusel(archivos, caption)
    except registro.PunteroLFS as e:
        raise ErrorFb(f"NO SE PUBLICA: {e}") from None
    filas = registro.leer(publicados)
    fila = registro.vigente(slug, tipo, filas)
    if not fila:
        raise ErrorFb(f"NO SE PUBLICA: no hay 👍 de N para {slug} ({tipo}) en publicados.csv")
    if registro.es_auto(fila):
        raise ErrorFb(f"NO SE PUBLICA: la fila vigente de {slug} es del {registro.NOMBRE_AUTO[registro.quien_auto(fila)]}, no el 👍 de N")
    if fila["hash"] != huella:
        raise ErrorFb(f"NO SE PUBLICA: lo que hay hoy en la carpeta no es lo que N aprobó (versión {fila['version']}): cambió una imagen o el caption")
    # La Página va DESPUÉS de Instagram: ahí estado.json ya dice 'publicado' (13-nov, run 43513257992 se negó por eso).
    cruce = registro.cruce_con_estado(fila, filas, cola, estados=("aprobado", "subiendo", "publicado"))
    if cruce:
        raise ErrorFb(f"NO SE PUBLICA: {cruce}")
    avisos = []
    if not fila["url_reel"]:
        if de_verdad:
            raise ErrorFb(f"NO SE PUBLICA: {slug} todavía no salió en Instagram (la fila no trae url_reel); primero Instagram, después la Página")
        avisos.append("aún no salió en Instagram (sin url_reel): de verdad se negaría hasta que salga")
    if marca == "dd":
        raiz = (base if base is not None else dp.env("DD_PAGES_BASE", "MERCURY_PAGES_BASE")).rstrip("/")
        if raiz:
            if not raiz.startswith("https://") or "/assets/" not in raiz:
                raise ErrorFb("NO SE PUBLICA: DD_PAGES_BASE no es una URL https con /assets/")
            raiz = raiz.split("/assets/")[0]
        elif de_verdad:
            raise ErrorFb("NO SE PUBLICA: falta DD_PAGES_BASE (de ahí salen las URL públicas de las imágenes)")
        else:
            raiz = "<raíz de DD_PAGES_BASE>"
            avisos.append("DD_PAGES_BASE sin definir: la URL de las imágenes va con marcador")
    else:
        raiz = raiz_propia(marca, base, de_verdad, avisos)
    urls = [f"{raiz}/assets/{CARPETA[tipo]}/{slug}/{n}" for n in nombres]
    alt = pieza.get("alt") if isinstance(pieza.get("alt"), str) else ""
    texto = texto_facebook(caption)
    if not texto:
        raise ErrorFb("NO SE PUBLICA: el caption queda vacío")
    return {"slug": slug, "tipo": tipo, "archivos": archivos, "urls": urls, "caption": texto, "alt": alt,
            "version": fila["version"], "cita": fila["cita"], "ig": fila["url_reel"], "avisos": avisos}


def raiz_propia(marca, base=None, de_verdad=False, avisos=None, entorno=None, canales=None):
    """La raíz https del sitio de Pages de una marca con sitio aparte (sara: SARA_PAGES_BASE, con o sin /assets/...). Se niega si no es
    https, si es el sitio de NAOS o si coincide con la base de otro canal (la misma regla que accion_reel.paginas_de en Instagram)."""
    e = os.environ if entorno is None else entorno
    var = PAGINAS[marca]["bases"][0]
    raiz = (base if base is not None else (e.get(var) or "").strip()).rstrip("/")
    if not raiz:
        if de_verdad:
            raise ErrorFb(f"NO SE PUBLICA: falta {var} (de ahí salen las URL públicas de las imágenes)")
        if avisos is not None:
            avisos.append(f"{var} sin definir: la URL de las imágenes va con marcador")
        return f"<raíz de {var}>"
    raiz = re.sub(r"/assets(/.*)?$", "", raiz).rstrip("/")
    if not raiz.startswith("https://"):
        raise ErrorFb(f"NO SE PUBLICA: {var} no es una URL https")
    canales = registro_canales() if canales is None else canales
    ajenas = {((canales.get("naos") or {}).get("pages") or {}).get("base") or "", SITIO_NAOS}
    for otra, cfg in PAGINAS.items():
        if otra != marca:
            ajenas |= {(e.get(v) or "").strip() for v in cfg["bases"]}
    for c in canales.values():
        if isinstance(c, dict) and c.get("marca_motor") != marca:
            ajenas.add((e.get((c.get("pages") or {}).get("base_variable") or "") or "").strip())
    r = raiz.lower()
    for otra in ajenas - {""}:
        o = re.sub(r"/assets(/.*)?$", "", otra.rstrip("/")).lower()
        if o and (r == o or r.startswith(o + "/") or o.startswith(r + "/")):
            raise ErrorFb(f"NO SE PUBLICA: {var} apunta al sitio de otro canal ({otra}); las imágenes de {PAGINAS[marca]['nombre']} "
                          "salen solo de su sitio")
    return raiz


# ---------------- transporte ----------------
class Pagina(dp.Meta):
    """Graph API de la Página de DD. `http` se reemplaza en las pruebas. Hereda de dd_perfil.Meta el token de la Página y la limpieza del token."""

    def _llamar(self, metodo, ruta, params=None, token=None, graph=None):
        params = dict(params or {})
        params["access_token"] = token or self.token
        url = f"{graph or GRAPH}/{ruta}"
        try:
            if metodo == "GET":
                return self.http("GET", url + "?" + urllib.parse.urlencode(params), None, {})[1]
            return self.http("POST", url, params, {})[1]
        except ErrorFb as e:
            raise ErrorFb(dp.limpiar(str(e), self.token, self._pt)) from None

    def foto(self, url, caption=None, alt="", publicada=True):
        """POST /{page}/photos (https://developers.facebook.com/docs/pages-api/posts#publish-a-photo: "send a POST request to the /page_id/photos
        endpoint ... with the url parameter set to the photo"; responde "the ID for the photo and the ID for the post"). Con published=false la
        foto queda sin publicar (referencia Page Photos: "Set to false if you don't want the photo to be published immediately"); caption y
        alt_text_custom son parámetros de esa misma referencia: https://developers.facebook.com/docs/graph-api/reference/page/photos/"""
        p = {"url": url}
        if publicada:
            p["caption"] = caption or ""
            if alt:
                p["alt_text_custom"] = alt
        else:
            p.update({"published": "false", "no_story": "true"})
        r = self._llamar("POST", f"{self.pagina}/photos", p, token=self.token_pagina())
        if not r.get("id"):
            raise ErrorFb("Facebook no devolvió el id de la foto: " + json.dumps(r)[:200])
        return r

    def foto_archivo(self, ruta):
        """POST /{page}/photos con el jpg como archivo (multipart, campo "source"), sin publicar: para un cuadro que no está servido en ninguna URL."""
        tp = self.token_pagina()
        borde = "----fb" + uuid.uuid4().hex
        campos = {"published": "false", "no_story": "true", "access_token": tp}
        cuerpo = "".join(f'--{borde}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n' for k, v in campos.items()).encode()
        with open(ruta, "rb") as f:
            cuerpo += (f'--{borde}\r\nContent-Disposition: form-data; name="source"; filename="{os.path.basename(ruta)}"\r\n'
                       "Content-Type: image/jpeg\r\n\r\n").encode() + f.read() + f"\r\n--{borde}--\r\n".encode()
        try:
            r = self.http("POST", f"{GRAPH}/{self.pagina}/photos", cuerpo, {"Content-Type": f"multipart/form-data; boundary={borde}"})[1]
        except ErrorFb as e:
            raise ErrorFb(dp.limpiar(str(e), self.token, self._pt)) from None
        if not r.get("id"):
            raise ErrorFb("Facebook no devolvió el id de la foto: " + json.dumps(r)[:200])
        return r

    def post_con_fotos(self, ids, mensaje):
        """POST /{page}/feed con attached_media[i]={"media_fbid": <id>} (las fotos subidas con published=false). AVISO: la referencia vigente de
        /feed (https://developers.facebook.com/docs/graph-api/reference/page/feed/, consultada 2026-11-13) NO documenta attached_media; es la forma
        conocida de publicar varias fotos en un solo post (tutoriales y SDK) y la usa esta herramienta, pero no tiene respaldo en la doc oficial de hoy.
        Hay que mirarla en la primera corrida real."""
        p = {"message": mensaje}
        for i, fid in enumerate(ids):
            p[f"attached_media[{i}]"] = json.dumps({"media_fbid": str(fid)})
        r = self._llamar("POST", f"{self.pagina}/feed", p, token=self.token_pagina())
        if not r.get("id"):
            raise ErrorFb("Facebook no devolvió el id del post: " + json.dumps(r)[:200])
        return r["id"]

    def etiqueta_ia(self, post_id):
        """POST /{post_id} is_ai_generated=true en Graph API v27.0. Blog de Meta del 4-nov-2026 ("Introducing Graph API v27 and Marketing
        API v27", https://developers.facebook.com/blog/post/2026/11/04/introducing-graph-api-v27-and-marketing-api-v27/): "developers can
        add or remove a post's AI-generated self-disclosure ... while editing an existing Page post"; POST /{post-id} y POST
        /{page-post-id} "now accept the optional Boolean is_ai_generated parameter". Solo al editar: por eso va después de crear el post.
        Sin verificar en vivo: la primera corrida real de Sara debe mirar la etiqueta en el post."""
        # Un Reel devuelve el id suelto y Meta lo rechaza ("singular statuses API is deprecated"): va como {page}_{post}.
        ruta = self.ruta_post(post_id)
        r = self._llamar("POST", ruta, {"is_ai_generated": "true"}, token=self.token_pagina(),
                         graph="https://graph.facebook.com/" + VERSION_IA)
        if r.get("success") is not True and not r.get("id"):
            raise ErrorFb("Facebook no confirmó la etiqueta de IA: " + json.dumps(r)[:200])

    def ruta_post(self, post_id):
        """Meta reads a post as {page}_{post}; a bare number (how Reels and some photos are noted) answers "(#12) singular statuses API is deprecated"."""
        return post_id if "_" in str(post_id) else f"{self.pagina}_{post_id}"

    def permalink(self, post_id):
        """GET /{post_id}?fields=permalink_url (campo documentado en Page Feed: "permalink_url ... The permanent static URL to the post")."""
        try:
            u = self._llamar("GET", post_id, {"fields": "permalink_url"}, token=self.token_pagina()).get("permalink_url")
        except ErrorFb:
            u = None
        if u and u.startswith("/"):
            u = "https://www.facebook.com" + u
        return u or f"https://www.facebook.com/{post_id}"

    def metrica(self, post_id, nombre):
        """GET /{post_id}/insights?metric=<una>&period=lifetime (permisos read_insights y pages_read_engagement, token de Página con la tarea ANALYZE:
        https://developers.facebook.com/docs/graph-api/reference/page/insights/). Una por llamada: si una métrica no existe, la API rechaza la
        petición entera. Devuelve ("ok", valor) o ("error", mensaje)."""
        try:
            d = self._llamar("GET", f"{self.ruta_post(post_id)}/insights", {"metric": nombre, "period": "lifetime"}, token=self.token_pagina())
        except ErrorFb as e:
            return "error", str(e)
        datos = d.get("data") or []
        if not datos or not datos[0].get("values"):
            return "error", "la API respondió sin valores (¿post muy nuevo o Página con menos de 100 Me gusta?)"
        return "ok", datos[0]["values"][0].get("value")

    def conteos(self, post_id):
        """GET /{post_id}?fields=reactions.summary(true).limit(0),comments.summary(true).limit(0),shares (campos del nodo Post;
        `shares` figura en Page Feed: "The share count of this post"). Devuelve {nombre: ("ok", n) | ("error", mensaje)}."""
        try:
            d = self._llamar("GET", self.ruta_post(post_id), {"fields": "reactions.summary(true).limit(0),comments.summary(true).limit(0),shares"},
                             token=self.token_pagina())
        except ErrorFb as e:
            return {k: ("error", str(e)) for k in ("reacciones", "comentarios", "compartidos")}
        # `shares` no aparece si nadie compartió: eso es 0, no "no existe".
        return {"reacciones": ("ok", (d.get("reactions") or {}).get("summary", {}).get("total_count", 0)),
                "comentarios": ("ok", (d.get("comments") or {}).get("summary", {}).get("total_count", 0)),
                "compartidos": ("ok", (d.get("shares") or {}).get("count", 0))}

    # ---- Reels (POST /{page}/video_reels, tres fases). Guía: https://developers.facebook.com/docs/video-api/guides/reels-publishing/
    # Referencia: https://developers.facebook.com/docs/graph-api/reference/page/video_reels/ (upload_phase lista START y FINISH; la guía escribe
    # "finish" en la tabla y "complete" en el texto: se usa FINISH, como la referencia. No verificado con la API real: la primera corrida debe ser DRAFT).
    def reel_iniciar(self):
        """Fase 1: POST /{page}/video_reels upload_phase=START -> {video_id, upload_url}."""
        r = self._llamar("POST", f"{self.pagina}/video_reels", {"upload_phase": "START"}, token=self.token_pagina())
        if not r.get("video_id"):
            raise ErrorFb("Facebook no devolvió video_id al iniciar el Reel: " + json.dumps(r)[:200])
        return r["video_id"], r.get("upload_url") or f"{RUPLOAD}/{r['video_id']}"

    def reel_subir(self, upload_url, file_url):
        """Fase 2: POST al upload_url (rupload.facebook.com) con Authorization: OAuth <token de Página> y la cabecera file_url (el host del
        archivo debe dejar entrar a "facebook external hit"; los enlaces de fbcdn se rechazan). Responde {success: true}."""
        tp = self.token_pagina()
        try:
            r = self.http("POST", upload_url, None, {"Authorization": "OAuth " + tp, "file_url": file_url})[1]
        except ErrorFb as e:
            raise ErrorFb(dp.limpiar(str(e), self.token, self._pt)) from None
        if r.get("success") is not True:
            raise ErrorFb("Facebook no confirmó la subida del Reel: " + json.dumps(r)[:200])

    def reel_subir_archivo(self, upload_url, ruta):
        """Fase 2 con un archivo local (la guía, "Upload a local file"): POST al upload_url con Authorization: OAuth <token de Página>,
        offset: 0, file_size: <bytes> y el mp4 como cuerpo binario. Para cuando el mp4 ya no está servido en Pages (accion_reel.py
        archivar lo saca del sitio después de Instagram). Responde {success: true}."""
        with open(ruta, "rb") as f:
            datos = f.read()
        tp = self.token_pagina()
        try:
            r = self.http("POST", upload_url, datos, {"Authorization": "OAuth " + tp, "offset": "0", "file_size": str(len(datos)),
                                                      "Content-Type": "application/octet-stream"})[1]
        except ErrorFb as e:
            raise ErrorFb(dp.limpiar(str(e), self.token, self._pt)) from None
        if r.get("success") is not True:
            raise ErrorFb("Facebook no confirmó la subida del Reel: " + json.dumps(r)[:200])

    def reel_terminar(self, video_id, descripcion, estado="PUBLISHED", ia=False):
        """Fase 3: POST /{page}/video_reels upload_phase=FINISH, video_id, video_state (DRAFT|SCHEDULED|PUBLISHED), description.
        ia: is_ai_generated=true en esta misma llamada (la guía de Reels, tabla de publicación: "is_ai_generated ... Set to true to
        disclose that the reel was created or edited using AI. Defaults to false."), en VERSION_IA. Si Meta rechaza el parámetro,
        el Reel no se publica (no sale nunca sin la etiqueta)."""
        p = {"upload_phase": "FINISH", "video_id": video_id, "video_state": estado, "description": descripcion}
        if ia:
            p["is_ai_generated"] = "true"
        r = self._llamar("POST", f"{self.pagina}/video_reels", p, token=self.token_pagina(),
                         graph=("https://graph.facebook.com/" + VERSION_IA) if ia else None)
        if r.get("success") is not True:
            raise ErrorFb("Facebook no confirmó el final del Reel: " + json.dumps(r)[:200])
        return r.get("post_id") or video_id


def responde(url, http=dp.http_real):
    try:
        http("GET", url, None, {"User-Agent": "dd-fb-pagina"})
        return True
    except ErrorFb:
        return False


# ---------------- acciones ----------------
def token_de(marca, entorno=None):
    e = os.environ if entorno is None else entorno
    return next((e.get(n, "").strip() for n in PAGINAS[marca]["tokens"] if e.get(n, "").strip()), "")


def falta_token(marca):
    t = PAGINAS[marca]["tokens"]
    return f"falta {t[0]}" + (f" (o {' o '.join(t[1:])})" if t[1:] else "")


def es_carrusel_de_video(d):
    return d["tipo"] == "carrusel" and all(a.lower().endswith(".mp4") for a in d["archivos"])


def cuadros(archivos, carpeta):
    """One full-size jpg from the middle of each video slide, in order. Her sound slides are still pictures with music (N, 29-dic-2026: her
    carousels do not become Reels), so the Page gets the pictures as a photo carousel."""
    out = []
    try:
        for i, a in enumerate(archivos, 1):
            largo = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", a],
                                         check=True, capture_output=True, text=True, timeout=120).stdout.strip())
            out.append(os.path.join(carpeta, f"{i}.jpg"))
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{largo / 2:.3f}", "-i", a, "-frames:v", "1", "-q:v", "2", "-update", "1", out[-1]],
                           check=True, capture_output=True, timeout=300)
            if not os.path.getsize(out[-1]):
                raise OSError("cuadro vacío")
    except (OSError, ValueError, subprocess.SubprocessError) as e:
        raise ErrorFb(f"NO SE PUBLICA: no salió la foto de una lámina de video: {e}") from None
    return out


def publicar(slug, de_verdad=False, pagina=None, http=dp.http_real, cola=None, publicados=None, fb=None, base=None, salida=print, marca="dd"):
    """Devuelve 0 si salió bien (o si el seco es válido). Lanza ErrorFb si se niega. marca: dd (por defecto) o sara."""
    if marca not in MARCAS_POST:
        raise ErrorFb(f"NO SE PUBLICA: la Página de {marca!r} no toma imágenes ni carruseles por aquí ({', '.join(MARCAS_POST)})")
    if marca == "dd":
        pagina = pagina or dp.env("DD_FB_PAGE_ID") or dp.PAGINA_FB  # lo de siempre
    else:
        pagina = vigilar_pagina(marca, pagina) if pagina else pagina_de(marca)
    d = preparar(slug, de_verdad, cola, publicados, fb, base, marca)
    ia = PAGINAS[marca]["ia"]
    salida(("DE VERDAD: " if de_verdad else "EN SECO: ") + f"{slug} ({d['tipo']}, aprobación v{d['version']}) a la Página {pagina}"
           + (f" ({PAGINAS[marca]['nombre']})" if marca != "dd" else ""))
    salida(f"  👍: {d['cita']}")
    salida(f"  Instagram: {d['ig'] or '(todavía no salió)'}")
    if d["tipo"] == "imagen":
        salida(f"  1. POST /{pagina}/photos  url={d['urls'][0]}  alt_text_custom={'sí' if d['alt'] else 'no'}")
        salida(f"     caption ({len(d['caption'])} caracteres):")
    elif es_carrusel_de_video(d):
        for i, a in enumerate(d["archivos"], 1):
            salida(f"  {i}. un cuadro del medio de {os.path.basename(a)} -> POST /{pagina}/photos  source=<jpg> published=false")
        salida(f"  {len(d['archivos']) + 1}. POST /{pagina}/feed  attached_media[0..{len(d['archivos']) - 1}]  message ({len(d['caption'])} caracteres), sin música")
    else:
        for i, u in enumerate(d["urls"], 1):
            salida(f"  {i}. POST /{pagina}/photos  url={u}  published=false  no_story=true")
        salida(f"  {len(d['urls']) + 1}. POST /{pagina}/feed  attached_media[0..{len(d['urls']) - 1}]={{media_fbid}}  message ({len(d['caption'])} caracteres):")
        salida("     (aviso) attached_media no está en la referencia vigente de /feed; es la forma conocida, sin respaldo oficial hoy")
    for l in d["caption"].splitlines():
        salida("       | " + l)
    salida(f"  Después: GET /<post_id>?fields=permalink_url y una fila en {os.path.basename(fb or FB_PUBLICADOS)} (slug, post_id, permalink, publicado_utc)")
    if ia:
        salida(f"  Etiqueta de IA: POST /<post_id>  is_ai_generated=true  ({VERSION_IA}; Meta solo la deja poner al editar el post)")
    for a in d["avisos"]:
        salida("  aviso: " + a)
    if not de_verdad:
        return 0
    token = token_de(marca)
    if not token:
        raise ErrorFb(falta_token(marca))
    video = es_carrusel_de_video(d)
    for u in [] if video else d["urls"]:  # a video carousel goes up as frames taken from the approved files
        if not responde(u, http):
            raise ErrorFb(f"NO SE PUBLICA: la imagen no responde por su URL pública: {u}")
    meta = Pagina(token, pagina, http)
    if video:
        with tempfile.TemporaryDirectory() as tmp:
            ids = [meta.foto_archivo(j)["id"] for j in cuadros(d["archivos"], tmp)]  # every frame is taken before the first upload
        post_id = meta.post_con_fotos(ids, d["caption"])
    elif d["tipo"] == "imagen":
        r = meta.foto(d["urls"][0], d["caption"], d["alt"])
        post_id = r.get("post_id") or r["id"]
    else:
        ids = [meta.foto(u, publicada=False)["id"] for u in d["urls"]]
        post_id = meta.post_con_fotos(ids, d["caption"])
    enlace = meta.permalink(post_id)
    fila = {"slug": slug, "post_id": post_id, "permalink": enlace, "publicado_utc": ahora()}
    try:
        anotar_fb(fila, fb)
    except OSError as e:
        salida(f"  ERROR salió el post {post_id} ({enlace}) pero no pude anotarlo: {e}. Anotarlo a mano en fb-publicados.csv antes de repetir.")
        return 1
    salida(f"  Publicado: {enlace} (post_id {post_id})")
    if ia:
        try:
            meta.etiqueta_ia(post_id)
        except ErrorFb as e:
            salida(f"  ERROR el post {post_id} ({enlace}) salió SIN la etiqueta de IA: {dp.limpiar(str(e), token, meta._pt)}. "
                   f"Repetir solo la etiqueta: fb_pagina.py etiquetar {slug} --marca {marca} --de-verdad, o ponerla a mano en Meta "
                   "Business Suite (el post > Editar > AI info).")
            return 1
        salida("  Etiqueta de IA: puesta (is_ai_generated=true)")
    return 0


def etiquetar(slug, marca, de_verdad=False, pagina=None, http=dp.http_real, fb=None, salida=print):
    """Pone la etiqueta de IA a un post ya anotado en el libro (cuando publicar no pudo ponerla). Solo marcas que la exigen."""
    if marca not in PAGINAS or not PAGINAS[marca]["ia"]:
        raise ErrorFb(f"la etiqueta de IA por aquí es solo para las marcas que la exigen ({', '.join(m for m in PAGINAS if PAGINAS[m]['ia'])})")
    if not SLUG.match(slug or ""):
        raise ErrorFb(f"slug raro: {slug!r}")
    pagina = vigilar_pagina(marca, pagina) if pagina else pagina_de(marca)
    fila = next((r for r in leer_fb(fb) if r["slug"] == slug), None)
    if not fila:
        raise ErrorFb(f"{slug} no está en fb-publicados.csv: no hay post que etiquetar")
    if not fila["post_id"].startswith(pagina + "_"):
        raise ErrorFb(f"el post {fila['post_id']} de {slug} no es de la Página {pagina} de {PAGINAS[marca]['nombre']}")
    salida(("DE VERDAD: " if de_verdad else "EN SECO: ") + f"etiqueta de IA de {slug}: POST /{fila['post_id']}  is_ai_generated=true ({VERSION_IA})")
    if not de_verdad:
        return 0
    token = token_de(marca)
    if not token:
        raise ErrorFb(falta_token(marca))
    Pagina(token, pagina, http).etiqueta_ia(fila["post_id"])
    salida("  Etiqueta de IA: puesta (is_ai_generated=true)")
    return 0


# ---------------- Reel en una Página (NO enchufado a ningún workflow todavía) ----------------
def pagina_de(marca, entorno=None, canales=None):
    """dd: DD_FB_PAGE_ID o la Página actual de DD. naos: NAOS_FB_PAGE_ID; si falta, se niega (la Página de NAOS la crea N).
    sara: SARA_FB_PAGE_ID o el pagina_id de canales.json; si no hay ninguno, o es el de otra marca, se niega."""
    e = os.environ if entorno is None else entorno
    if marca == "dd":
        return (e.get("DD_FB_PAGE_ID") or "").strip() or dp.PAGINA_FB
    if marca == "naos":
        v = (e.get("NAOS_FB_PAGE_ID") or "").strip()
        if not v:
            raise ErrorFb("NO SE PUBLICA: falta NAOS_FB_PAGE_ID (la Página de Facebook de NAOS todavía no existe o su id no está en las variables del repo)")
        return v
    if marca == "sara":
        canales = registro_canales() if canales is None else canales
        v = (e.get("SARA_FB_PAGE_ID") or "").strip() or str(_fb_del_registro("sara", canales).get("pagina_id") or "").strip()
        if not v:
            raise ErrorFb("NO SE PUBLICA: falta el id de la Página de Sara Salazar (SARA_FB_PAGE_ID o canales.json sara facebook pagina_id)")
        return vigilar_pagina(marca, v, e, canales)
    raise ErrorFb(f"marca desconocida: {marca!r} (dd, naos o sara)")


def vigilar_pagina(marca, pagina, entorno=None, canales=None):
    """La Página de esta marca, si no es la de otra marca: Sara nunca en la de NAOS ni en la de Hallucinated Alpha."""
    pagina = str(pagina or "").strip()
    if not re.fullmatch(r"\d{5,25}", pagina):
        raise ErrorFb(f"NO SE PUBLICA: {pagina!r} no es un id de Página de Facebook")
    if pagina in paginas_ajenas(marca, entorno, canales):
        raise ErrorFb(f"NO SE PUBLICA: la Página {pagina} es la de otra marca, no la de {PAGINAS[marca]['nombre']}; "
                      "una marca nunca publica en la Página de otra")
    return pagina


def posts_ultimas_24h(fb=None, ahora_utc=None):
    """Posts anotados en el libro en las últimas 24 h (cuenta conservadora: todos los del libro, sea cual sea la Página)."""
    ref = ahora_utc or dt.datetime.now(dt.timezone.utc)
    n = 0
    for r in leer_fb(fb):
        try:
            t = dt.datetime.strptime(r["publicado_utc"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=dt.timezone.utc)
        except ValueError:
            continue
        if ref - dt.timedelta(hours=24) < t <= ref:
            n += 1
    return n


def es_puntero(ruta):
    try:
        return registro.es_puntero_lfs(ruta)
    except OSError:
        return True


def compuerta_reel_ia(slug, marca, de_verdad, cola=None, publicados=None, avisos=None):
    """Una marca que exige la etiqueta de IA (sara): pieza.json de esa marca con "sintetico": true, y (de verdad) el Reel ya salió en
    Instagram (fila reel vigente con url_reel en publicados.csv): primero Instagram, después la Página, como las imágenes."""
    cola = cola or registro.COLA_APROBAR
    ruta = os.path.join(cola, slug, "pieza.json")
    try:
        with open(ruta, encoding="utf-8") as f:
            pieza = json.load(f)
    except (OSError, ValueError):
        raise ErrorFb(f"NO SE PUBLICA: no se lee {ruta}") from None
    if not es_de_marca(marca, slug, pieza):
        raise ErrorFb(f"NO SE PUBLICA: {slug} no es de {PAGINAS[marca]['nombre']} (pieza.json marca {pieza.get('marca')!r})")
    if pieza.get("sintetico") is not True:
        raise ErrorFb(f'NO SE PUBLICA: {PAGINAS[marca]["nombre"]} es una persona de IA y pieza.json de {slug} no dice "sintetico": true '
                      f'(dice {json.dumps(pieza.get("sintetico"))}): sin la etiqueta de IA no sale')
    fila = registro.vigente(slug, "reel", registro.leer(publicados))
    if not (fila and fila.get("url_reel")):
        if de_verdad:
            raise ErrorFb(f"NO SE PUBLICA: {slug} todavía no salió en Instagram (la fila reel no trae url_reel); primero Instagram, "
                          "después la Página")
        if avisos is not None:
            avisos.append("aún no salió en Instagram (sin url_reel): de verdad se negaría hasta que salga")
    return pieza


def publicar_reel(slug, marca, url_video, descripcion, de_verdad=False, entorno=None, http=dp.http_real, fb=None, estado="PUBLISHED",
                  ahora_utc=None, salida=print, archivo=None, cola=None, publicados=None):
    """Publica un Reel en la Página de la marca. SECO por defecto: no toca la red ni pide token.
    El mp4 va por su URL https pública (file_url); si esa URL ya no responde (Pages lo archivó después de Instagram) y hay
    `archivo` (el mp4 de la cola), se sube el archivo local (offset/file_size). sara: el Reel lleva is_ai_generated=true en FINISH.
    Se niega: marca desconocida; falta el id de la Página (naos); slug de DD en la de NAOS o en la de Sara; slug de Sara que no
    empieza con sara-; pieza de Sara sin "sintetico": true o (de verdad) sin Instagram todavía; url no https o en el sitio de otra
    marca; slug ya en el libro; descripción vacía; tope de 30 posts por API en 24 h; (de verdad) sin token o sin video que subir.
    Devuelve 0, o 1 si el Reel salió y se anotó pero la etiqueta de IA no se pudo confirmar (la corrida queda roja)."""
    if not SLUG.match(slug or ""):
        raise ErrorFb(f"slug raro: {slug!r}")
    if marca not in MARCAS:
        raise ErrorFb(f"NO SE PUBLICA: la Página de {marca!r} no toma Reels por aquí ({', '.join(MARCAS)})")
    pagina = pagina_de(marca, entorno)
    if marca in ("naos", "sara") and slug.startswith("dd-"):
        raise ErrorFb(f"NO SE PUBLICA: {slug} es de DD y no sale en la Página de {PAGINAS[marca]['nombre']}")
    ha = marca == "dd" and slug.startswith("ha-")  # HA's Reels go to this Page too (N, 24-dec-2026: "Yes, same Reels")
    if marca == "dd" and not slug.startswith("dd-") and not (ha and es_de_ha(slug, cola)):
        raise ErrorFb(f"NO SE PUBLICA: {slug} no es de DD y no sale en la Página de DD")
    if marca == "sara" and not slug.startswith("sara-"):
        raise ErrorFb(f"NO SE PUBLICA: {slug} no empieza con sara-; la Página de Sara Salazar toma solo sus Reels")
    if not (url_video or "").startswith("https://"):
        raise ErrorFb("NO SE PUBLICA: la URL del video no es https")
    ia = PAGINAS[marca]["ia"] or ha  # every HA Reel carries the AI label on Facebook (N: "Label on everything")
    avisos = []
    if PAGINAS[marca]["ia"]:
        compuerta_reel_ia(slug, marca, de_verdad, cola, publicados, avisos)
        raiz_propia(marca, base=url_video, de_verdad=de_verdad, entorno=entorno)  # el mp4 sale solo de su sitio
    if any(r["slug"] == slug for r in leer_fb(fb)):
        raise ErrorFb(f"NO SE PUBLICA: {slug} ya está en fb-publicados.csv; no se publica dos veces")
    texto = texto_facebook(descripcion)
    if not texto:
        raise ErrorFb("NO SE PUBLICA: la descripción queda vacía")
    n = posts_ultimas_24h(fb, ahora_utc)
    if n >= TOPE_API_24H:
        raise ErrorFb(f"NO SE PUBLICA: tope de {TOPE_API_24H} posts por API cada 24 h alcanzado ({n} en el libro)")
    salida(("DE VERDAD: " if de_verdad else "EN SECO: ") + f"Reel {slug} ({marca}) a la Página {pagina}; {n}/{TOPE_API_24H} posts en 24 h")
    salida(f"  1. POST /{pagina}/video_reels  upload_phase=START")
    salida(f"  2. POST <upload_url de rupload.facebook.com>  Authorization: OAuth <token de Página>  file_url={url_video}"
           + (f"  (si esa URL ya no responde: el archivo local {os.path.basename(archivo)} con offset=0 y file_size)" if archivo else ""))
    salida(f"  3. POST /{pagina}/video_reels  upload_phase=FINISH  video_id=<id>  video_state={estado}  description ({len(texto)} caracteres)"
           + (f"  is_ai_generated=true ({VERSION_IA})" if ia else ""))
    salida(f"  Después: GET /<post_id>?fields=permalink_url y una fila en {os.path.basename(fb or FB_PUBLICADOS)}")
    if ia:
        salida(f"  Etiqueta de IA: va en FINISH (guía de Reels); si FINISH devuelve un post_id, además POST /<post_id> is_ai_generated=true")
    for a in avisos:
        salida("  aviso: " + a)
    if not de_verdad:
        return 0
    token = token_de(marca, entorno)
    if not token:
        raise ErrorFb(falta_token(marca))
    local = None
    if not responde(url_video, http):
        if archivo and os.path.isfile(archivo) and not es_puntero(archivo):
            local = archivo
            salida(f"  aviso: {url_video} no responde (Pages lo archivó después de Instagram): sube el archivo local")
        else:
            raise ErrorFb(f"NO SE PUBLICA: el video no responde por su URL pública ({url_video}) y no hay archivo local entero que subir")
    meta = Pagina(token, pagina, http)
    video_id, upload_url = meta.reel_iniciar()
    if local:
        meta.reel_subir_archivo(upload_url, local)
    else:
        meta.reel_subir(upload_url, url_video)
    post_id = meta.reel_terminar(video_id, texto, estado, ia=ia)
    enlace = meta.permalink(post_id)
    try:
        anotar_fb({"slug": slug, "post_id": post_id, "permalink": enlace, "publicado_utc": ahora()}, fb)
    except OSError as ex:
        salida(f"  ERROR salió el Reel {post_id} ({enlace}) pero no pude anotarlo: {ex}. Anotarlo a mano en fb-publicados.csv antes de repetir.")
        return 1
    salida(f"  Publicado: {enlace} (post_id {post_id})")
    if ia:
        salida("  Etiqueta de IA: enviada en FINISH (is_ai_generated=true)")
        if post_id != video_id:  # FINISH dio el id del post de Página: se confirma con la edición documentada (v27.0)
            try:
                meta.etiqueta_ia(post_id)
                salida("  Etiqueta de IA: confirmada en el post (POST /<post_id> is_ai_generated=true)")
            except ErrorFb as ex:
                if SIN_PERMISO_EDITAR in str(ex):  # the flag already went in FINISH; only this second edit is refused (N saw the label, 24-dec-2026)
                    salida(f"::warning::ETIQUETA-IA Reel {post_id} ({enlace}): label sent in FINISH; Meta refused the confirm edit (app permission).")
                    return 0
                salida(f"  ERROR ETIQUETA-IA el Reel {post_id} ({enlace}) salió y está anotado, pero Meta no confirmó la etiqueta de IA "
                       f"al editar el post: {dp.limpiar(str(ex), token, meta._pt)}. Mirar el Reel en Meta Business Suite (Editar > AI info) "
                       "y ponerla a mano si falta.")
                return 1
        else:
            salida("  aviso: FINISH no devolvió post_id (la guía solo promete success): la etiqueta no se puede releer; mirar el Reel")
    return 0


def leer(slug, de_verdad=False, pagina=None, http=dp.http_real, fb=None, salida=print, marca="dd"):
    """Lee las métricas del post de ese slug. Una métrica que la API no da se dice tal cual; no se inventa."""
    if not SLUG.match(slug or ""):
        raise ErrorFb(f"slug raro: {slug!r}")
    if marca not in MARCAS_POST:
        raise ErrorFb(f"marca desconocida: {marca!r} ({', '.join(MARCAS_POST)})")
    if marca == "dd":
        pagina = pagina or dp.env("DD_FB_PAGE_ID") or dp.PAGINA_FB  # lo de siempre
    else:
        pagina = vigilar_pagina(marca, pagina) if pagina else pagina_de(marca)
    fila = next((r for r in leer_fb(fb) if r["slug"] == slug), None)
    if not fila:
        raise ErrorFb(f"{slug} no está en fb-publicados.csv: no hay post que leer")
    salida(("DE VERDAD: " if de_verdad else "EN SECO: ") + f"leer {slug} (post {fila['post_id']}, {fila['permalink']}, publicado {fila['publicado_utc']})")
    if not de_verdad:
        for m in METRICAS:
            salida(f"  GET /{fila['post_id']}/insights?metric={m}&period=lifetime")
        salida(f"  GET /{fila['post_id']}?fields=reactions.summary(true).limit(0),comments.summary(true).limit(0),shares")
        return 0
    token = token_de(marca)
    if not token:
        raise ErrorFb(falta_token(marca))
    meta = Pagina(token, pagina, http)
    nombres = {"post_media_view": "vistas (post_media_view)", "post_total_media_view_unique": "personas que lo vieron (post_total_media_view_unique)",
               "post_reactions_by_type_total": "reacciones por tipo (post_reactions_by_type_total)", "post_clicks": "clics (post_clicks)"}
    for m in METRICAS:
        est, v = meta.metrica(fila["post_id"], m)
        salida(f"  {nombres[m]}: {json.dumps(v, ensure_ascii=False) if est == 'ok' else 'NO DISPONIBLE: ' + str(v)}")
    for k, (est, v) in meta.conteos(fila["post_id"]).items():
        salida(f"  {k}: {v if est == 'ok' else 'NO DISPONIBLE: ' + str(v)}")
    salida("  impresiones: no existe. post_impressions* y post_impressions_unique* están deprecadas (la referencia las marca 'Deprecated above Graph API v25'); las reemplaza post_media_view.")
    return 0


def reponer(origen, fb=None, salida=print):
    """Para el workflow: suma a fb-publicados.csv (el de main, recién bajado) las filas que falten de otro CSV. Idempotente."""
    n = sum(1 for r in leer_fb(origen) if anotar_fb(r, fb))
    salida(f"OK {n} fila(s) repuestas")
    return n


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    for nombre in ("publicar", "leer", "etiquetar"):
        p = sub.add_parser(nombre)
        p.add_argument("slug")
        if nombre == "etiquetar":
            p.add_argument("--marca", required=True, choices=tuple(m for m in PAGINAS if PAGINAS[m]["ia"]))
        else:
            p.add_argument("--marca", default="dd", choices=MARCAS_POST, help="la Página de la marca (por defecto dd, lo de siempre)")
        g = p.add_mutually_exclusive_group()
        g.add_argument("--seco", action="store_true", help="(por defecto) imprime lo que haría, sin llamar")
        g.add_argument("--de-verdad", action="store_true", help="llama a la API")
    rl = sub.add_parser("reel", help="Reel en la Página de la marca (seco por defecto; lo llama publicar.py, paso facebook)")
    rl.add_argument("slug")
    rl.add_argument("--marca", required=True, choices=MARCAS)
    rl.add_argument("--video", required=True, help="URL https pública del mp4")
    rl.add_argument("--archivo", help="el mp4 de la cola: se sube si la URL ya no responde (Pages lo archivó)")
    rl.add_argument("--descripcion-archivo", required=True, help="archivo con el caption (el texto de terceros no pasa por el shell)")
    rl.add_argument("--estado", default="PUBLISHED", choices=("DRAFT", "PUBLISHED"))
    g = rl.add_mutually_exclusive_group()
    g.add_argument("--seco", action="store_true")
    g.add_argument("--de-verdad", action="store_true")
    r = sub.add_parser("reponer")
    r.add_argument("origen")
    a = ap.parse_args(argv)
    token = token_de(a.marca if getattr(a, "marca", None) in PAGINAS else "dd")
    try:
        if a.cmd == "reponer":
            reponer(a.origen)
            return 0
        if a.cmd == "reel":
            with open(a.descripcion_archivo, encoding="utf-8") as f:
                return publicar_reel(a.slug, a.marca, a.video, f.read(), a.de_verdad, estado=a.estado, archivo=a.archivo)
        if a.cmd == "etiquetar":
            return etiquetar(a.slug, a.marca, a.de_verdad)
        return (publicar if a.cmd == "publicar" else leer)(a.slug, a.de_verdad, marca=a.marca)
    except ErrorFb as e:
        print("ERROR " + dp.limpiar(str(e), token), file=sys.stderr)
        return 2
    except Exception as e:  # noqa: BLE001
        print(f"ERROR {type(e).__name__}: " + dp.limpiar(str(e), token), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
