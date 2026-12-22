#!/usr/bin/env python3
"""banco_sara.py: Sara's replies composed from the batch banks (motor/lotes/, see its LEEME.md). No model.

responder.py still decides whether she answers at all and what kind of message it is. This picks the words, short and flirty (N,
22-dec-2026: "shorter but also always the go to the link wink"): maybe an opener (by name, returning, playful), one middle (about a
topic they named, else about the post, else general) and a wink. About 3 in 5 replies name the link in her bio inside that wink;
the rest only wink. A bad day and a boundary get no wink and no link. When the bank has nothing fit, the line comes from
replies.json as before. It is also stricter than responder.py about who may be a minor, because these lines tease more.
"""
import os
import re
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(AQUI, "..", "lotes"))
import lotes as L  # noqa: E402
import responder as R  # noqa: E402
import veto as V  # noqa: E402

FIJAS = ("privado", "privado_ok")   # the Close Friends flow reads her own lines back (_lineas_re): they stay as in replies.json
SUAVES = ("bad_day", "open", "boundary", "money_or_gifts", "meet_or_contact", "real_ai", "ask_needs", "compute", "link_ask")
GUINO = "\U0001F609"                                 # every reply ends with it,
SIN_GUINO = ("bad_day", "boundary")                  # except to someone having a bad day or past a limit
BIO_SIEMPRE = ("link_ask", "ask_needs", "compute")   # the link is the answer there
BIO_DE_CINCO = 3                                     # elsewhere: her bio in about 3 replies of every 5
TODO_POST = ("praise", "flirty", "emoji", "greeting")                       # a post's "*" lines fit these
DEL_POST = TODO_POST + ("vote", "outfit", "whereabouts", "content_ask", "open")   # and these may have lines of their own on a post
CON_TEMA = ("praise", "flirty", "emoji", "greeting")   # elsewhere a topic line would replace the answer to what was said

USUARIO_JOVEN = r"(?<!\d)20(09|1[0-5])(?!\d)"   # a birth year in the username (2009 to 2015): no reply, and no issue either


def cargar(carpeta=None):
    return L.cargar("sara", carpeta)


def toca_bio(historial):
    """True when the next reply should name her bio: fewer than BIO_DE_CINCO of the last four did."""
    return sum(bool(re.search(R.MENCION_BIO, t, re.I)) for t in historial.ultimas(4)) < BIO_DE_CINCO


_CUMPLIDO = (r"(?:(?:pero|ay|uy|wow|que|q|muy|tan|so|very) )*(?:lind[oa]|bonit[oa]|hermos[oa]|precios[oa]|divin[oa]|bell[oa]|espectacular|nice|great|pretty)"
             r"(?: (?:foto|pic|post|video|look))?|(?:you|u) look (?:so |very )?(?:great|good|amazing|beautiful|pretty|lovely|nice)")


def afinar(cat, texto):
    """A plain compliment that responder.py left as unclear ("qué lindo", "nice pic") is answered as praise. Only the kind of line
    changes: whether she answers at all stays with the runner's rules."""
    t = re.sub(r"(.)\1{2,}", r"\1", re.sub(r"\s+", " ", re.sub(r"[^\w\s]|_", " ", L.plano(texto))).strip())
    return "praise" if cat == "open" and re.fullmatch(_CUMPLIDO, t) else cat


_VACIAS = frozenset("para pero como esta este esto muy con sin una unas unos que link bio that this with your have from just what when "
                    "todo toda algo eres sois tiene hoy".split())


_NIEGA = r"\b(no|not|never|nunca|ni|hate|odio|dont|don't|sin)\b"


def habla_del_post(texto, caption):
    """True when an unclear comment reads as an answer to the post: no question, and it names something the caption names."""
    def palabras(t):
        return {w for w in re.findall(r"\w{4,}", L.plano(t)) if w not in _VACIAS}
    return "?" not in (texto or "") and bool(palabras(texto) & palabras(caption))


def posible_menor(texto):
    """Signs that the writer may be under 18, beyond responder's escalate list."""
    return L.posible_menor(R.norm(texto))


def sensible(texto):
    """Anything she must not answer, this message or an earlier one by the same person."""
    return bool((texto or "").strip()) and (R.es_sensible(texto) or posible_menor(texto))


def usuario_joven(usuario):
    return bool(re.search(USUARIO_JOVEN, usuario or ""))


def _de_siempre(cat, lang, semilla, ahora, control, historial, cuenta):
    """A line of replies.json not yet used (today's bank, the last resort)."""
    vistas = historial.ultimas() + historial.de_cuenta(cuenta)
    for i in range(16):
        linea = R.pick(cat, lang, seed=f"{semilla}:{i}" if i else semilla, ahora=ahora)
        if not control(linea, cat):
            continue
        # the AI truth and the Close Friends steps go out even if the words repeat
        if cat == "real_ai" or cat in FIJAS or not historial.igual(linea, vistas):
            guinada = f"{linea} {GUINO}"
            if cat not in FIJAS + SIN_GUINO and not linea.endswith(GUINO) and control(guinada, cat):
                linea = guinada
            return linea, linea, linea
    return None


def redactar(banco, cat, lang, *, texto, cuenta, historial, control, ahora, semilla, usuario="", mostrado="", caption="", media_id=""):
    """(line to send, its template, the line with the name hidden for the public log) or None (nothing fit to say).
    control: responder_sara.control. cuenta: who it goes to, for the no-repeat rule."""
    try:
        return _componer(banco, cat, lang, texto, cuenta, historial, control, ahora, semilla, usuario, mostrado, caption, media_id)
    except (KeyError, TypeError, AttributeError, StopIteration, ValueError, re.error) as e:   # a broken batch never stops the run
        print(f"banco de lotes: no se pudo componer ({type(e).__name__}); va la línea de replies.json")
        return _de_siempre(cat, lang, semilla, ahora, control, historial, cuenta)


def _componer(banco, cat, lang, texto, cuenta, historial, control, ahora, semilla, usuario, mostrado, caption, media_id):
    if cat in FIJAS:
        return _de_siempre(cat, lang, semilla, ahora, control, historial, cuenta)
    rnd = L.dado(f"{semilla}:{len(historial.filas)}")
    tramo = R.tramo(ahora)
    lugar = R.CAL["lugares"][tramo["lugar"]]
    quien = L.nombre(usuario, mostrado)
    huecos = {"{e}": rnd.choice(R.E_EN if lang == "en" else R.E_ES), "{donde}": lugar.get(lang, lugar["en"]),
              "{plan}": tramo["plan"].get(lang, tramo["plan"]["en"])}

    def llenar(plantilla, nom=quien):
        for hueco, valor in dict(huecos, **{"{nombre}": nom}).items():
            plantilla = plantilla.replace(hueco, valor)
        return plantilla

    def valido(linea):
        dibujos = re.findall("[\u2600-\u27bf\U0001F300-\U0001FAFF]", linea)
        return control(linea, cat) and not V.vetado(linea, "sara", cat) and "{" not in linea and len(dibujos) == len(set(dibujos)) <= 3

    otra_escritura = lang not in ("es", "en")
    if otra_escritura or cat == "boundary":
        aperturas = [""]
    elif cat in SUAVES:
        aperturas = banco.parte(lang, "apertura", "suave_nombre" if quien else "suave")
    elif historial.de_cuenta(cuenta):
        aperturas = banco.parte(lang, "apertura", "vuelve_nombre" if quien else "vuelve")
    elif quien:
        aperturas = banco.parte(lang, "apertura", "nombre")
    else:
        aperturas = banco.parte(lang, "apertura", "base") + (banco.parte(lang, "apertura", "jugueton") if L.jugueton(texto) else [])

    if cat.startswith("hilo:"):
        hilo = next(h for h in R.CAL["hilos"] if h["id"] == cat[5:])
        niveles, cierres, colas = [hilo.get(lang, hilo["en"])], (lambda m: [""]), (lambda m: [GUINO])
    else:
        niveles = []
        de_tema = []
        if cat in CON_TEMA or (cat == "open" and "?" not in texto and not re.search(_NIEGA, L.plano(texto))):
            de_tema = [x for tid in L.temas(texto)[:2] for x in banco.parte(lang, "tema", tid)]
        niveles.append(de_tema)
        claves = ([cat] if cat in DEL_POST else []) + (["*"] if cat in TODO_POST else [])
        entrada = banco.post(caption, media_id)
        if cat == "open" and not habla_del_post(texto, caption or (entrada or {}).get("caption", "")):
            claves = []
        del_post = banco.lineas_post(entrada, lang, *claves) if claves else []
        niveles.append(del_post)
        generales = banco.parte(lang, "medio", cat)
        if cat == "greeting":   # some hellos know what time it is where she writes from
            generales += banco.parte(lang, "franja", L.franja(ahora, L.HUSOS.get(tramo["lugar"], R.CAL["zona_horas"])))
        niveles.append(generales)
        niveles = [n for n in niveles if n]
        sobre_algo = del_post + de_tema
        if cat == "praise" and sobre_algo and not otra_escritura:   # a line about the post or a topic still has to answer the compliment
            clave = ("gracias_vuelve" if historial.de_cuenta(cuenta) else "gracias") + ("_nombre" if quien else "")
            gracias, otras = banco.parte(lang, "apertura", clave), aperturas
            aperturas = lambda m: gracias if m in sobre_algo and gracias else otras  # noqa: E731

        def cierres(m):
            return banco.parte(lang, "pregunta", "bad_day") if cat == "bad_day" else [""]

        def colas(m):
            if cat in SIN_GUINO or (cat == "open" and (entrada or {}).get("sin_guino")):
                return [""]
            if otra_escritura:   # those lines name the bio and end with the wink as written
                return [""]
            solo = [GUINO] if cat in SUAVES else (banco.parte(lang, "guino", "*") or [GUINO])
            if re.search(R.MENCION_BIO, m, re.I) or cat in R.SIN_BIO:
                return solo
            if cat in BIO_SIEMPRE or toca_bio(historial):
                return banco.parte(lang, "bio", cat) or banco.parte(lang, "bio", "*")
            return solo

    hecho = L.componer(niveles, aperturas, cierres, colas, llenar, valido, historial, cuenta, rnd) if niveles else None
    if hecho is None:
        return _de_siempre(cat, lang, semilla, ahora, control, historial, cuenta)
    linea, plantilla = hecho
    return linea, plantilla, llenar(plantilla, "<nombre>")
