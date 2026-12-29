"""voz.py: how Sara says it (N, 29 Dec 2026: "She should answer a lot with questions ... inviting ... nurturing ... Yet superficial").

amplio.py decides whether she answers and to what; this puts the line together from text written ahead of time, no model. A line of
the bank (banco_sara.py) and, most times, ONE light question from voz.json; an everyday topic has whole lines of its own. In public
about one in four asks everybody. The last answer of the day to a person says goodbye and asks nothing, so nobody waits for an answer
that will not come. Since 16:00Z that day ("more playful and asking and wondering about people and their interests and what they said"):
when they name something of theirs she picks up that very thing (eco), and now and then she guesses something about them. Never two questions in one line, never the same question twice to one person.
"""
import re

import amplio as A
import banco_sara as BS
import debate as DB
import responder as R

L, V = BS.L, A.LINEAS
UNA_SOLA = 0.08     # of the answers: a line of the bank and its wink to her bio, no question
UNA_A_TODOS = 0.25   # of the public ones: the question is for everybody
# what these say stays said on the last answer too: the answer itself, without the question
FIRMES = ("real_ai", "boundary", "money_or_gifts", "meet_or_contact", "bad_day", "link_ask", "ask_needs", "compute")
A_SOLAS = FIRMES + ("night", "sigue", "fallo", "mencion")   # nothing to ask everybody about
_YA_PIDE = re.compile(r"\?|\b(cont[aá](me)?|solt[aá]|explic[aá]me|ampliame|tell me|go on|spill|explain|catch me up|pon[eé]te al d[ií]a|continue|segu[ií])\b", re.I)
MAX_LINEA = 230


class _SinCola:
    """The bank without its last part: the question takes the place of the wink to her bio, except where the bio is the answer."""

    def __init__(self, banco, cat):
        self._banco, self._cat = banco, cat

    def __getattr__(self, nombre):
        return getattr(self._banco, nombre)

    def parte(self, lang, grupo, *claves):
        if grupo == "guino" or (grupo == "bio" and self._cat not in BS.BIO_SIEMPRE):
            return [BS.GUINO]
        if grupo == "pregunta":
            return [""]
        return self._banco.parte(lang, grupo, *claves)


def _clave(t):
    """A question without marks nor its first "y"/"and": "¿y cómo va tu día?" and "¿cómo va tu día?" are the same one."""
    t = re.sub(r"[^\w]+", " ", L.plano(t)).strip()
    return re.sub(r"^(y|and) ", "", t)


# words that say nothing about what a question is about
_HUECAS = frozenset("""que cual cuales como con sin para por los las del una uno unos mas muy vos sos tus hoy dia esta este eso esa esos cuando donde mismo ahora toca the and are you your for with what which how was this that
    these those any one more most today now did does have has got been going plan day plans quien ustedes everyone else rest ultimo last primero first lado algo something algun va tal""".split())
_DE_LA_FOTO = re.compile(r"\b(esta foto|la anterior|con esto|para la pr[oó]xima|qued[oó] de segunda|this photo|the last one|with this one|the next one|came second|por la luz|for the light)\b", re.I)


def _temas_de(t):
    """The words that make a question what it is: {"salsa", "reggaeton"}."""
    return frozenset(x for x in _clave(t).split() if len(x) > 2 and x not in _HUECAS)


def _pide(linea):
    """The question of a line, or the whole line."""
    if "?" not in linea:
        return linea
    antes = linea[:linea.rindex("?")]
    return antes[antes.rindex("¿"):] if "¿" in antes else re.split(r"[.!…]\s|[😌😉🤍]\s?", antes)[-1]


def _usada(linea, dichas):
    k = _clave(linea)
    return any(k in _clave(d) for d in dichas)


def _repite(linea, dichas, texto):
    """Already asked to this person in other words, or already answered by what they just wrote ("salsa siempre" -> "¿salsa o reggaetón?")."""
    mio = _temas_de(_pide(linea))
    if not mio or "?" not in linea:
        return False
    suyo = {x.rstrip("s") for x in _temas_de(texto)}
    if any(x.rstrip("s") in suyo for x in mio):
        return True
    return any("?" in d and (len(mio & _temas_de(_pide(d))) >= min(2, len(mio))) for d in dichas)


def _elige(lineas, rnd, dichas, recientes=(), texto="", publico=True):
    """One not yet said to this person, and if possible not among the last ones said to anybody."""
    libres = [x for x in lineas if not _usada(x, dichas) and not _repite(x, dichas, texto) and (publico or not _DE_LA_FOTO.search(x))]
    hablado = {y.rstrip("s") for d in dichas for y in _temas_de(d)}   # "a dog person, I could tell" -> not "dogs or cats?" next
    libres = [x for x in libres if not {y.rstrip("s") for y in _temas_de(_pide(x))} & hablado] or libres
    frescas = [x for x in libres if not _usada(x, recientes)]
    return rnd.choice(frescas or libres) if libres else ""


def _pregunta(cat, lang, rnd, dichas, recientes, texto, publico):
    return (_elige(V["preguntas"].get(cat, {}).get(lang, []), rnd, dichas, recientes, texto, publico)
            or _elige(V["preguntas"]["*"][lang], rnd, dichas, recientes, texto, publico))


def _eco(tema, lang, texto):
    """Whole lines about the very thing they named inside a topic ("salsa", "pizza", a dog)."""
    t = L.plano(texto)
    for rx, ficha in A._PROPIOS:
        t = rx.sub(ficha, t)
    return [x for e in V["eco"] if e["tema"] == tema and re.search(r"\b(?:" + "|".join(e["palabras"]) + r")\b", t) for x in e[lang]]


def _partes(linea):
    """(what she says, what she asks) of a whole topic line."""
    dice, _, pide = linea.rpartition(". ")
    return dice + ".", pide


def componer(banco, cat, lang, *, texto, cuenta, historial, control, ahora, semilla, usuario="", mostrado="", caption="", media_id="", publico=False,
             ultima=False, evitar=()):
    """The line, or "" (nothing fit to say). cuenta: who it goes to, for the no-repeat rules. ultima: the last answer of the day to them.
    evitar: lines already under this post."""
    evitar = {L.plano(x) for x in evitar}
    dichas = historial.de_cuenta(cuenta)
    recientes = historial.ultimas(8)
    if cat == "mencion":
        lang = R.lang_of(caption) if caption else "es"
    if lang not in ("es", "en") and (cat.startswith("tema:") or cat in ("sigue", "fallo", "mencion", "privado")):
        lang = "en"
    for i in range(30):
        rnd = L.dado(f"{semilla}:voz:{i}")
        linea = _una(banco, cat, lang, rnd, dichas, recientes, publico, ultima, control=control, texto=texto, cuenta=cuenta, historial=historial,
                     ahora=ahora, semilla=f"{semilla}:{i}" if i else semilla, usuario=usuario, mostrado=mostrado, caption=caption, media_id=media_id)
        if (linea and len(linea) <= MAX_LINEA and linea.count("?") <= 1 and not (ultima and "?" in linea) and L.plano(linea) not in evitar
                and not any(L.plano(linea) == d for d in dichas) and control(linea, "boundary" if cat == "privado" else cat) and not BS.V.vetado(linea, "sara", cat)):
            return linea
    return ""


def _una(banco, cat, lang, rnd, dichas, recientes, publico, ultima, *, control, texto, cuenta, historial, ahora, semilla, usuario, mostrado, caption, media_id):
    if cat == "privado":
        return _elige(V["privado"][lang], rnd, dichas).replace("{e}", rnd.choice(R.E_EN if lang == "en" else R.E_ES))
    guino = "" if cat in BS.SIN_GUINO else BS.GUINO

    def del_banco(con_cola):
        origen = banco if con_cola or banco is None else _SinCola(banco, cat)
        if banco is None:   # no batch bank: a whole line of replies.json, which often asks something already
            linea = R.pick(cat, lang, seed=semilla, ahora=ahora)
            return linea if control(linea, cat) or not guino else f"{linea} {guino}"
        hecho = BS.redactar(origen, cat, lang, texto=texto, cuenta=cuenta, historial=historial, control=control, ahora=ahora, semilla=semilla,
                            usuario=usuario, mostrado=mostrado, caption=caption, media_id=media_id)
        return hecho[0] if hecho else ""

    if cat in DB.CATEGORIAS and not ultima:   # the debate has its own lines, and they already ask
        return del_banco(True)
    if lang not in ("es", "en"):   # lines of the bank in other languages go out as written
        return del_banco(True)
    if ultima:
        if cat in FIRMES:
            linea = del_banco(True)
            return "" if _YA_PIDE.search(linea) else linea
        return f"{_elige(V['cierre'][lang], rnd, dichas) or rnd.choice(V['cierre'][lang])} {BS.GUINO}"
    a_todos = publico and cat not in A_SOLAS and rnd.random() < UNA_A_TODOS
    if cat.startswith("tema:"):
        tema = V["temas"][cat[5:]]
        linea = (_elige(_eco(cat[5:], lang, texto), rnd, dichas, recientes, texto, publico)   # first what they said, then the topic
                 or _elige(tema[lang], rnd, dichas, recientes, texto, publico))
        if not linea:   # nothing left to ask this person about it: something light, and another question
            return L.unir(_elige(V["sigue"][lang], rnd, dichas) or rnd.choice(V["sigue"][lang]), _pregunta("*", lang, rnd, dichas, recientes, texto, publico), guino)
        dice, pide = _partes(linea)
        if a_todos:
            pide = _elige(tema["otros"][lang], rnd, dichas, recientes) or pide
        return L.unir(dice, pide, guino)
    if cat == "mencion":
        return L.unir(_elige(V["mencion"][lang], rnd, dichas, recientes), guino)
    if cat in ("sigue", "fallo"):
        return L.unir(_elige(V[cat][lang], rnd, dichas) or rnd.choice(V[cat][lang]), _pregunta("*", lang, rnd, dichas, recientes, texto, publico), guino)
    if not a_todos and rnd.random() < UNA_SOLA:
        return del_banco(True)
    dice = del_banco(False)
    if not dice or _YA_PIDE.search(dice):
        return "" if dice and "?" in dice and _usada(re.split(r"[.,!:] ", dice)[-1], dichas) else dice
    pide = _elige(V["otros"][lang], rnd, dichas, recientes) if a_todos else _pregunta(cat, lang, rnd, dichas, recientes, texto, publico)
    return L.unir(dice.removesuffix(BS.GUINO).strip(), pide, guino)
