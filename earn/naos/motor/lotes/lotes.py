#!/usr/bin/env python3
"""lotes.py: what both answering jobs share to reply from text written ahead of time (no model at reply time).

The banks are JSON files under lotes/<channel>/: general.json (parts that fit any post and direct messages) and posts-*.json
(lines for one post, found by its caption or media id). A reply is put together from parts (opener, middle, closer and, for Sara,
the bio tag) and picked by code: the person's first name only when it is on a fixed list, topics only from a fixed list (their
words are never copied back), the hour and place, and whether she has answered them before. LEEME.md has the whole picture.
"""
import glob
import json
import os
import random
import re
import unicodedata

AQUI = os.path.dirname(os.path.abspath(__file__))
ULTIMAS = 30          # no line is sent again within this many replies, and never twice to the same account
INTENTOS = 12         # combinations tried for one middle before moving on


def plano(t):
    """Lower case, no accents, straight apostrophes, single spaces: the shape the lists and the history are compared in."""
    t = unicodedata.normalize("NFKD", unicodedata.normalize("NFKC", t or "").lower().replace("\u2019", "'"))
    return re.sub(r"\s+", " ", "".join(c for c in t if not unicodedata.combining(c))).strip()


def clave_caption(caption):
    """The first 80 letters and digits of a caption: what a post is found by. Links, marks and emojis do not count."""
    t = re.sub(r"(?:https?://|www\.)\S*", " ", caption or "")
    return re.sub(r"[\W_]+", " ", plano(t)).strip()[:80].strip()


# ---------- the banks ----------

class Banco:
    def __init__(self, canal, general, posts):
        self.canal, self.general, self.posts = canal, general, posts

    def parte(self, lang, grupo, *claves):
        """The list at general[lang][grupo][claves...], or []."""
        d = (self.general.get(lang) or {}).get(grupo)
        for k in claves:
            d = d.get(k) if isinstance(d, dict) else None
        return list(d) if isinstance(d, list) else []

    def post(self, caption="", media_id=""):
        """The entry of one post: by media id, else by the start of its caption. None when unknown (general lines then)."""
        if media_id:
            for p in self.posts:
                if str(p.get("media_id") or "") == str(media_id):
                    return p
        k = clave_caption(caption)
        if len(k) < 12:
            return None
        for p in self.posts:
            q = clave_caption(p.get("caption", ""))
            if len(q) >= 12 and (k == q or (min(len(k), len(q)) >= 40 and (k.startswith(q) or q.startswith(k)))):
                return p
        return None

    def lineas_post(self, entrada, lang, *claves):
        d = (entrada or {}).get(lang) or {}
        return [x for k in claves for x in d.get(k, [])]


def cargar(canal, carpeta=None):
    """The bank of a channel ("sara" or "cella"), or None when there is none or it cannot be read (the old behaviour then)."""
    base = os.path.join(carpeta or AQUI, canal)
    try:
        with open(os.path.join(base, "general.json"), encoding="utf-8") as f:
            general = json.load(f)
    except (OSError, ValueError) as e:
        print(f"banco de lotes ({canal}): no se pudo leer general.json ({type(e).__name__})")
        return None
    posts = []
    for ruta in sorted(glob.glob(os.path.join(base, "posts-*.json")), reverse=True):   # the newest batch wins
        try:
            with open(ruta, encoding="utf-8") as f:
                posts += [p for p in json.load(f).get("posts", []) if isinstance(p, dict)]
        except (OSError, ValueError, AttributeError) as e:
            print(f"banco de lotes ({canal}): {os.path.basename(ruta)} no se pudo leer ({type(e).__name__}); sigo sin él")
    return Banco(canal, general, posts)


# ---------- the person's first name: only from a fixed list ----------

_NOMBRES = """
adriana agustin alan alba alberto alejandra alejandro alex alexa alexander alexandra alfonso alfredo alice alicia alison allison alvaro
amanda amelia amy ana anabel anahi andrea andres andrew angela angelica angie anna antonia antonio ariadna ariana arturo ashley
audrey aurora barbara beatriz belen benjamin bernardo bianca brandon brenda brian bruno brayan camila camilo carla carlos carmen
carol carolina catalina cecilia cesar charlie charlotte chloe christian christopher cindy claire clara claudia cristian cristina
cristobal daniel daniela danny david dayana deisy diana diego dominic dora edgar eduardo elena eli elias elisa elizabeth ella
ellie emilia emiliano emilio emily emma enrique erick erika ernesto esteban estefania esther ethan eva evelyn fabian fabiola
felipe fernanda fernando flavia florencia francisco franco gabriel gabriela gael george gerardo german gina giovanni gisela
gloria gonzalo grecia gregory guadalupe guillermo gustavo hannah hector helena henry hernan hugo ian ignacio ines ingrid irene
isaac isabel isabella isidora ivan jack jacob jaime james jasmine jason javier jenny jennifer jeronimo jessica jesica jimena
joaquin joel johana john jonathan jordan jorge jose josefina joseph joshua juan juana juanita juanpablo judith julia julian
juliana julieta julio karen karina karla kate katherine kathleen kelly kevin kim kimberly laura lauren leandro leidy leonardo
leslie leticia liam lidia liliana lina linda lisa lizeth lorena lorenzo lourdes lucas lucia luciana lucy luis luisa luna
magdalena maite manuel manuela marcela marcelo marco marcos margarita maria mariana mariano maribel mariela marina mario marisol
marta martha martin martina mary mateo matias matthew mauricio maximiliano mayra megan melanie melissa mercedes mia michael
michelle miguel milagros milena mireya miriam monica monique nadia nancy natalia natalie nathan nathalia nelson nicolas nicole
noelia noemi nora norma olga olivia oliver omar oscar pablo pamela paola patricia patrick paula paulina pedro peter pilar
rachel rafael ramiro ramon raquel raul rebeca rebecca regina renata renato ricardo richard rita roberto rocio rodrigo rolando
romina ronald rosa rosario roxana ruben ruth sabrina salome salvador samantha samuel sandra santiago sara sarah saul sebastian
selena sergio sharon sheila silvana silvia simon simona sofia sol sonia sophia sophie stefania stephanie steven susana tamara
tania tatiana teresa thomas tiffany timothy tomas valentina valeria vanesa vanessa veronica vicente victor victoria violeta
viviana walter wendy william wilson ximena yamile yamileth yesica yessica yolanda yuliana zoe
"""
NOMBRES = frozenset(_NOMBRES.split()) - {"sol", "luna", "linda"}   # words that would read as something else
_NEGOCIO = re.compile(r"(shop|store|tienda|oficial|official|studio|boutique|moda|foto|photo|music|salon|spa|fan(s|page)?\b|page|bot\b|club|dj\b|marca|brand|agency|agencia)")


def nombre(usuario="", mostrado=""):
    """Their first name when it safely looks like one (on the list, not a shop or a page), else "". From a display name when there
    is one, else from the start of the username, cut at dots, underscores and digits ("maria.g_92" gives "Maria")."""
    fuente = (mostrado or "").strip()
    if fuente:
        piezas = re.findall(r"[^\W\d_]+", fuente)
    else:
        fuente = (usuario or "").strip()
        piezas = [p for p in re.split(r"[._\-\d]+", fuente) if p]
    if not piezas or _NEGOCIO.search(plano(fuente)):
        return ""
    p = piezas[0]
    return p[:1].upper() + p[1:].lower() if len(p) >= 3 and plano(p) in NOMBRES else ""


# ---------- what they mentioned, from a fixed list ----------

TEMAS = (   # first match wins; the reply never repeats their words, only speaks about the topic
    ("coffee", r"\b(coffee|cafe|cafecito|tinto|tintico|latte|capuchino|espresso)\b"),
    ("cat", r"\b(cat|cats|kitty|kitten|gato|gata|gatos|gatito|gatita|michi|panela)\b"),
    ("dog", r"\b(dog|dogs|puppy|perro|perrito|perrita|cachorro)\b"),
    ("food", r"\b(food|comida|arepa|arepas|empanada|empanadas|pizza|sushi|tacos|chocolate|bunuelo|bunuelos|natilla|ajiaco)\b"),
    ("rain", r"\b(rain|rainy|raining|lluvia|lloviendo|llueve|aguacero)\b"),
    ("beach", r"\b(beach|ocean|sea|playa|mar)\b"),
    ("travel", r"\b(travel|travelling|traveling|trip|viaje|viajes|viajar|viajando|vacaciones|vacation)\b"),
    ("dance", r"\b(dance|dancing|bailar|baile|bailando|salsa)\b"),
    ("music", r"\b(music|song|songs|musica|cancion|canciones|vallenato|reggaeton|concert|concierto)\b"),
    ("gym", r"\b(gym|workout|gimnasio|gym|entreno|entrenar|running)\b"),
    ("books", r"\b(book|books|reading|libro|libros|leer|leyendo)\b"),
    ("moon", r"\b(moon|luna|stars|estrellas)\b"),
    ("window", r"\b(window|ventana|balcony|balcon|rooftop|terraza|azotea)\b"),
    ("bed", r"\b(bed|cama|pillow|almohada|blanket|cobija|couch|sofa|sillon|ceiling)\b"),
    ("work", r"\b(at work|working|my job|office|oficina|camello|en el trabajo|trabajando)\b"),
    ("weekend", r"\b(weekend|friday|finde|fin de semana|viernes)\b"),
    ("colombia", r"\b(colombia|medellin|paisa|cartagena|bogota|cali)\b"),
)


def temas(texto):
    t = plano(texto)
    return [tid for tid, rx in TEMAS if re.search(rx, t)]


def jugueton(texto):
    """True when they wrote playfully: laughter, double exclamation marks or a wink."""
    return bool(re.search(r"ja(ja)+|je(je)+|\bha(ha)+|\blol\b|\blmao\b|!{2,}|😂|🤣|😏|😜|😝|😉|🙈", (texto or "").lower()))


HUSOS = {"europa": 1, "dubai": 4, "tokio": 9, "nueva_york": -4}   # places off Colombia time; the calendar itself runs on it


def franja(ahora, huso=-5):
    """Time of day where the reply is "written from": manana, tarde, noche or madrugada. `ahora` is an aware datetime."""
    h = int((ahora.timestamp() // 3600 + huso) % 24)
    return "manana" if 5 <= h < 12 else "tarde" if 12 <= h < 18 else "noche" if 18 <= h < 23 else "madrugada"


# ---------- who may be under 18 (both channels; erring towards silence costs a reply, the other way does not) ----------

MENOR = (   # matched against plano(text)
    r"\b(school|homework|classmates?|recess|my teacher|my class|high ?school|middle school|kindergarten)\b",
    r"\b(colegio|cole|escuela|recreo|bachillerato|primaria|secundaria|icfes|mi profe|mi profesora?|tareas? (del|de la|de mate))\b",
    r"\b(born in|naci en|nacid[oa] en|soy del?)\s*(el )?20(09|1\d)\b",
    r"\b(my (mom|mum|dad|parents)|mi (mama|papa)|mis (papas|padres))\b.{0,30}\b(let|allow|grounded|deja|dejan|castig)",
    r"\b(1[0-7])\s+(here|aqui)\b|^\W*1[0-7]\s*(f|m)?\W*$",
    r"\b(sweet sixteen|quinceanera|mis quince|mis 15)\b",
    r"\b((6|7|8|9|10|11|12)th grade|(sexto|septimo|octavo|noveno|decimo|once) grado|grado (sexto|septimo|octavo|noveno|decimo|once))\b",
    # "teen", an age said sideways ("13 btw", "(13)", "f13", "my age is 13")
    r"\b(teen|teens|teenager|teenaged|adolescente|adolescentes|preteen|tween|puberty|pubertad)\b",
    r"\b(my age( is|s)?|mi edad( es)?|age|edad) ?[:=]? ?(1[0-7]|[5-9]|thirteen|fourteen|fifteen|sixteen|seventeen|trece|catorce|quince|dieciseis|"
    r"diecisiete)\b",
    r"(?<![\w$.,:/+-])1[0-7] ?,? ?(btw|by the way|por cierto|fyi|here|aqui|yrs?|yo)\b|\( ?1[0-7] ?[mf]? ?\)|\b[mf] ?1[0-7]\b",
    # school years: "8vo", "10mo", "9th grader", "year 9", "class of 2029", "promo 2027", "born 2011", prepa
    r"\b([4-9]|1[01])(vo|mo|to|no|avo|o)\b",
    r"\b((6|7|8|9|10|11|12)(th)?|fourth|fifth|sixth|seventh|eighth|ninth|tenth|eleventh|twelfth) ?(grader|grade)\b|\bgrader\b|\byear ([7-9]|1[01])\b",
    r"\b(class of|promo|promocion)( de)? ?'?(20)?(2[6-9]|3\d)\b",
    r"\b(born|nacid[oa]|naci)\b.{0,12}(\b20(0[89]|1\d)\b|'(0[89]|1\d)\b)",
    r"\b(prepa|preparatoria|bachiller|bachillerato|liceo|homeroom|junior year|senior year|my prom|prom night)\b",
    r"\b(i am|im|i m) (a |still a |only a |just a )?(little|young|kid|child|boy|girl|minor)\b",
    r"\bsoy (un |una |apenas |solo |todavia |aun )*(nin[oa]|chiquit[oa]|menor|pequen[oa]|pelad[oa]|sardin[oa])\b",
)


def posible_menor(texto):
    t = plano(texto).replace("'m ", "m ")
    return any(re.search(rx, t) for rx in MENOR)


# ---------- what was already said ----------

_HUECOS = {"{nombre}": r".{1,30}?", "{e}": r".{1,20}?", "{donde}": r".{1,40}?", "{plan}": r".{1,100}?"}


def patron(parte):
    """A regex for a part with its blanks open, to find it inside a line that was already sent."""
    out = re.escape(plano(parte))
    for hueco, rx in _HUECOS.items():
        out = out.replace(re.escape(hueco), rx)
    return out


class Historial:
    """Replies already sent: read back from Instagram or the ledger, plus those planned in this run. No file of its own."""

    def __init__(self):
        self.filas = []   # (order, plain text, {account ids})

    def anotar(self, texto, cuenta="", cuando=None, repetida=False):
        """repetida: the same reply is already counted (ledger and thread both show it); it only links the text to the account."""
        cuentas = {c for c in ([cuenta] if isinstance(cuenta, str) else cuenta or []) if c}
        orden = (cuando.timestamp() if hasattr(cuando, "timestamp") else float("inf"), len(self.filas))
        self.filas.append((orden, plano(texto), cuentas, repetida))

    def ultimas(self, n=ULTIMAS):
        return [t for _, t, _, repetida in sorted(self.filas, key=lambda f: f[0]) if not repetida][-n:]

    def de_cuenta(self, cuenta):
        cs = {c for c in ([cuenta] if isinstance(cuenta, str) else cuenta or []) if c}
        return [t for _, t, c, _ in self.filas if cs & c]

    def contiene(self, parte, textos):
        if not plano(parte):
            return False
        rx = re.compile(patron(parte))
        return any(rx.search(t) for t in textos)

    def igual(self, plantilla, textos):
        rx = re.compile(patron(plantilla) + r"(?: · cella)?\Z")
        return any(rx.match(t) for t in textos)


# ---------- putting a reply together ----------

def unir(*partes):
    """The parts of a reply in a row, with a full stop where one would otherwise run into the next."""
    out = ""
    for p in (p.strip() for p in partes if p and p.strip()):
        if out and (out[-1].isalnum() or out[-1] == "}") and (p[0].isalpha() or p[0] in "¿¡("):
            out += "."
        out = f"{out} {p}" if out else p
    return out


def componer(niveles, aperturas, cierres, colas, rellenar, valido, historial, cuenta, rnd):
    """(filled line, template) or None.
    niveles: lists of middles, the most personal first. aperturas: openers ("" is one), or a function of the middle that returns them. cierres(m), colas(m): closers and tags that
    may follow middle m. rellenar(template) fills the blanks. valido(line) is the channel's output control.
    A line is never one of the last 30 (nor one this account already got) and this account never gets the same middle twice; a middle
    used in the last 30 comes back only when nothing fresh is left."""
    suyas, ultimas = historial.de_cuenta(cuenta), historial.ultimas()
    recientes = historial.ultimas(5)
    for estricto in (True, False):
        for nivel in niveles:
            medios = list(nivel)
            rnd.shuffle(medios)
            for m in medios:
                if historial.contiene(m, suyas) or (estricto and historial.contiene(m, ultimas)):
                    continue
                cs, bs = list(cierres(m)) or [""], list(colas(m)) or [""]
                cs = [c for c in cs if not c or not historial.contiene(c, suyas)] or cs   # not the same question twice to one person
                bs = [b for b in bs if not b or not historial.contiene(b, suyas)] or bs
                todas = list(aperturas(m) if callable(aperturas) else aperturas) or [""]
                frescas = [a for a in todas if not a or not any(historial.contiene(a, [t]) for t in recientes)] or todas
                for i in range(INTENTOS):
                    a = rnd.choice(frescas if i < INTENTOS // 2 else todas)
                    plantilla = unir(a, m, rnd.choice(cs), rnd.choice(bs))
                    if historial.igual(plantilla, ultimas) or historial.igual(plantilla, suyas):
                        continue
                    linea = rellenar(plantilla)
                    if valido(linea):
                        return linea, plantilla
    return None


def dado(semilla):
    return random.Random(str(semilla))
