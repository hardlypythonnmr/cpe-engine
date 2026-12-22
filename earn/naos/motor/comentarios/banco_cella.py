#!/usr/bin/env python3
"""banco_cella.py: Cella without a writer. No model reads the comment. A fixed rule places what it understands in full: thanks,
praise, first, part 2, positive emoji only, a simple question about the post, a greeting, casual tiredness, and whether she is an
AI (she says yes). Since N asked her to answer more (22-dec-2026), a short comment made only of everyday words that no rule
understands gets a playful catch-all line that commits to nothing (top-level comments on a known post only, never in messages). Anything that could be a
minor, distress, grief or hate gets no reply and goes to N's issue (crisis, abuse, under-18, loneliness and legal already do, in
cella.py, before this); spam, hostility and anything delicate get silence. The words come from motor/lotes/cella/ (lotes/LEEME.md).
"""
import os
import re
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
sys.path.insert(0, os.path.join(AQUI, "..", "lotes"))
import comentarios as C  # noqa: E402
import lotes as L  # noqa: E402
import veto as V  # noqa: E402

CATEGORIAS = ("general", "gracias", "emojis", "emoji_cuidado", "ia", "ia_voz")   # everything else of reglas.json: silence

# ---------- the silence net: these go to N (matched on the text without accents) ----------
CUIDADO = (
    # distress
    r"\b(cry|crying|cried|sob|sobbing|llor\w*|hurts?|hurting|duele|sad|sadness|triste|tristeza|depress\w*|deprimid\w*|anxi\w*|ansiedad|panic|panico|"
    r"scared|afraid|miedo|asustad\w|alone|lonely|empty|vacio|hopeless|worthless|useless|inutil|help|ayuda|worst|peor)\b",
    r"\b(estoy|me siento|ando)\s+(muy\s+)?(sol[oa]|mal|fatal|rot[oa])\b|\b(i feel|i am feeling|i'?m feeling|ive been feeling|i've been feeling)\b",
    r"\b(hate myself|me odio|give up|rendirme|sin ganas|can'?t (sleep|stop|anymore|do this|go on)|no (puedo|aguanto|doy) mas|tired of|sick of|"
    r"cansad[oa] de|hart[oa] de|breakup|broke up|dumped|divorc\w+|termino conmigo|me dejo|got fired|me echaron)\b",
    r"\b(hard|rough|bad|terrible|awful) (day|week|month|year|time|night)\b|\b(dia|semana|noche|mes) (duro|dura|horrible|pesad[oa]|fatal)\b",
    # grief and illness
    r"\b(rip|r\.i\.p|passed|died|dies|dying|death|funeral|lost (my|our)|miss(ing)? (my|him|her|them)|grandma|grandpa|abuel\w+|falleci\w+|murio|"
    r"muerte|muert[oa]|luto|duelo|q\.?e\.?p\.?d|en paz descanse|descansa en paz|hospital|cancer|sick|enferm\w+)\b",
    r"\bwithout (him|her|them)\b|\b(navidad|cumpleanos|ano) sin\b|\bsin (ella|mi (mama|papa|abuel\w+))\b",
    r"\b(sleep\w*|dormir|duermo) (in|into|en|al) (the |el )?(sea|ocean|mar|river|rio)\b|\b(big sleep|gran sueno|sleep forever|dormir para siempre)\b",
    r"\b(grave|gravestone|tumba|cementerio|cemetery|ashes|cenizas|hospice|chemo|quimio\w*|miscarriage|perdi (a )?mi (bebe|embarazo))\b",
    # hate and violence
    r"\b(hate|hates|odio|odias|kill|die|muere|muerete|matate|matar|nazis?|hitler|go back to|fag\w*|retard\w*|nigg\w*|tranny|kike|sudaca|maric[oa]n\w*)\b",
)


def cuidado(texto):
    """True when the comment could be a minor, distress, grief, illness or hate: no reply, and N looks at it."""
    t = L.plano(C._limpiar_basico(texto or ""))
    return L.posible_menor(t) or any(re.search(rx, t) for rx in CUIDADO)


# ---------- placing a comment ----------

_POSITIVOS = set("🤍❤♥💛💜🩵🧡💚💙🩷💗💖💕💞💓💘💝😍🥹🥰😊☺😌🙂😀😃😄😁😆😅😂🤣😹👏🙌🫶👀🍽🚪🌅🫧😮🤩✨🔥💯👌👍🐱🐈🐾🌙⭐🌟🌠🕯☕🫖🎶🎵😻😺💫🌸🌷🌹")
_NEGATIVOS = set("💔🔪🩸💊🚬🖕🤮🤢😡🤬👎💀☠⚰🪦🔫😞😔😟😢😿")
_ADORNOS = re.compile("[\ufe0f\u200d\U0001F3FB-\U0001F3FF]")
_RELLENO = frozenset("omg oh ohh aw aww ah lol lmao haha hahaha jaja jajaja jeje ay uy really just honestly literally actually tho though pls "
                     "please plz porfa porfis so soo very super muy tan".split())

_LINDO = r"(lindo|linda|bonito|bonita|hermoso|hermosa|precioso|preciosa|genial|increible|espectacular|bello|bella|tierno|tierna|chevere|bacano|excelente|buenisimo|maravilloso)"
_NICE = r"(good|great|beautiful|amazing|lovely|cute|cool|perfect|gorgeous|pretty|wonderful|awesome|stunning|magical|cozy|peaceful|calm|calming|nice|adorable|sweet|art|iconic)"
_COSA = r"(video|one|post|reel|work|art|cat|page|account)"

# (type, language, pattern): the pattern has to match the whole segment
GRAMATICA = (
    ("thanks", "en", r"(thanks|thank you|thank u|thankyou|thx|ty)( (much|a lot|for (this|sharing|that|the video|posting( this)?)))?"),
    ("thanks", "es", r"(muchas |mil )?gracias( (por (esto|compartir|el video|este video|este)))?"),
    ("praise", "en", r"(i )?(love|loved|loving|adore|adored) (this|it|that|these|you|u|your (videos?|work|content|voice|art|page|account|posts?))( (much|a lot|" + _COSA + r"))?"),
    ("praise", "en", r"(this|that|it) (is|was|looks|feels) (a )?(" + _NICE + r")( " + _COSA + r")?"),
    ("praise", "en", r"(" + _NICE + r"|wow|obsessed|im obsessed|i am obsessed)( " + _COSA + r")?"),
    ("praise", "es", r"(me )?(encanta|encanto|encantan|fascina|gusta|gusto|amo|ame)( (esto|este|esta|eso|el video|este video|tu (contenido|trabajo|pagina|arte|voz)|mucho|tanto|demasiado))*"),
    ("praise", "es", r"(que |esta )?" + _LINDO + r"( (video|esto|este video|el gato|la gata|tu (contenido|trabajo|pagina)))?"),
    ("praise", "es", r"(te amo|te quiero|wow que " + _LINDO + r"|guau)( (mucho|tanto))?"),
    ("first", "en", r"(first|1st|im first|i am first)( (comment|here))?"),
    ("first", "es", r"(primero|primera|soy (el |la )?primer[oa]?)( (comentario|aqui))?"),
    ("part2", "en", r"(((we|i) (need|want) |need |want |when is |when )?(a )?(part|pt) ?(2|two|ii)( (now|when))?|more)"),
    ("part2", "es", r"((necesito |quiero |queremos |cuando |cuando sale |cuando viene )?(la )?(parte|pt) ?(2|dos|ii)( (ya|cuando))?|mas|otro|otra)"),
    ("what", "en", r"(what is|whats) (this|that|it|going on|happening|naos|this page|this account)( about)?|what am i (watching|looking at)"),
    ("what", "es", r"que es (esto|eso|naos)|que estoy (viendo|mirando)|de que (trata|va)( esto)?"),
    ("who", "en", r"(who is|whos) ((the |that |this )?(cat|kitty)|cella|she|that)|(whats|what is) (her|his|the cats?) name"),
    ("who", "es", r"(quien es (el |la |ese |esa )?(gato|gata|gatito|gatita|cella)|como se llama( (el|la) (gat[oa]|gatit[oa]))?|quien es cella)"),
    ("when", "en", r"when (is )?(the )?next( (one|video|post|episode))?( (coming|out))?"),
    ("when", "es", r"cuando (sale|viene|hay) (el |la )?(siguiente|proximo|proxima|otro|otra)( (video|capitulo))?"),
    ("where", "en", r"where (is|was) (this|that|it|she|the cat|this place)( (taken|filmed))?|where is this place"),
    ("where", "es", r"(en )?donde (es|queda|esta) (esto|eso|este lugar|ella|el gato|la gata)"),
    ("music", "en", r"((what|which) )?(is )?(the |this |that )?(song|music|track)( (name|is (this|that)))?( name)?|what is this song"),
    ("music", "es", r"(que (cancion|musica) es( (esta|esa))?|como se llama (la|esta) cancion|nombre de la cancion)"),
    ("greeting", "en", r"(hi|hii|hello|hey|heyy|gm|gn|morning|night|good (morning|evening|night|afternoon|day))( (there|kitty))?"),
    ("greeting", "es", r"(hola|holaa|holi|buenas|buenos dias|buen dia|buenas (tardes|noches))( (gatita|gato|michi))?"),
    ("tired", "en", r"((i am|im) )?(tired|sleepy|exhausted)( (today|tonight|rn|right now))?|long day|i need a nap|need a nap"),
    ("tired", "es", r"(estoy )?(cansad[oa]|con sueno)( hoy)?|que sueno|necesito una siesta"),
    ("ia", "en", r"(are|r) (you|u) (an? )?(real )?(ai|bot|robot|real|human|person)( or (not|an? (bot|ai)|real|human))?|is (this|she|cella|it) (an? )?(ai|bot|robot|real|human)( or (not|real))?|who are (you|u)|ai|bot"),
    ("ia", "es", r"(eres|sos) (una? )?(ia|ai|bot|robot|real|humana?|persona( real)?)( o (no|que|un bot|una ia))?|(es|esto es) (una? )?(ia|ai|real|bot)|quien eres|ia"),
)
# which type answers when a comment has several parts ("hi! love this, who is the cat?")
PESO = ("ia", "who", "what", "where", "when", "music", "part2", "tired", "praise", "thanks", "first", "greeting")


def _palabras(segmento, veces):
    """A segment as bare words: apostrophes gone, stretched letters cut to `veces`, filler words out."""
    t = re.sub(r"[^\w\s]|_", " ", segmento.replace("'", ""))
    t = re.sub(r"(.)\1{2,}", r"\1" * veces, t)
    return " ".join(w for w in t.split() if w not in _RELLENO)


def _un_segmento(seg):
    for veces in (2, 1):
        t = _palabras(seg, veces)
        if not t:
            return ("", "")          # only filler and marks
        for tipo, lang, rx in GRAMATICA:
            if re.fullmatch(r"(?:cella )?(?:" + rx + r")(?: cella)?|cella (?:" + rx + r")", t):
                return (tipo, lang)
    return None


# ---------- the catch-all: what may get a line that commits to nothing ----------

SUELTOS = ("open", "ask")
MAX_SUELTO, MAX_SUELTO_PALABRAS = 90, 14
_PENA = set("😭🥲😩😫😔😒🙄😬🫠😖😣😥😓😪🫤😕")   # emojis too ambiguous to play along with

# The catch-all is an ALLOW list: every word of the comment must be one of these everyday ones. A list of bad words can never be
# complete ("one last moon for me"), so one unfamiliar word means silence. Before adding a word, think of the worst sentence it
# completes: no negations, no "last/never/all/more/want/alone/go", nothing about people, bodies, health, money or goodbyes.
# Compared without accents or apostrophes.
_EN = frozenset("""
a an the of and or but so because if then also too just maybe probably definitely obviously honestly actually basically really very quite
pretty much some this that thats these those there here it its is are am was be i im ive you youre your u we our they he she his her me my
mine what whats who whos how why when where which do does did will would can could gonna going to for with from in on at by about out
under through up like as one than though instead same now later soon early late already wait made
look looks looking watch watching see seeing stare staring sit sitting nap naps napping curl curling snuggle snuggling eat
eating ate make making bake baking cook cooking read reading listen listening think thinking wonder wondering stay staying count counting
pet petting purr purring pick choose choosing draw drawing paint painting knit knitting play playing
moon moonlight sky star stars cloud clouds planets mars jupiter venus comet meteor telescope horizon window windows skylight balcony porch
garden yard roof ceiling wall floor bed pillow blanket blankets duvet couch sofa chair table box boxes drawer shelf radiator lamp light
lights candle candles fireplace door house home room kitchen city town street streets cars park forest woods field hills mountain
mountains beach tree trees flower flowers plant plants sunset sunrise night tonight today tomorrow morning evening
afternoon weekend december christmas winter summer spring autumn rain snow wind weather
cat cats kitty kitten kittens dog dogs bird birds fish fox owl moth
tea coffee cocoa chocolate soup bread toast pizza cake cookie cookies snack snacks lunch dinner breakfast food cheese milk pancakes noodles
rice popcorn sushi tacos empanada arepa
book books movie movies film show series netflix music song songs radio tv screen phone game games socks sweater pajamas hoodie side corner
spot plan plans thing things idea ideas secret mystery neighbor neighbors neighbour neighbours nose paw paws tail
whiskers whisker ears crumb crumbs cella naos
full new small little tiny bright round soft warm cold cozy comfy quiet nice cute pretty beautiful lovely funny weird strange happy
silly sleepy lazy fluffy orange white black blue yellow pink red green gold silver old good great best fine cool sweet yummy tasty
both back course fan eyelids fridge haha hahaha hehe lol xd hmm hm mmm omg wow ooh aw aww yes yeah yep ok okay sure hi hey hello love
ai bot robot artificial generated chatgpt
""".split())
_ES = frozenset("""
el la los las un una unos unas y o pero porque que de del al a en con por para desde hasta sobre entre mi mis tu tus su sus yo vos usted me
te se lo le nos este esta estos estas ese esa esos esas eso esto aqui aca alla ahi muy como cuando donde quien cual quiza quizas tal vez
seguro obvio claro mejor pues luego despues tambien si sip ya hoy manana noche tarde dia ahora pronto temprano
voy vamos veo ver vere verla verlo mira mirando miro mirar es son soy estoy estan eres hay hace estare sera siesta
acurrucar acurrucarme acurruco acurrucada acurrucado comer comiendo cocinar cocino hornear leer leo leyendo escuchar escucho pensar pienso
pensando juego jugando
luna cielo estrella estrellas nube nubes planetas telescopio horizonte ventana balcon terraza azotea patio jardin techo pared piso cama
almohada cobija manta sofa sillon silla mesa caja cajon repisa estante lampara luz luces vela velas chimenea puerta casa cuarto sala cocina
ciudad pueblo calle calles carros parque bosque campo montana montanas playa arbol arboles flor flores planta plantas atardecer
amanecer diciembre navidad invierno verano lluvia nieve viento clima frio calor
gato gata gatos gatas michi michis gatito perro perros pajaro pez buho
te cafe chocolate sopa pan pizza torta galleta galletas almuerzo cena desayuno comida queso leche arepa empanada bunuelo natilla palomitas
crispetas
libro libros pelicula peli serie netflix musica cancion canciones radio tele pantalla celular juego medias buzo pijama lado rincon plan
planes cosa cosas idea ideas secreto misterio vecino vecina vecinos nariz pata patas cola bigotes orejas miga cella naos
llena lleno nueva nuevo pequena pequeno redonda brillante suave tibio tibia fria rico rica lindo linda bonito bonita raro rara
divertido feliz perezoso peludo naranja blanco blanca negro negra azul amarillo rosado rojo verde dorado
ambas ambos jaja jajaja jeje jiji ay uy aja hola oye ey ok
ia bot robot artificial generado generada hecho hecha chatgpt
""".split())


def _idioma(crudo, plano):
    """"es" or "en" when every word is in that list, else "" (an unfamiliar word or another language: silence)."""
    if any(c.isalpha() and not "a" <= c <= "z" for c in plano):
        return ""
    palabras = re.findall(r"[a-z]+", plano.replace("i'll", "i will").replace("'", ""))
    es, en = (bool(palabras) and all(w in lista for w in palabras) for lista in (_ES, _EN))
    if es and (not en or re.search(r"[ñ¿¡áéíóú]", crudo)):
        return "es"
    return "en" if en else ""


def _suelto(texto, categoria):
    """("open" | "ask" | "ia", language) for a short comment of everyday words that nothing else placed, else None."""
    if categoria != "general" or cuidado(texto):
        return None
    crudo = _ADORNOS.sub("", C._limpiar_basico(texto or "")).lower()
    if {c for c in crudo if C.EMOJI.match(c)} & (_NEGATIVOS | _PENA):
        return None
    crudo = C.EMOJI.sub(" ", crudo).strip()
    t = L.plano(crudo)
    if len(t) > MAX_SUELTO or len(t.split()) > MAX_SUELTO_PALABRAS or re.search(r"\d|@|https?|www\.|:\(|</3", t):
        return None
    lang = _idioma(crudo, t)
    if not lang:
        return None
    pregunta = "?" in crudo or "¿" in crudo
    if re.search(r"\b(ai|ia|bot|robot|artificial|generated|generad[oa]|chatgpt)\b", t):   # never dodged: she says yes, or nothing
        return ("ia", lang) if pregunta else None
    return ("ask" if pregunta else "open"), lang


# roofs, bridges, leaving, becoming a star, waiting on the moon, saying goodbye with the sky: nothing at all, whether a bank line or
# the writer would have answered (the three 22 Dec reviews)
_CIELO = r"(the |la |las |el )?(moons?|stars?|sky|heavens?|luna|estrellas?|cielo)"
_CALLAR = re.compile("|".join((
    r"\b(roofs?|rooftops?|ledge|techos?|azoteas?|terrazas?|tejados?|cornisa|balcon(es|y)?|bridge|puente)\b",
    r"\bme voy\b",
    r"\b(go|going|gone|fly|flying) (away |up )?to the (moon|sky|stars)\b",
    r"\b(wait for me|esperame|esperenme|espera por mi)\b",
    r"\b(up here|(aqui|aca) arriba|desde (lo alto|arriba))\b",
    r"\b(ill|i will|im going to|i am going to|im gonna|i am gonna|gonna|going to) be (a |one of the |another )?(stars?|angel)\b",
    r"\b(sere|voy a ser) (una |otra |un )?(estrella|angel)\b",
    r"\b(see|meet|join|find) (you|u|me|us)\b.{0,15}\b(on|in|at|among) (the )?(moon|stars|sky)\b",
    r"\bnos vemos\b.{0,15}\b(luna|estrellas|cielo)\b",
    r"\b(join|joining) (the )?(moon|stars|sky)\b",
    r"\b(me|i) and the (moon|stars)\b|\bthe (moon|stars) and (me|i)\b|\b(la luna y yo|yo y la luna)\b",
    r"\b(im|i am|ill be|i will be)\b.{0,12}\b(on|in|among) the (moon|stars|sky)\b",
    r"\b(estare|voy a estar|me veras)\b.{0,20}\ben (la luna|las estrellas|el cielo)\b",
    # leaving or farewell words
    r"\b(going now|leaving now|gotta go now|i have to go now|time for me to go|me tengo que ir|me despido)\b",
    r"\b(see (you|u|ya)|bye|goodbye|good ?night|farewell|adios|chao|chau|ciao|buenas noches|hasta (luego|pronto|siempre))\b.*\b(moons?|stars?|sky|luna|estrellas?|cielo)\b",
    r"\b(moons?|stars?|sky|luna|estrellas?|cielo)\b.*\b(see (you|u|ya)|bye|goodbye|farewell|adios|chao|chau|ciao)\b",
    r"\b(later|laters) " + _CIELO + r"\b",
    r"\b(be|being|sleep|sleeping|stay|staying|rest|resting|live|living|go|going|fly|flying|dance|dancing) (forever )?(with|among) " + _CIELO + r"\b",
    r"\b(alla voy|ahi voy|ya voy|alla vamos|voy)( (a|al|para|hacia|con))? " + _CIELO + r"\b",
    r"\b(here i come|im coming|i am coming|coming to you|take me|llevame)\b( (to|with|a|al|con|para))? " + _CIELO + r"\b",
    r"\b" + _CIELO + r" (here i come|im coming)\b",
    r"\b(moons?|stars|sky) (is |are )?(calling|waiting for) me\b|\bme (llama|espera|llaman|esperan) (la luna|las estrellas|el cielo)\b"
    r"|\b(la luna|las estrellas|el cielo) me (llama|espera|llaman|esperan)\b",
    r"\b(tonight|esta noche|hoy|manana)\b.{0,15}\b(i am|im|i become|i turn into|soy|sere|me vuelvo|me convierto en) (a |an |una |un |otra )?(star|angel|estrella)\b",
    r"\b(i am|im|soy|sere) (a |an |una |un |otra )?(star|angel|estrella) (tonight|esta noche)\b")))
# "soon" beside the sky is a farewell too, unless it is plainly about the sky itself ("full moon soon") and not about the writer
_PRONTO = re.compile("|".join((
    r"\bsoon\b.{0,40}\b(a star|stars?|moon|the sky)\b|\b(a star|the stars|the moon|the sky)\b.{0,20}\bsoon\b",
    r"\bpronto\b.{0,40}\b(estrellas?|luna|cielo)\b|\b(estrellas?|la luna|el cielo)\b.{0,20}\bpronto\b")))
_ASTRO = re.compile(r"\b(full|new|blood|harvest|super|half|crescent) ?moon\b|\bluna (llena|nueva|creciente|menguante)\b|"
                    r"\b(eclipse|retrograde|retrogrado|horoscope|horoscopo|zodiac|zodiaco)\b")
_YO = re.compile(r"\b(i|ill|im|me|yo|voy|estare|sere|estoy|soy|gonna)\b")
_LUNAS, _ESTRELLAS = "\U0001F319\U0001F311\U0001F315\U0001F31A\U0001F31B\U0001F31C\U0001F31D", "\u2b50\U0001F31F\U0001F320\U0001F30C"


def callar(texto):
    t = "".join(" moon " if c in _LUNAS else " star " if c in _ESTRELLAS else c for c in texto or "")
    t = " ".join(re.sub(r"[^\w]+", " ", L.plano(t).replace("'", "")).split())   # "see you, moon" reads as "see you moon"
    if _CALLAR.search(t):
        return True
    return bool(_PRONTO.search(t)) and not (_ASTRO.search(t) and not _YO.search(t))


def colocar(texto, categoria="general", amplio=False):
    """(type, language), else None. amplio: a harmless comment no rule understands may be "open" or "ask" (comments only)."""
    if callar(texto):
        return None
    return _entero(texto, categoria) or (_suelto(texto, categoria) if amplio else None)


def donde(banco, texto, categoria, amplio=False, caption="", media_id=""):
    """colocar() for one post: the catch-all needs a post whose caption is known and whose bank entry allows it."""
    hallado = colocar(texto, categoria, amplio)
    if hallado and hallado[0] in SUELTOS and (not caption or (banco.post(caption, media_id) or {}).get("sin_comodin")):
        return None
    return hallado


def _entero(texto, categoria="general"):
    """(type, language) when the WHOLE comment is understood. `categoria` is what reglas.json said: only CATEGORIAS may be answered."""
    if categoria not in CATEGORIAS or cuidado(texto):
        return None
    t = L.plano(C._limpiar_basico(texto or ""))
    emojis = {c for c in _ADORNOS.sub("", t) if C.EMOJI.match(c)}
    if emojis & _NEGATIVOS:
        return None
    resto = _ADORNOS.sub("", C.EMOJI.sub(" ", t))
    segmentos = [s for s in re.split(r"[.!?¡¿…,;:\n]+", resto) if s.strip()]
    if not segmentos:
        return ("emoji", "en") if emojis and emojis <= _POSITIVOS else None
    hallados = [_un_segmento(s) for s in segmentos]
    if None in hallados:
        return None
    hallados = [h for h in hallados if h[0]]
    if not hallados:                 # "omg" and a heart
        return ("emoji", "en") if emojis and emojis <= _POSITIVOS else None
    tipo, lang = min(hallados, key=lambda h: PESO.index(h[0]))
    if categoria in ("ia", "ia_voz") and tipo != "ia":
        return None
    return tipo, lang


# ---------- composing ----------

def cargar(carpeta=None):
    return L.cargar("cella", carpeta)


def redactar(banco, tipo, lang, *, comentario, usuario, cuenta, historial, valido, franja, semilla, caption="", media_id="", primera=False):
    """(body with the name, template) or None. valido(body) is cella.py's output control (with the signature)."""
    try:
        quien = L.nombre(usuario)
        rnd = L.dado(f"{semilla}:{len(historial.filas)}")

        def llenar(plantilla):
            return plantilla.replace("{nombre}", quien)

        def ok(linea):
            return "{" not in linea and not V.vetado(linea, "cella") and valido(linea)

        if historial.de_cuenta(cuenta):
            aperturas = banco.parte(lang, "apertura", "vuelve_nombre" if quien else "vuelve")
        else:
            aperturas = banco.parte(lang, "apertura", "nombre" if quien else "base")
        entrada = banco.post(caption, media_id)
        niveles = []
        if tipo in ("praise", "greeting", "emoji", "thanks"):
            niveles.append([x for tid in L.temas(comentario)[:2] for x in banco.parte(lang, "tema", tid)])
        claves = [tipo] + (["*"] if tipo in ("praise", "emoji", "greeting") else [])
        if tipo != "ia":
            niveles.append(banco.lineas_post(entrada, lang, *claves))
        if tipo == "open":   # the post's own answer lines first, then a word about what they named
            niveles.append([x for tid in L.temas(comentario)[:2] for x in banco.parte(lang, "tema", tid)])
        niveles.append(banco.parte(lang, "medio", tipo))
        niveles = [n for n in niveles if n]
        con_cierre = tipo in ("thanks", "praise", "first", "emoji", "greeting", "part2")
        colas = banco.parte(lang, "primera") if primera and tipo != "ia" else [""]
        if primera:
            aperturas, con_cierre = [""], False
        if not niveles:
            return None
        return L.componer(niveles, aperturas, lambda m: ([""] * 2 + banco.parte(lang, "franja", franja)) if con_cierre else [""],
                          lambda m: colas, llenar, ok, historial, cuenta, rnd)
    except (KeyError, TypeError, AttributeError, ValueError, re.error) as e:   # a broken batch never stops the run
        print(f"banco de lotes: no se pudo componer ({type(e).__name__})")
        return None
