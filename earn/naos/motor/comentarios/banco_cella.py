#!/usr/bin/env python3
"""banco_cella.py: Cella without a writer. No model reads the comment, so she answers only what a fixed rule places with certainty:
thanks, praise, first, part 2, positive emoji only, a simple question about the post, a greeting, casual tiredness, and whether she
is an AI (she says yes). The WHOLE comment has to be understood; one unknown word and she stays quiet. Anything that could be a
minor, distress, grief or hate gets no reply and goes to N's issue (crisis, abuse, under-18, loneliness and legal already do, in
cella.py, before this). The words come from the batch banks in motor/lotes/cella/ (see lotes/LEEME.md).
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


def colocar(texto, categoria="general"):
    """(type, language) when the rule is sure, else None. `categoria` is what reglas.json said: only CATEGORIAS may be answered."""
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
