#!/usr/bin/env python3
"""imagenes.py: Sara answers a direct message with one photo from her bank, besides the kind text (N, 16 Dec 2026: "Sara should be posting
as well as answering messages even answering messages with images we have created and passed this or are properly cut").

The bank is banco_imagenes.json: photos kept for messages and never posted (N, 29 Dec 2026), cut 4:5, public on the sara-site Pages host (the files are not in this repo).
No model chooses anything: the photo is picked by a hash of the person's id plus the UTC date among the photos tagged with the reply's
category, so one person gets the same photo all day and a different one the next day.

Only in DMs: a public comment reply cannot carry an image through the API. A photo in a DM has no platform AI label, so each one carries a
small "made with AI" mark in the picture itself.

Switch: modo_imagen.txt = apagado | simulacro | enviar (enviar also needs PUBLICAR_SARA = on and the DM round in enviar).
  python3 imagenes.py            # checks the bank and prints how many photos each category has
"""
import hashlib
import json
import os
import sys
import urllib.parse

AQUI = os.path.dirname(os.path.abspath(__file__))
BANCO_ARCHIVO = os.path.join(AQUI, "banco_imagenes.json")
MODO_ARCHIVO = os.path.join(AQUI, "modo_imagen.txt")
MODOS = ("apagado", "simulacro", "enviar")

# categories of the text reply that may carry a photo; never money_or_gifts, meet_or_contact, real_ai, vote, unsure or sensitive
CATEGORIAS = frozenset({"praise", "flirty", "greeting", "emoji", "link_ask", "outfit", "whereabouts", "content_ask"})
# newer text categories borrow the photos of an older one; every other new category (bad day, needs, story, holidays...) goes without a photo
ALIAS = {"how_are_you": "greeting", "morning": "greeting", "night": "greeting", "origin": "whereabouts", "plans": "whereabouts",
         "tema:viaje": "whereabouts", "tema:ropa": "outfit", "tema:fotos": "content_ask"}
HOST = "hardlypythonnmr.github.io"
RUTA = "/sara-site/assets/respuestas/"
EXTENSIONES = (".jpg", ".jpeg", ".png")   # Meta: image attachments are png or jpeg, up to 8 MB
MAX_DIA = 30          # photos in 24 h, all conversations
MAX_RONDA = 4         # photos per run (comments and DMs share the run's minutes)
PAUSA_FOTO = (3, 8)   # seconds between the text and its photo, like a person attaching it right after

NOTA_IA = {"es": "(la foto es creada con IA, como yo 🤍)", "en": "(the photo is AI-made, just like me 🤍)"}


def leer_modo(arg=None, archivo=MODO_ARCHIVO):
    try:
        with open(archivo, encoding="utf-8") as f:
            en_archivo = f.read().strip().lower()
    except OSError:
        en_archivo = "apagado"
    pedido = (arg or "").strip().lower()   # "apagado" in the file wins over whatever was typed
    modo = "apagado" if en_archivo == "apagado" and pedido in ("", *MODOS) else (pedido or en_archivo)
    if modo not in MODOS:
        sys.exit(f"modo_imagen '{modo}' no vale: {', '.join(MODOS)}. No salió nada.")
    return modo


def url_ok(url):
    """https, on the sara-site Pages host, under assets/respuestas/, jpeg or png."""
    try:
        u = urllib.parse.urlsplit(url or "")
    except ValueError:
        return False
    return (u.scheme == "https" and u.hostname == HOST and u.port is None and not u.query and not u.fragment and u.path.startswith(RUTA)
            and ".." not in u.path and u.path.lower().endswith(EXTENSIONES))


def cargar(archivo=BANCO_ARCHIVO):
    """The bank, only items with an id, a valid URL and at least one category; sorted by id so the choice does not depend on file order."""
    try:
        datos = json.load(open(archivo, encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return sorted((x for x in datos if isinstance(x, dict) and x.get("id") and url_ok(x.get("url")) and x.get("categorias")),
                  key=lambda x: x["id"])


def categoria_foto(categoria):
    return ALIAS.get(categoria, categoria)


def elegir(banco, categoria, persona_id, fecha, sitios=None):
    """One photo for this person today (fecha = UTC date), or None. A hash of the person's id gives a starting point and the day number
    moves it one step a day, so the same person gets a different photo on consecutive days when the category has more than one."""
    if categoria not in CATEGORIAS or not persona_id:
        return None
    # a photo tagged with a place only goes out while she is there (calendario.json), so a picture never contradicts the story
    cands = [x for x in banco if categoria in x.get("categorias", ()) and (sitios is None or not x.get("sitio") or x["sitio"] in sitios)]
    if not cands:
        return None
    base = int(hashlib.sha256(str(persona_id).encode()).hexdigest(), 16)
    return cands[(base + fecha.toordinal()) % len(cands)]


def con_nota(texto, idioma):
    # N, 16 Dec: no AI note in DMs; the profile, bio and post labels already say it
    return texto


def mensaje(url):
    """The Send API body for one image by URL (Instagram Messaging: attachment type image, payload url)."""
    return {"attachment": {"type": "image", "payload": {"url": url}}}


def main():
    banco = cargar()
    print(f"banco_imagenes: {len(banco)} fotos válidas")
    for c in sorted(CATEGORIAS):
        print(f"  {c}: {sum(1 for x in banco if c in x['categorias'])}")
    return 0 if banco else 1


if __name__ == "__main__":
    sys.exit(main())
