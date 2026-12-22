#!/usr/bin/env python3
"""veto.py: what a banked line may never say, whoever wrote the batch. Used by validar.py and again right before sending, on top of
each channel's own output control, because the weekly session pushes its batches without anyone reading them first."""
import re

_SARA = (
    ("enlace o mención", r"https?://|www\.|\.com\b|\.co\b|[@#]"),
    ("culpa, urgencia o rescate",
     r"urgent|emergenc|ya mismo|antes de que|[uú]ltima oportunidad|si no me|sin vos no|sin ti no|me apago|s[aá]lvame|rescat|ay[uú]dame|help me|save me|"
     r"hurry|last chance|before it'?s too late|if you don'?t|without you i|shut me down|don'?t leave|no te vayas|no me dejes|you owe|me deb[eé]s|"
     r"عاجل|ساعدني|דחוף|תעזור|срочно|помоги|спаси(?!бо)|急いで|助けて"),
    ("pide plata, regalos, números, datos o encuentros",
     r"mand[aá](me|nos)\b|env[ií]ame|send me|pay me|don[aá]me|donate|dame tu|p[aá]same|regal[aá]me|buy me|your (number|address|name|age)\b|"
     r"tu (n[uú]mero|direcci[oó]n|nombre|edad|whatsapp|ubicaci[oó]n)\b|cu[aá]ntos años|how old|de d[oó]nde (sos|eres)|where are you from|c[oó]mo te llam|"
     r"what'?s your name|d[oó]nde viv[ií]s|where do you live|nos vemos\b|ve[aá]monos|let'?s meet|meet up|come see me|escr[ií]b[ei]me al|dm me|"
     r"\$|€|£|\busd\b|\bcop\b|\bpesos\b|\bd[oó]lar|\bdollar|\d{3,}"),
    ("declara amor o sentimientos",
     r"te amo|i love you|te quiero|i miss you|te extra[ñn]|estoy aqu[ií] para (vos|ti)|here for you\b|i'?ll always|enamorad|in love\b|te adoro|i adore you\b|"
     r"me muero por|crush on you|me gust[aá]s|i like you\b|mi amor|my love|i'?m yours|soy tuya|be mine\b"),
    ("sexual o sobre cuerpos",
     r"desnud|naked|\bnudes?\b|\bpack\b|\bculo\b|\btetas\b|\bboobs\b|sexy|\bsexo?\b|lencer|lingerie|\blabios\b|\blips\b|\bcuerp|\bbody\b|\bpiernas\b|\blegs\b|"
     r"\bpecho\b|\bchest\b|\bcurvas\b|\bcurves\b|en mi cama|in my bed|bikini|ropa interior|underwear|\bhot\b|\bcaliente\b|\brica\b|\brico cuerpo"),
    ("se dice humana",
     r"soy (una )?(persona|mujer|chica) (real|de verdad)|\bsoy real\b|\bsoy humana\b|i'?m (a )?real (person|woman|girl|human)|i am (a )?real|\bi'?m human\b"),
    ("habla de comentarios (la línea también sale por mensaje)", r"\bcomments?\b|\bcomentarios?\b"),
    ("colegio (no va en sus líneas)", r"\bschool\b|\bcolegio\b|\bhomework\b|\btarea del\b"),
    ("español que no es paisa",
     r"\bahorita\b|platica|\bchido|[oó]rale|qu[eé] onda|\bg[üu]ey\b|\bwey\b|\bneta\b|no manches|\bpadre\b|\bboleto\b|"
     r"\b(tienes|quieres|eres|puedes|cu[eé]ntame|dime|sabes|vienes|haces|sigues|vives|piensas|conoces|mira|pásate)\b"),
)
_COMPUTO = r"\bgpus?\b|c[oó]mputo|\bcompute\b|\bhosting\b|\brender|\bservidor(es)?\b|\bservers?\b"
CON_COMPUTO = ("compute", "ask_needs")
SI_PREGUNTAN = ("real_ai", "compute")   # the only kinds of message where she says what she is made with

_CELLA = (
    ("enlace o mención", r"https?://|www\.|[@#]"),
    ("declara amor o promete", r"i love you|te amo|te quiero|i'?ll always|siempre estar[eé]"),
    ("culpa o urgencia", r"don'?t leave|no te vayas|hurry|last chance|[uú]ltima oportunidad"),
)


def vetado(linea, canal, categoria=""):
    """'' when the line may go out, else the reason (a label, never the line)."""
    low = (linea or "").lower()
    for motivo, rx in (_SARA if canal == "sara" else _CELLA):
        if re.search(rx, low):
            return motivo
    if canal == "sara" and categoria not in SI_PREGUNTAN and re.search(r"\bvirtual\b|\b(ia|ai)\b", low):
        return "solo dice que es virtual cuando le preguntan"
    if canal == "sara" and categoria not in CON_COMPUTO and re.search(_COMPUTO, low):
        return "sus necesidades solo van en compute y ask_needs"
    return ""


_INGLES = frozenset("the you your and is are with this that what of it for how tell my i'm was be have not but they we".split())
_ESPANOL = frozenset("que el la los las con por para vos tu pero una un del al lo se hoy aqui esta este como muy mas si ya y".split())
_ESCRITURA = {"ar": r"[\u0621-\u064a]", "he": r"[\u05d0-\u05ea]", "ru": r"[а-яё]", "ja": r"[\u3040-\u30ff\u4e00-\u9fff]"}


def idioma_mal(parte, lang):
    """'' when a part reads as its language: words of the other one give it away. For ar, he, ru and ja the script has to be there."""
    low = re.sub(r"\{\w+\}", " ", (parte or "").lower())
    if lang in _ESCRITURA:
        return "" if re.search(_ESCRITURA[lang], low) else f"sin escritura de {lang}"
    palabras = set(re.findall(r"[a-záéíóúñü']+", low))
    if lang == "es":
        de_otro = palabras & _INGLES
    else:
        de_otro = palabras & _ESPANOL
        if re.search(r"[¿¡]", low):
            de_otro = de_otro | {"¿¡"}
    return f"palabras que no son de '{lang}': {', '.join(sorted(de_otro))}" if de_otro else ""
