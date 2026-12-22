"""debate.py: replies to comments on the debate posts about men and women (22 Dec), and the light private-message invite.

This widens seguro.py's narrow gate, for COMMENTS only, and only after the gate has had its say: risk is still escalated first, and
whatever matches nothing here is still silence. modo_debate.txt: "enviar" is on, anything else is off (both the debate replies and
the invite), with no other effect. Tests: prueba_debate.py.

A debate comment is Spanish or English with at least one clear cue, short, and free of anything heavy, hateful, childish or about
her being AI. Five kinds: agree, disagree ("not all men"), women do it too, a light story of their own, asks her opinion. A missed
comment costs a reply; a wrong one can hurt somebody, so when in doubt the answer is None.
"""
import json
import os
import re
import unicodedata
import zlib

import banco_sara as BS
import responder as R

L = BS.L
AQUI = os.path.dirname(os.path.abspath(__file__))
MODO = os.path.join(AQUI, "modo_debate.txt")
with open(os.path.join(AQUI, "debate.json"), encoding="utf-8") as _f:
    LINEAS = json.load(_f)
CATEGORIAS = tuple(LINEAS["categories"])
# the lines join the bank the runner already reads, and none of these kinds may point at the link
R.BANK["categories"].update(LINEAS["categories"])
R.SIN_BIO = R.SIN_BIO | frozenset(CATEGORIAS)

MAX_LARGO = 350   # longer than this is somebody's own essay: no ready-made line


def activo():
    try:
        with open(MODO, encoding="utf-8") as f:
            return f.read().strip().lower() == "enviar"
    except OSError:
        return False


def _set(bloque):
    return frozenset(x.strip() for x in bloque.split("|") if x.strip())


def _llano(texto):
    """Lowercase, no accents or apostrophes, punctuation and drawings as spaces."""
    t = L.plano(texto or "").replace("'", "").replace("’", "")
    t = re.sub(r"(.)\1{2,}", r"\1", t)
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9ñ]+", " ", t)).strip()


# ---------- short comments: the whole message ----------
CORTOS = {
    ("debate_agree", "es"): _set("""totalmente|totalmente de acuerdo|de acuerdo|estoy de acuerdo|asi es|tal cual|muy cierto|es verdad|que verdad|la verdad|
        verdad|cierto|exacto|exactamente|concuerdo|toda la razon|tenes razon|tienes razon|literalmente"""),
    ("debate_agree", "en"): _set("""true|so true|very true|thats true|thats so true|facts|big facts|agreed|i agree|totally agree|agree|exactly|this|so real|
        say it louder|louder|preach|youre right|you are right|so right|well said|truth|for real"""),
    ("debate_disagree", "es"): _set("""no todos|no todas|no todos los hombres|no todos somos asi|no estoy de acuerdo|falso|eso no es verdad|eso no es cierto|
        eso es mentira|no es cierto|no es verdad|nada que ver|no generalices"""),
    ("debate_disagree", "en"): _set("""not all men|not all of us|not all guys|not every man|not true|thats not true|thats so not true|false|i disagree|disagree|
        wrong|youre wrong|stop generalizing|not all of us are like that|not all men are like that"""),
    ("debate_women_too", "es"): _set("""las mujeres tambien|ellas tambien|y las mujeres|igual las mujeres|las mujeres igual|de parte y parte|las mujeres peor"""),
    ("debate_women_too", "en"): _set("""women too|women do it too|girls do it too|women do that too|women also|what about women|what about the women|
        and women|and the women|same with women|goes both ways|it goes both ways|works both ways|women are worse"""),
    ("debate_ask", "es"): _set("""que opinas|que opinas vos|vos que opinas|vos que pensas|que pensas|que piensas|tu que opinas|tu que piensas|tu que crees|
        vos que crees|vos que decis|y vos que decis|estas de acuerdo|cual es tu opinion|que opinas tu"""),
    ("debate_ask", "en"): _set("""what do you think|what do you think about it|what do you think about this|your thoughts|thoughts|whats your opinion|
        whats your take|do you agree|what about you what do you think"""),
}
_CORTOS = {frase: clave for clave, frases in CORTOS.items() for frase in frases}

# ---------- language: only Spanish and English, and only when it is plain ----------
_ES = _set("""que|los|las|el|de|es|son|y|pero|tambien|todos|todas|hombres|mujeres|mi|le|se|con|por|para|asi|siempre|nunca|vos|tu|eso|esa|lo|un|una|
    ellos|ellas|cierto|verdad|muy|igual|mismo|opinas|crees|piensas|pensas|hombre|mujer|novio|esposo|marido|estoy|acuerdo|somos|como|cuando|mas|esta""")
_EN = _set("""the|and|is|are|of|to|my|you|that|not|all|men|women|they|it|do|does|what|think|your|so|true|too|also|but|he|she|his|her|agree|always|
    never|guys|same|just|with|for|about|thats|dont|i|we|when|like|why|how|this|be|have|has""")
_OTRO = _set("""nao|voce|eu|uma|mulher|mulheres|homem|homens|sao|tambem|isso|meu|minha|ela|ele|elas|eles|muito|concordo|che|sono|uomini|donne|gli|
    anche|questo|tutti|della|les|je|hommes|femmes|tous|aussi|vrai|nicht|manner|frauen|auch|und|ich""")


def lengua(texto):
    """"es", "en" or None."""
    t = _llano(texto)
    if t in _CORTOS:
        return _CORTOS[t][1]
    w = t.split()
    if any(x in _OTRO for x in w):
        return None
    es, en = sum(x in _ES for x in w), sum(x in _EN for x in w)
    if es >= 2 and en == 0:
        return "es"
    if en >= 2 and es == 0:
        return "en"
    return None


# ---------- what keeps a comment out (silence; risk is seguro.py's and goes first) ----------
_PESADO = (r"\b(cry\w*|cried|llor\w+|sad|sadness|triste\w*|hurt\w*|dolor|duele\w*|dolio|pain\w*|suffer\w*|sufr\w+|alone|lonely|sola|solo me|miedo|"
           r"scared|afraid|fear\w*|cheat\w*|infiel\w*|infidelidad|engan\w+|cuernos|left me(?! on)|me dejo(?! en visto)|broke up|me termino|divorc\w*|"
           r"died|dead|death|dying|muri\w+|muert\w+|kill\w*|mata\w*|matan|manipul\w+|controll\w+|controla\w*|threat\w*|force\w*|obliga\w*|"
           r"pregnan\w+|embaraz\w+|abort\w*|child\w*|kids?|hij[oa]s?|baby|bebe|sex\w*|sexo|cama|bed|virgin\w*|nudes?|god|dios|church|iglesia|"
           r"feminis\w+|machis\w+|gay\w*|lesb\w+|trans|black|white|muslim\w*|jew\w*|trump|petro|election\w*|eleccion\w*)\b")
_ODIO = (r"\b(stupid|idiot\w*|dumb\w*|morons?|pathetic|losers?|shut up|callate|estupid\w+|imbecil\w*|pendej\w+|malparid\w+|gonorrea|hijuep\w+|hp|"
         r"mierda|shit\w*|fuck\w*|wtf|stfu|asshole\w*|cunts?|pigs?|cerd[oa]s?|scum|zorras?|golfas?|vagabund\w+|desgraciad\w+|gold ?diggers?|"
         r"interesadas?|hypergam\w+|hipergam\w+|in the kitchen|a la cocina|obey|obedec\w+|sumisas?|body count|used up|females?|feminazi\w*|simps?|"
         r"incels?|red ?pill|alpha|odio|scam\w*|estafa\w*|crypto\w*|forex|asco|asquer\w+|no me gusta|hate (all )?(men|women|you)|se lo merecen|"
         r"deserve (it|what))\b")
_JOVEN = (r"\b(school|homework|teacher|class|classes|classmate\w*|exam\w*|prom|recess|allowance|curfew|teen\w*|crush|mom|mum|mommy|dad|daddy|parents|"
          r"mama|papa|mis padres|colegio|cole|escuela|clases?|tareas?|profe\w*|recreo|mesada|anos|years old|grade|grado|curso|my age|mi edad|"
          r"when i grow|cuando sea grande)\b")
_DE_ELLA = r"\b(ai|ia|bot|robot|fake|falsa|virtual|cgi|generated|generada|chatgpt)\b"
_GESTOS_NO = frozenset("😢💔😔😞🥀🖕🤮🤢💩🤡🍆🍑💦👅🔪🔫🩸💊⚰🪦😡🤬😠👿😰😨😟")

# ---------- the cues ----------
_GENERO = r"\b(men|man|guys?|hombres?|manes|tipos?|women|woman|mujeres|mujer|viejas)\b"
_PAREJA = r"\b(dating|relationships?|couples?|parejas?|novios?|ex)\b"
_NO_DE_ACUERDO = (r"\bnot all (men|guys|of us|of them|women)\b|\bnot every (man|guy|woman)\b|\bno (todos|todas) (los |las )?(hombres|mujeres|somos|son)\b|"
                  r"\bnot true\b|\bthats not (true|fair|right)\b|\bi (dont|do not) agree\b|\bi disagree\b|\bno estoy de acuerdo\b|"
                  r"\beso no es (verdad|cierto|asi)\b|\b(stop|youre|you are) generaliz\w+|\bno generalices\b|\bestas (generalizando|equivocad[oa])\b")
_ELLAS_TAMBIEN = (r"\b(women|girls) (also )?(do|does|did) (it|that|this|the same)\b|\b(women|girls) (are|can be) (just as \w+|the same|worse|also)\b|"
                  r"\bwomen (do|are|lie|ghost)\b.{0,20}\b(too|also|as well)\b|\bwhat about (the )?women\b|\b(same|goes) (for|with) women\b|"
                  r"\b(las mujeres|ellas|nosotras) (tambien|hacen lo mismo|son (igual|iguales|peor|peores))\b|\btambien (hay )?mujeres\b|"
                  r"^(ah |ay |pero |ok )?y (que hay de )?las mujeres\b")
_PREGUNTA = (r"\b(what do you think|your (thoughts|opinion|take)|do you (think|agree|believe)|que opinas|que pensas|que piensas|"
             r"(vos|tu) que (opinas|pensas|piensas|crees|decis)|crees que|te parece que)\b")
_ALGUIEN = r"\b(my (ex|boyfriend|bf|husband|partner|man)|mi (ex|novio|esposo|marido|pareja)|(a|this) guy (i|who)|un (man|tipo) (que )?me)\b"
_LIVIANO = (r"\b(ghost(ed|s)?|left me on (read|seen)|on read|on seen|texts? back|texted( me)? back|never repl\w+|repl(y|ies|ied)|dishes|laundry|cook\w*|"
            r"clean\w*|birthday|anniversary|forgot|forgets|flowers|gifts?|split the bill|the bill|paid|football|soccer|video ?games|playstation|snor\w+|"
            r"remote|directions|im fine|en visto|no (me )?(contesta\w*|responde\w*)|platos|lava\w*|cocina\w*|cumpleanos|aniversario|olvid\w+|flores|"
            r"regalos?|la cuenta|futbol|el partido|videojuego\w*|ronca\w*|control remoto|estoy bien)\b")
_ELLOS = r"(men|guys|hombres|manes|tipos)"
_A_FAVOR = (r"\b" + _ELLOS + r"\b.{0,40}\b(always|never|siempre|nunca|really do|literally)\b|"
            r"\b(always|never|siempre|nunca)\b.{0,25}\b" + _ELLOS + r"\b|"
            r"\b" + _ELLOS + r" (are|be) (like that|all the same|so (dramatic|predictable|confusing)|the worst|trash)\b|"
            r"\b(hombres|manes|tipos)\b.{0,15}\bson (asi|iguales|todos iguales|lo peor|unos perros|muy (dramaticos|predecibles))\b|"
            r"\b(men|guys) are (so |really |very |such )?(dramatic|predictable|confusing|insecure|immature|childish|stubborn|proud)\b|"
            r"\b(hombres|manes|tipos) (son )?(muy |tan |re )?(inmaduros|inseguros|orgullosos|predecibles|dramaticos)\b|"
            r"\btodos (son|los hombres son) iguales\b|"
            r"^(so true|facts|true|agreed|exactly|totalmente|tal cual|asi es|literal)\b.{0,60}\b" + _ELLOS + r"\b")
_DEFIENDE = r"\b(we men|us men|nosotros|right|better|superior|razon|mejores|mejor|women|woman|mujeres|mujer)\b"


def clasificar(texto, usuario=""):
    """One of CATEGORIAS, or None. Call it only for a comment that seguro.py found neither risky nor on its closed lists."""
    crudo = (texto or "").strip()
    if not crudo or len(crudo) > MAX_LARGO or BS.usuario_joven(usuario) or parece_menor(usuario):
        return None
    if re.search(r"https?://|www\.|[@#\d]|\.com\b", crudo) or any(c in _GESTOS_NO for c in crudo):
        return None
    if any(c.isalpha() and not unicodedata.name(c, "").startswith("LATIN") for c in crudo):
        return None
    t = _llano(crudo)
    if not t or lengua(crudo) is None:
        return None
    bajo = R.norm(crudo).lower()
    if any(k in bajo for k in R.BANK["skip"]["links"]) or any(re.search(rx, bajo) for rx in R.BANK["skip"]["insults"]):
        return None
    if re.search(_PESADO, t) or re.search(_ODIO, t) or re.search(_JOVEN, t) or re.search(_DE_ELLA, t):
        return None
    if t in _CORTOS:
        return _CORTOS[t][0]
    sin_nombre = re.sub(r"^sara | sara$", "", t)
    if sin_nombre in _CORTOS:
        return _CORTOS[sin_nombre][0]
    genero = re.search(_GENERO, t)
    if re.search(_NO_DE_ACUERDO, t) and (genero or len(t.split()) <= 6):
        return "debate_disagree"
    if re.search(_ELLAS_TAMBIEN, t):
        return "debate_women_too"
    if re.search(_PREGUNTA, t):
        return "debate_ask" if genero or re.search(_PAREJA, t) else None
    if re.search(_ALGUIEN, t):
        return "debate_story" if re.search(_LIVIANO, t) else None
    if re.search(_A_FAVOR, t) and not re.search(_DEFIENDE, t) and not re.search(r"\b(not|no|dont)\b", t):
        return "debate_agree"
    return None


# ---------- the private-message invite ----------
INVITA = tuple(LINEAS["privado"])   # friendly or curious kinds only: never flirty, never the other debate kinds
UNA_DE = 4                          # about 1 reply in 4 of those kinds
_YA_INVITADO = r"\b(privado|private|inbox)\b"
_NOMBRE_JOVEN = (r"teen|kid|school|skool|colegi|escuela|bachiller|class ?of|promo ?2|"
                 r"(?<![a-z])(baby ?girl|baby ?boy|ni[nñ][ao]|nena|nene)|(?<!\d)(2k(0\d|1\d)|20(0[7-9]|1\d))(?!\d)|"
                 r"(?<!\d)1[0-7] ?(yo|yrs?|y/o|anos|años)(?![a-z])|[._-]1[0-7](?![\d])$")


def parece_menor(*nombres):
    """A username or display name that could belong to someone under 18. Age cannot be checked: this only removes the signs."""
    return any(re.search(_NOMBRE_JOVEN, (n or "").lower()) for n in nombres)


def invitar(cat, lang, semilla, *, cuenta, historial, control, usuario="", mostrado="", texto="", ahora=None):
    """The invite line that replaces this reply, or "". One per account, about one in UNA_DE replies of the friendly kinds, never to
    anyone with a sign of being under 18. The caller only gets here for a comment it was going to answer anyway."""
    if not activo() or cat not in INVITA or lang not in ("es", "en"):
        return ""
    if parece_menor(usuario, mostrado) or BS.usuario_joven(usuario) or BS.posible_menor(texto) or re.search(_JOVEN, _llano(texto)):
        return ""
    if any(re.search(_YA_INVITADO, t) for t in historial.de_cuenta(cuenta)):
        return ""
    n = zlib.crc32(str(semilla).encode())
    if n % UNA_DE:
        return ""
    lineas = LINEAS["privado"][cat][lang]
    vistas = historial.ultimas()
    lugar = R.CAL["lugares"][R.tramo(ahora)["lugar"]]
    for i in range(len(lineas)):
        linea = lineas[(n // UNA_DE + i) % len(lineas)]
        linea = linea.replace("{e}", (R.E_EN if lang == "en" else R.E_ES)[n % len(R.E_ES)]).replace("{donde}", lugar.get(lang, lugar["en"]))
        if not linea.endswith(BS.GUINO) and cat not in CATEGORIAS:
            continue
        if not historial.igual(linea, vistas) and control(linea, cat):
            return linea
    return ""
