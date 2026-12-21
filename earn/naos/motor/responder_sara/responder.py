#!/usr/bin/env python3
"""responder.py: Sara's reply picker (N, 16-dic-2026: flirty answers that send people to the link in the bio; 21-dic-2026: sweet, people feel
seen, questions back, and what she says follows the story).

Reads a JSON list of incoming comments or messages [{"id","user","text"}], sorts each one, picks a reply from replies.json in the writer's language
(where and what from calendario.json) and writes queue.json with status "draft". It NEVER sends anything.

Languages: es (paisa) and en for everything; ar, he, ru and ja only for a short list of clear short messages (replies.json "other_scripts"),
anything else in those or in other scripts gets no reply. Sensitive messages (minors, crisis, self-harm, grief, threats, legal) go to N.

  python3 responder.py --in incoming.json            # writes queue.json (drafts)
  python3 responder.py --selftest                    # prints a few examples
"""
import argparse, datetime as dt, json, os, random, re, sys, unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
BANK = json.load(open(os.path.join(HERE, "replies.json"), encoding="utf-8"))
CAL = json.load(open(os.path.join(HERE, "calendario.json"), encoding="utf-8"))
ES_WORDS = {"hola", "gracias", "qué", "que", "cómo", "como", "dónde", "donde", "linda", "hermosa", "bella", "mami", "reina", "papi", "eres", "estás", "estas", "tienes",
            "quiero", "te", "mi", "mor", "amor", "bonita", "preciosa", "rica", "uy", "jaja", "jajaja", "por", "favor", "más", "mas", "ver", "esa", "ese", "foto", "fotos", "cuánto", "cuanto",
            "buenas", "buenos", "días", "dias", "noches", "tardes", "bendiciones", "divina", "diosa", "hermoso", "lindo", "mamacita", "mamita", "parce", "marica",
            "hoy", "día", "dia", "tuve", "feliz", "navidad", "año", "necesitas", "ayudo", "extraño", "bien", "mal", "cansado", "cansada", "estoy", "vos", "sos", "andas",
            "haces", "quién", "quien", "caja", "anillo", "buen", "fue", "yo", "lo", "la", "el", "en", "de", "con", "para", "pero", "muy", "tu", "caes"}
EN_WORDS = {"hi", "hello", "hey", "you", "your", "beautiful", "gorgeous", "stunning", "love", "where", "what", "how", "are", "is", "this", "that", "so", "hot", "sexy", "babe",
            "queen", "goddess", "more", "please", "pics", "videos", "link", "wow", "omg", "amazing", "cute", "pretty", "marry", "date", "number", "real",
            "i", "my", "day", "miss", "good", "great", "night", "morning", "thanks", "thank", "the", "to", "it", "for", "of", "im", "i'm", "need", "support", "help",
            "can", "do", "does", "am", "was", "have", "had", "bad", "rough", "tired", "happy", "new", "year", "christmas", "merry", "box", "ring", "who", "when", "next",
            "from", "made", "sweet", "dreams", "there", "u", "ur", "wyd"}
# one endearment for anyone: nothing that guesses whether the person is a man or a woman
E_ES = ["mor", "corazón", "cielo", "belleza", "parce"]
E_EN = ["babe", "sweetheart", "love", "cutie", "honey"]
# how each language names the bio, for the output control
MENCION_BIO = r"\bbio\b|البايو|בביו|\bביו\b|\bбио\b|プロフ"
SIN_BIO = frozenset(BANK.get("sin_bio", []))
MAX_LARGO_SEGURO = 280   # a longer message is not placed with confidence: no canned answer to something someone took time to write

_APOSTROFOS = str.maketrans({c: "'" for c in "\u2018\u2019\u02bc\u00b4\u0060\u2032"})
_CIFRAS = str.maketrans("\u0660\u0661\u0662\u0663\u0664\u0665\u0666\u0667\u0668\u0669\u06f0\u06f1\u06f2\u06f3\u06f4\u06f5\u06f6\u06f7\u06f8\u06f9",
                        "01234567890123456789")
_SIN_ACENTOS = str.maketrans("áàâäéèêëíìîïóòôöúùûüñ", "aaaaeeeeiiiioooouuuun")
_INVISIBLES = r"[\u064b-\u065f\u0640\u0591-\u05c7\u200b-\u200f\u2060\ufe0f]"   # Arabic vowel marks, Hebrew niqqud, zero-width


def norm(text):
    """One shape for the rules: full-width and Arabic digits become plain, curly apostrophes straight, vowel marks and invisibles go."""
    t = unicodedata.normalize("NFKC", text or "").translate(_APOSTROFOS).translate(_CIFRAS)
    return re.sub(_INVISIBLES, "", t).strip()


def script_of(text):
    """None for Latin (or no letters), else "ar", "he", "ru", "ja" or "otro" (a script or language she does not answer)."""
    t = norm(text)
    n = {k: len(re.findall(rx, t)) for k, rx in (("he", r"[\u05d0-\u05ea]"), ("ar", r"[\u0621-\u064a\u0671-\u06d3]"), ("ru", r"[\u0400-\u04ff]"),
                                                  ("kana", r"[\u3040-\u30ff]"), ("han", r"[\u4e00-\u9fff]"),
                                                  ("otro", r"[\uac00-\ud7af\u0e00-\u0e7f\u0900-\u0dff\u0370-\u03ff\u0530-\u058f\u10a0-\u10ff]"))}
    total = sum(n.values())
    if not total or total < len(re.findall(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]", t)):
        return None
    if n["kana"] and n["kana"] + n["han"] >= max(n["he"], n["ar"], n["ru"], n["otro"]):
        return "ja"
    mayor = max(("he", "ar", "ru", "han", "otro"), key=lambda k: n[k])
    if mayor == "ar" and re.search(r"[\u067e\u0686\u0698\u06af\u06a9\u06cc\u0679\u0688\u0691\u06ba\u06be\u06c1\u06d2]", t):
        return "otro"   # Persian or Urdu letters
    if mayor == "ru" and re.search(r"[іїєґўђјљњћџ]", t.lower()):
        return "otro"   # Ukrainian, Belarusian, Serbian
    return mayor if mayor in ("he", "ar", "ru") else "otro"


def lang_of(text):
    s = script_of(text)
    if s:
        return s
    low = norm(text).lower()
    w = re.findall(r"[a-záéíóúñü']+", low)
    es = sum(1 for x in w if x in ES_WORDS) + (2 if re.search(r"[¿¡ñáéíóú]", low) else 0)
    en = sum(1 for x in w if x in EN_WORDS or x.split("'")[0] in ("i", "you", "what", "how", "where", "it", "that"))
    return "en" if en > es else "es"


# ---------- the calendar: where she is, what is going on ----------
def momento(ahora=None):
    """The wall clock in Medellín for `ahora` (an aware datetime; default now)."""
    ahora = ahora or dt.datetime.now(dt.timezone.utc)
    return ahora.astimezone(dt.timezone(dt.timedelta(hours=CAL["zona_horas"]))).replace(tzinfo=None)


def _dentro(x, m):
    return dt.datetime.fromisoformat(x["desde"]) <= m < dt.datetime.fromisoformat(x["hasta"])


def tramo(ahora=None):
    m = momento(ahora)
    return next((x for x in CAL["tramos"] if _dentro(x, m)), CAL["por_defecto"])


def sitios(ahora=None):
    """Which place-tagged photos fit where she is now."""
    return set(CAL["lugares"][tramo(ahora)["lugar"]].get("sitios", []))


def hilos(ahora=None):
    m = momento(ahora)
    return [h for h in CAL["hilos"] if _dentro(h, m)]


# Close Friends (N, 16 Dec 2026): "dm me private who wants in". Only in a private message (classify_conf(..., dm=True)): the reply tells the person
# to send a screenshot "right here", which makes no sense under a public comment, so comments are sorted exactly as before.
PRIVADO = r"\bprivad[oa]s?\b|\bprivate\b|close\s*friends?|mejores\s+amig[oa]s|quiero\s+entrar|(i\s+)?want\s+(in\b|to\s+(get\s+in|join))|let\s+me\s+in\b"
PRIVADO_EN = r"\b(private|close\s*friends?|want\s+in|want\s+to\s+(get\s+in|join)|let\s+me\s+in)\b"
PRIVADO_ES = r"privad|mejores|quiero|entrar|amig"


def lang_privado(text):
    """lang_of knows too few English words for 'close friends' or 'private'; a clear English ask without Spanish cues is English."""
    lang = lang_of(text)
    low = text.lower()
    if lang == "es" and re.search(PRIVADO_EN, low) and not re.search(PRIVADO_ES, low):
        return "en"
    return lang


REAL_AI = (r"\b(eres|sos|es|seras|serás)\b[^.?!]{0,20}?\b(real|una?\s+ia|ia|ai|bot|robot|de\s+verdad|humana|persona|de\s+carne\s+y\s+hueso|virtual)\b"
           r"|\bare\s+(you|u)\s+(even\s+|actually\s+|really\s+)?(a\s+|an\s+)?(real|ai|a\.i\.|bot|robot|human|virtual|fake|person)\b|\b(r\s+u|u)\s+(real|ai|a\s+bot)\b"
           r"|\bis\s+(this|she|it|that)\s+(even\s+|actually\s+)?(a\s+|an\s+)?(real|ai|bot|human|fake)\b|\b(fake|ai[\s-]*generated|hecha\s+con\s+ia|inteligencia\s+artificial|deepfake)\b"
           r"|\b(es\s+una\s+ia|you'?re\s+(a\s+|an\s+)?(ai|bot))\b|^\W*(ia|ai|bot|real)\s*\?|\bexistes\b|voc[eê]\s+[eé]\s+real|tu\s+es\s+r[eé]elle|sei\s+vera|bist\s+du\s+echt")

RULES = [   # first match wins; order matters (the sensitive buckets come first). ("hilo", None) is where the story questions of the calendar go.
    ("real_ai", REAL_AI),
    ("money_or_gifts", r"te\s+(envío|envio|mando|regalo|pago)\b(?!\s+(un\s+|una\s+|muchos\s+|mil\s+)?(beso|besito|besote|abrazo|abrazote|saludo|saludito|pico))"
                       r"|send\s+(you|u)\s+(money|a\s+gift)|cashapp|paypal|nequi|bancolombia|onlyfans\s+gratis|\b(quiero|puedo)\s+(mandarte|enviarte|regalarte|pagarte|comprarte)\b"
                       r"|\b(acepta(s)?|recib(es|ís))\s+regalos\b|\b(send|buy|get)\s+(you|u)\b.{0,20}\bgifts?\b|\bgift\s+card\b|\bwishlist\b|\bmoney\b|\bplata\b|\bdinero\b"
                       r"|\$\s?\d+|\bdonar(te)?\b|\bdonaci[oó]n\b|\bdonat(e|ion)\b|\bpropina\b|\btip\s+(you|u)\b"),
    ("meet_or_contact", r"\b(tu|su|your|ur)\s+(n[úu]mero|whatsapp|telegram|celular|tel[eé]fono|number|phone|snap(chat)?|direcci[oó]n|address)\b|cuadramos|salir\s+conmigo|nos\s+vemos"
                        r"|casa(te|rte)\s+conmigo|marry\s+me|go\s+out\s+with|meet\s+(me|up)|take\s+you\s+out|\bdate\s+me\b|dm\s+me|escr[ií]beme\s+al|conocernos|vernos\s+en\s+persona|(verte|conocerte)\s+en\s+persona|(see|meet)\s+you\s+in\s+person"
                        r"|\bun\s+caf[eé]\s+conmigo|\bhang\s+out\b|can\s+we\s+meet|p[aá]sa(me)?\s+(tu|el)\s+(n[uú]mero|whats)"),
    ("hilo", None),
    ("christmas", r"(feliz|felices)\s+(navidad|nochebuena|noche\s*buena|fiestas)|merry\s+(christmas|xmas|x-mas)|happy\s+(holidays|christmas|xmas)"),
    ("new_year", r"(feliz|pr[oó]spero)\s+(a[ñn]o|2027)|happy\s+new\s+year|happy\s+2027|\bhny\b"),
    ("wish", r"te\s+(mando|env[ií]o)\s+(un\s+|muchos\s+|mil\s+)?(beso|besito|besote|abrazo|abrazote|saludo|saludito|pico)|sending\s+(you\s+|u\s+)?(a\s+|some\s+)?(hugs?|kiss(es)?|love)\b|\b(que\s+tengas|que\s+pases|ten\s+un[ao]?)\b.*\b(d[ií]a|noche|semana|finde|fin\s+de\s+semana|viaje)\b|que\s+te\s+vaya\s+(muy\s+)?bien"
             r"|have\s+an?\s+(\w+\s+)?(day|night|one|week|weekend|trip)\b|hope\s+(you|your|you'?re)\b.{0,30}\b(good|great|nice|lovely|well)\b"
             r"|espero\s+que\s+(est[eé]s|tengas|te)\b.{0,30}\b(bien|bonito|lindo)\b|^\W*(hola\W+)?feliz\s+(d[ií]a|finde|fin\s+de\s+semana|viernes|domingo|viaje)"
             r"|happy\s+(friday|weekend|sunday|monday)"),
    ("ask_needs", r"\bqu[eé]\s+(es\s+lo\s+que\s+)?(necesitas|necesit[aá]s|te\s+hace\s+falta|te\s+falta)\b|\b(c[oó]mo|en\s+qu[eé])\s+(te\s+)?(puedo\s+)?(apoyar(te)?|ayudar(te)?|apoyo|ayudo|colaborar(te)?)\b"
                  r"|\b(quiero|me\s+gustar[ií]a)\s+(apoyarte|ayudarte)\b|what\s+do\s+(you|u)\s+need|(how|where)\s+(can|do)\s+i\s+(support|help)\b|(want|like|how)\s+to\s+(support|help)\s+(you|u)\b"
                  r"|can\s+i\s+(support|help)\s+(you|u)\b|support\s+your\s+(work|page|content)"),
    ("compute", r"\b(c[oó]mputo|compute|gpus?|servidor(es)?|hosting|render\w*|modelos?\s+de\s+(ia|lenguaje|imagen)|(language|ai|image)\s+models?)\b|(which|what)\s+(ai\s+)?model\b|qu[eé]\s+modelo\b"
                r"|c[oó]mo\s+(te\s+)?(hacen|crean|hicieron|funcionas|funcion[aá]s)\b|c[oó]mo\s+hac(es|[eé]s)\s+(las|tus)\s+(fotos|videos)|how\s+(are|were)\s+(you|u)\s+(made|created|built)"
                r"|how\s+do\s+(you|u)\s+work|who\s+(made|makes|created)\s+(you|u)|qui[eé]n\s+te\s+(cre[oó]|hace|hizo|maneja)"),
    ("link_ask", r"\blink\b|enlace|onlyfans|only\s+fans|ko-?fi|patreon|d[oó]nde\s+(te\s+)?(veo|sigo|puedo\s+ver)|where\s+(can\s+i|do\s+i)\s+(see|find|watch)|m[aá]s\s+(contenido|fotos|videos)\s+(tuyos|tuyas|de\s+ti)?\?|more\s+(content|of\s+you)"),
    ("outfit", r"d[oó]nde\s+(compraste|lo\s+compraste|consigo|la\s+compraste|venden)|qu[eé]\s+(marca|talla)|where\s+(did\s+you\s+get|can\s+i\s+buy)|what\s+(brand|size)|outfit|ropa|vestido|dress|\bshorts?\b"),
    ("content_ask", r"\b(m[aá]s|more|otra|another)\b.*\b(fotos|videos|pics|photos|reels|stories|historias)\b|\b(fotos|videos|pics|photos)\b.*\b(m[aá]s|more)\b|sube\s+m[aá]s|sub[ií]\s+m[aá]s|post\s+more|cu[aá]ndo\s+(subes|sub[ií]s)"),
    ("plans", r"\bqu[eé]\s+(planes|vas\s+a\s+hacer|se\s+viene|sigue|hay\s+de\s+nuevo)\b|(para\s+)?d[oó]nde\s+(vas|sigues|segu[ií]s)\b|cu[aá]ndo\s+(vienes|ven[ií]s|vuelves|volv[eé]s|vas\s+a\s+venir)"
              r"|\b(ven|vengan)\s+a\s+[a-záéíóúñ]+|what'?s\s+next|any\s+plans|your\s+plans|where\s+(are\s+(you|u)\s+)?(going|headed|off\s+to)|when\s+(are|will)\s+(you|u)\s+(coming|visiting|be\s+in)|\bcome\s+(to|visit)\s+[a-z]+"),
    ("origin", r"de\s+d[oó]nde\s+(eres|sos)\b|d[oó]nde\s+(naciste|nacist[eé])|where\s+(are|r)\s+(you|u)\s+(originally\s+)?from|where\s+(you|u)\s+from|\b(eres|sos)\s+(paisa|colombian[ao])\b|are\s+(you|u)\s+(paisa|colombian)|where\s+were\s+you\s+born"),
    ("whereabouts", r"d[oó]nde\s+(est[aá]s|andas|and[aá]s|es\s+(esto|ah[ií]|eso|esa)|fue|vives|viv[ií]s|te\s+encuentras)|(en|por)\s+d[oó]nde\s+(andas|and[aá]s|est[aá]s)|en\s+qu[eé]\s+(ciudad|pa[ií]s)"
                    r"|where\s+(is\s+(this|that)|was\s+(this|that)|are\s+(you|u)|r\s+u|do\s+(you|u)\s+live|(you|u)\s+at)|\bubicaci[oó]n\b|\blocation\b|what\s+(city|country)"),
    ("miss_you", r"\bte\s+(he\s+)?(extra[ñn]|echo\s+de\s+menos|echado\s+de\s+menos)|me\s+hac(es|[eé]s)\s+falta|(pensado|pensando)\s+en\s+(ti|vos)\b|\bte\s+pens[eé]\b|\bmiss(ed|ing)?\s+(you|u|ya)\b|thinking\s+(of|about)\s+(you|u)\b"),
    ("how_are_you", r"c[oó]mo\s+(est[aá]s|andas|and[aá]s|vas|amaneciste|te\s+va|te\s+fue|sigues|segu[ií]s|te\s+(ha\s+)?ido|va\s+(todo|tu))\b|\bqu[eé]\s+(haces|hac[eé]s|m[aá]s|cuentas|cont[aá]s|tal\s+(tu|todo|el\s+d))\b|bien\s+o\s+qu[eé]"
                    r"|how\s+(are|r)\s+(you|u)\b|how'?s\s+(it\s+going|your\s+(day|week|night)|ur\s+day|life|everything)|how\s+(was|is)\s+(your|ur)\s+(day|week|night|weekend)|how\s+have\s+(you|u)\s+been|how\s+(you|u)\s+doing"
                    r"|what\s+(are|r)\s+(you|u)\s+(up\s+to|doing)|what'?s\s+up\b|\bwyd\b|\bhyd\b"),
    ("good_day", r"\b(tuve|tuvimos|fue|ha\s+sido|est[aá]\s+siendo|llevo|pas[eé])\s+(un\s+|una\s+)?(muy\s+)?(buen|gran|excelente|lindo|hermoso|genial|bacano)\s+(d[ií]a|semana)\b|\b(d[ií]a|semana)\s+(tan\s+|muy\s+|s[uú]per\s+|re\s+)?(buen[oa]|ch[eé]vere|bacan[oa]|genial|lind[oa]|incre[ií]ble|espectacular)\b"
                 r"|buenas?\s+noticias?\b|me\s+(fue|ha\s+ido)\s+(muy\s+|s[uú]per\s+|re\s+)?bien|estoy\s+(muy\s+|re\s+|tan\s+|s[uú]per\s+)?(feliz|content[oa])"
                 r"|\b(me\s+gradu[eé]|consegu[ií]\s+(el\s+|un\s+)?(trabajo|empleo)|me\s+ascendieron|pas[eé]\s+(el|mi)\s+(examen|entrevista))"
                 r"|\bgood\s+news\b|\b(had|having|been|was)\s+(a\s+|an\s+|the\s+)?(really\s+|such\s+a\s+)?(good|great|amazing|awesome|best|lovely|nice)\s+(day|week)\b|(day|week)\s+(was|has\s+been|is\s+going|went)\s+(so\s+|really\s+)?(good|great|amazing|awesome|well)\b"
                 r"|i\s+(got|landed)\s+(the\s+|a\s+|my\s+)?(job|promotion|raise)\b|i\s+(passed|graduated)\b|i'?m\s+(so\s+|really\s+)?(happy|excited)\b"),
    ("night", r"buenas\s+noches|good\s*night|\bgn\b|nighty|sweet\s+dreams|que\s+descanses|dulces\s+sue[ñn]os|hasta\s+ma[ñn]ana|me\s+voy\s+a\s+dormir"),
    ("morning", r"^\W*(hola\W+)?(muy\s+)?(buen(os)?\s+d[ií]as?\b|good\s*mo+rning|gm\b|morning\b)"),
    ("vote", r"^\s*(la|el|foto|pic|photo|number|n[uú]mero|#)?\s*[1-4]\s*[!.😍🔥🤍❤️💋]*\s*$"),
    ("greeting", r"^\W*(hola+|holi+s?|hello+|hi+|hey+|ey+|epa|buenas|buenas\s+tardes|saludos(\s+desde\s+\w+)?|que\s+tal|qu[eé]\s+tal)(\s+(reina|hermosa|linda|bella|belleza|preciosa|mami|mor|amor|sara|beautiful|gorgeous|babe|there|cutie))?[\W_]*$"),
    ("flirty", r"i\s+love\s+you|te\s+(amo|quiero|deseo|comer[ií]a|haría)|c[aá]sate|\bmarry\b|\bhot\b|\bsexy\b|\bcaliente\b|\brica\b|buena\s+estás|mamacita|mamita|\bdiosa\b|goddess|\bnena\b|\bbaby\b|beautiful\s+body|cuerpazo"),
    ("praise", r"\bamo\b|me\s+encanta|encantad[ao]|fascina|genial|espectacular|increíble|buen[ií]sim[ao]|\blove\s+(it|this|that|her|your)\b|so\s+(cute|pretty|nice)|hermos[ao]|linda|bonita|preciosa|divina|guapa|bella|beautiful|gorgeous|stunning|amazing|pretty|cute|\bwow\b|incre[ií]ble|perfect[ao]?|hermoso|qu[eé]\s+(belleza|mujer)|queen|reina"),
]
BAD_DAY = (r"\b(mal|malo|mala|p[eé]simo|horrible|pesado|largo|dif[ií]cil|duro|peor)\s+(d[ií]a|semana)\b|\b(d[ií]a|semana)\s+(tan\s+|muy\s+|s[uú]per\s+|re\s+)?(mal[oa]|pesad[oa]|horrible|dur[oa]|dif[ií]cil|p[eé]sim[oa]|de\s+perros|larg[oa])\b"
           r"|me\s+(fue|ha\s+ido)\s+(muy\s+|re\s+)?mal\b|\b(estoy|ando)\s+(muy\s+|re\s+|tan\s+|s[uú]per\s+)?(cansad[oa]|agotad[oa]|mamad[oa]|estresad[oa]|rendid[oa]|triste|bajonead[oa]|maluc[oa])\b"
           r"|\b(bad|rough|terrible|horrible|awful|hard|long|tough|shitty|worst|exhausting|crappy)\s+(\w+\s+)?(day|week)\b|\b(day|week)\s+(was|has\s+been|is|went)\s+(so\s+|really\s+|very\s+)?(bad|rough|terrible|awful|hard|long|tough|horrible)\b"
           r"|\bi'?m\s+(so\s+|really\s+|very\s+)?(tired|exhausted|drained|sad|stressed|burn(t|ed)\s+out)\b")
EXPLICITO = r"desnuda|desnudo|naked|\bnudes?\b|\bpack\b|qu[eé]\s+(culo|tetas)|\btetas\b|\bboobs\b"
EMOJI_ONLY = re.compile(r"^[\s\W_]*(?:[\U0001F300-\U0001FAFF☀-➿❤️❤🔥😍😘🥵💋👏🙌🤩💯✨]+[\s\W_]*)+$")


def es_sensible(text):
    low = norm(text).lower()
    llano = low.translate(_SIN_ACENTOS)
    esc = BANK["escalate"]
    return any(kw in low for kw in esc["keywords"]) or any(re.search(rx, low) or re.search(rx, llano) for rx in esc["patterns"])


def _otra_escritura(script, t):
    """ar, he, ru, ja: only the five safe categories, short and without negation (real_ai is answered at any length). Else no reply."""
    cfg = BANK["other_scripts"]
    if script not in cfg["rules"] or re.search(cfg["ignore"][script], t, re.I):
        return "skip", True
    for cat, rx in cfg["rules"][script]:
        if re.search(rx, t, re.I):
            if cat != "real_ai" and (len(t) > cfg["max_chars"] or re.search(cfg["negation"][script], t)):
                break
            return cat, True
    return "skip", True


def classify_conf(text, dm=False, ahora=None):
    """(category, sure). sure is False only for the fallback ("open"): no rule placed it with confidence.
    dm=True adds the privado category (Close Friends ask), which wins over the skip word 'dm me' ("dm me private").
    ahora (aware datetime, default now) decides which story questions of the calendar are live."""
    t = norm(text)
    low = t.lower()
    if es_sensible(t):
        return "escalate", True
    privado = bool(dm and re.search(PRIVADO, low) and not re.search(r"https?://|www\.", low))
    skip = BANK["skip"]
    if any(kw in low and not (privado and kw == "dm me") for kw in skip["links"]) or any(re.search(rx, low) for rx in skip["insults"]):
        return "skip", True
    script = script_of(t)
    if script:
        return _otra_escritura(script, t)
    real = re.search(REAL_AI, low)
    if not real and re.search(BAD_DAY, low):   # their own bad day, even when it uses a word like "horrible"
        return "bad_day", True
    if any(re.search(rx, low) for rx in skip["negative"]):
        return "skip", True
    if EMOJI_ONLY.match(t) and not re.search(r"[A-Za-zÁÉÍÓÚáéíóúñ]", t):
        return "emoji", True
    if re.search(EXPLICITO, low):
        return "boundary", True
    for cat, rx in RULES:
        if cat == "meet_or_contact" and privado:
            return "privado", True
        if cat == "hilo":
            h = next((h for h in hilos(ahora) if re.search(h["pregunta"], low)), None)
            if h:
                return "hilo:" + h["id"], True
            continue
        if re.search(rx, low):
            if len(t) > MAX_LARGO_SEGURO and cat not in ("real_ai", "money_or_gifts", "meet_or_contact"):
                break
            return cat, True
    return "open", False


def classify(text, ahora=None):
    return classify_conf(text, ahora=ahora)[0]


def pick(cat, lang, seed=None, ahora=None):
    rnd = random.Random(seed)
    if cat.startswith("hilo:"):
        fuente = next(h for h in CAL["hilos"] if h["id"] == cat[5:])
    else:
        fuente = BANK["categories"][cat]
    if lang not in fuente:
        lang = "en"
    t = tramo(ahora)
    lugar = CAL["lugares"][t["lugar"]]
    e = rnd.choice(E_EN if lang == "en" else E_ES)
    linea = rnd.choice(fuente[lang])
    return (linea.replace("{e}", e).replace("{donde}", lugar.get(lang, lugar["en"]))
            .replace("{plan}", t["plan"].get(lang, t["plan"]["en"])))


def draft(item, ahora=None):
    text = item.get("text", "")
    cat = classify(text, ahora=ahora)
    lang = lang_of(text)
    out = {"id": item.get("id"), "user": item.get("user"), "text": text, "lang": lang, "category": cat}
    if cat == "escalate":
        out.update(status="escalate", reply="", why="sensitive: N reads it, no draft")
    elif cat == "skip":
        out.update(status="skipped", reply="", why="spam, hate, a link or a language she does not answer: no reply")
    else:
        out.update(status="draft", reply=pick(cat, lang, seed=str(item.get("id", text)), ahora=ahora), why="template bank, awaiting N's approval")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--in", dest="inp"); ap.add_argument("--out", default=os.path.join(HERE, "queue.json")); ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        ex = ["hola reina", "qué linda estás 😍", "🔥🔥🔥", "tuve un día horrible", "me fue súper bien hoy!", "dónde andas?", "what do you need?", "I miss you",
              "are you real?", "dame tu número", "te amo mami", "where did you get that dress?", "send you money for pics", "de dónde eres?",
              "you're gorgeous", "follow me https://bit.ly/x", "tengo 15 años", "привет", "هل أنت حقيقية؟", "かわいい"]
        for i, t in enumerate(ex):
            d = draft({"id": f"t{i}", "user": "x", "text": t})
            print(f"[{d['lang']}] {d['category']:16} {t!r}\n    -> {d['status']}: {d['reply']}")
        return 0
    items = json.load(open(a.inp, encoding="utf-8"))
    q = [draft(x) for x in items]
    json.dump(q, open(a.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(len(q), "drafts written;", sum(1 for x in q if x["status"] == "escalate"), "escalated to N;", sum(1 for x in q if x["status"] == "skipped"), "skipped; nothing sent")
    return 0


if __name__ == "__main__":
    sys.exit(main())
