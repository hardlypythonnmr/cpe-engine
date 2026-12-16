#!/usr/bin/env python3
"""responder.py: Sara's reply picker (N, 16-dic-2026: flirty answers in Spanish and English that send people to the link in the bio).

Reads a JSON list of incoming comments or messages [{"id","user","text"}], sorts each one, picks a reply from replies.json in the writer's language and
writes earn/sara/responder/queue.json with status "draft". It NEVER sends anything: sending needs the instagram_manage_comments scope (N's step in the Meta app)
and N's go; until then a person approves each draft. Escalate and skip lists are respected: anything sensitive goes to N, spam gets no reply.

  python3 responder.py --in incoming.json            # writes queue.json (drafts)
  python3 responder.py --selftest                    # prints a few examples
"""
import argparse, json, os, random, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
BANK = json.load(open(os.path.join(HERE, "replies.json"), encoding="utf-8"))
ES_WORDS = {"hola", "gracias", "qué", "que", "cómo", "como", "dónde", "donde", "linda", "hermosa", "bella", "mami", "reina", "papi", "eres", "estás", "estas", "tienes",
            "quiero", "te", "mi", "mor", "amor", "bonita", "preciosa", "rica", "uy", "jaja", "jajaja", "por", "favor", "más", "mas", "ver", "esa", "ese", "foto", "fotos", "cuánto", "cuanto",
            "buenas", "buenos", "días", "dias", "noches", "tardes", "bendiciones", "divina", "diosa", "hermoso", "lindo", "mamacita", "mamita", "parce", "marica"}
EN_WORDS = {"hi", "hello", "hey", "you", "your", "beautiful", "gorgeous", "stunning", "love", "where", "what", "how", "are", "is", "this", "that", "so", "hot", "sexy", "babe",
            "queen", "goddess", "more", "please", "pics", "videos", "link", "wow", "omg", "amazing", "cute", "pretty", "marry", "date", "number", "real"}
# endearment per language, generic and for everyone
E_ES = ["papi", "mami", "reina", "rey", "belleza", "mor", "linda", "lindo", "mi lindo", "mis lindos"]
E_EN = ["handsome", "gorgeous", "babe", "darling", "sweetheart", "love"]


def lang_of(text):
    w = re.findall(r"[a-záéíóúñü]+", text.lower())
    es = sum(1 for x in w if x in ES_WORDS) + (2 if re.search(r"[¿¡ñáéíóú]", text.lower()) else 0)
    en = sum(1 for x in w if x in EN_WORDS)
    return "en" if en > es else "es"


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


RULES = [   # first match wins; order matters (the sensitive buckets come first)
    ("real_ai", r"(eres|sos|es)\s+(real|una\s+ia|ia\b|ai\b|bot|robot|de\s+verdad)|are\s+you\s+(real|ai|a\s+bot|a\s+robot|human)|\b(fake|ai\s+generated|hecha\s+con\s+ia|inteligencia\s+artificial)\b"),
    ("money_or_gifts", r"te\s+(envío|envio|mando|regalo|pago)|send\s+you\s+(money|a\s+gift)|cashapp|paypal|nequi|bancolombia|onlyfans\s+gratis|regalo|gift|money|plata|dinero|\$\s?\d+"),
    ("meet_or_contact", r"(tu|su|your)\s+(n[úu]mero|whatsapp|telegram|celular|tel[eé]fono|number|phone)|cuadramos|salir\s+conmigo|nos\s+vemos|casa(te|rte)\s+conmigo|marry\s+me|go\s+out\s+with|meet\s+(me|up)|take\s+you\s+out|date\s+me|dm\s+me|escr[ií]beme\s+al"),
    ("link_ask", r"\blink\b|enlace|onlyfans|only\s+fans|ko-?fi|patreon|d[oó]nde\s+(te\s+)?(veo|sigo|puedo\s+ver)|where\s+(can\s+i|do\s+i)\s+(see|find|watch)|m[aá]s\s+(contenido|fotos|videos)\s+(tuyos|tuyas|de\s+ti)?\?|more\s+(content|of\s+you)"),
    ("outfit", r"d[oó]nde\s+(compraste|lo\s+compraste|consigo|la\s+compraste|venden)|qu[eé]\s+(marca|talla)|where\s+(did\s+you\s+get|can\s+i\s+buy)|what\s+(brand|size)|outfit|ropa|vestido|dress|shorts?"),
    ("whereabouts", r"d[oó]nde\s+(est[aá]s|es\s+esto|fue|vives|eres)|de\s+d[oó]nde\s+eres|where\s+(is\s+this|are\s+you|do\s+you\s+live|are\s+you\s+from)|\bubicaci[oó]n\b|location"),
    ("content_ask", r"\b(m[aá]s|more|otra|another)\b.*\b(fotos|videos|pics|photos|reels|stories|historias)\b|\b(fotos|videos|pics|photos)\b.*\b(m[aá]s|more)\b|sube\s+m[aá]s|post\s+more"),
    ("vote", r"^\s*(la|el|foto|pic|photo|number|n[uú]mero|#)?\s*[1-4]\s*[!.😍🔥🤍❤️💋]*\s*$"),
    ("greeting", r"^\s*(hola+|hello+|hi+|hey+|buenas|buenos\s+d[ií]as|buenas\s+(noches|tardes)|saludos|que\s+tal|qu[eé]\s+tal)[\s!.,😊🤍❤️💋🔥]*$"),
    ("flirty", r"i\s+love\s+you|te\s+(amo|quiero|deseo|comer[ií]a|haría)|c[aá]sate|marry|hot|sexy|caliente|rica|buena\s+estás|mamacita|mamita|diosa|goddess|nena|baby|beautiful\s+body|cuerpazo|qu[eé]\s+(culo|tetas)|desnuda|naked|nudes?|pack\b"),
    ("praise", r"\bamo\b|me\s+encanta|encantad[ao]|fascina|genial|espectacular|increíble|buen[ií]sim[ao]|\blove\s+(it|this|that|her|your)\b|so\s+(cute|pretty|nice)|hermos[ao]|linda|bonita|preciosa|divina|guapa|bella|beautiful|gorgeous|stunning|amazing|pretty|cute|wow|incre[ií]ble|perfect[ao]?|hermoso|qu[eé]\s+(belleza|mujer)|queen|reina"),
]
EMOJI_ONLY = re.compile(r"^[\s\W_]*(?:[\U0001F300-\U0001FAFF☀-➿❤️❤🔥😍😘🥵💋👏🙌🤩💯✨]+[\s\W_]*)+$")


def classify_conf(text, dm=False):
    """(category, sure). sure is False only for the fallback at the end: no rule matched, so the live runner leaves that comment alone.
    dm=True adds the privado category (Close Friends ask), which wins over the skip word 'dm me' ("dm me private")."""
    t = text.strip()
    low = t.lower()
    for kw in BANK["escalate"]["keywords"]:
        if kw in low:
            return "escalate", True
    privado = dm and re.search(PRIVADO, low) and not re.search(r"https?://|www\.", low)
    for kw in BANK["skip"]["keywords"]:
        if kw in low and not (privado and kw == "dm me"):
            return "skip", True
    if EMOJI_ONLY.match(t) and not re.search(r"[A-Za-zÁÉÍÓÚáéíóúñ]", t):
        return "emoji", True
    for cat, rx in RULES:
        if cat == "meet_or_contact" and privado:
            return "privado", True
        if re.search(rx, low):
            # the explicit asks for nudes or packs are not flirty banter: the money and contact buckets and the sexual ones go to the safe deflection
            if cat == "flirty" and re.search(r"desnuda|naked|nudes?|pack\b|qu[eé]\s+(culo|tetas)", low):
                return "meet_or_contact", True
            return cat, True
    return ("praise" if len(t) <= 40 else "greeting"), False


def classify(text):
    return classify_conf(text)[0]


def pick(cat, lang, seed=None):
    rnd = random.Random(seed)
    lines = BANK["categories"][cat][lang]
    e = rnd.choice(E_EN if lang == "en" else E_ES)
    return rnd.choice(lines).replace("{e}", e)


def draft(item):
    text = item.get("text", "")
    cat = classify(text)
    lang = lang_of(text)
    out = {"id": item.get("id"), "user": item.get("user"), "text": text, "lang": lang, "category": cat}
    if cat == "escalate":
        out.update(status="escalate", reply="", why="sensitive: N reads it, no draft")
    elif cat == "skip":
        out.update(status="skipped", reply="", why="spam, hate or a link: no reply")
    else:
        out.update(status="draft", reply=pick(cat, lang, seed=str(item.get("id", text))), why="template bank, awaiting N's approval")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--in", dest="inp"); ap.add_argument("--out", default=os.path.join(HERE, "queue.json")); ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        ex = ["hola reina", "qué linda estás 😍", "🔥🔥🔥", "where can I see more of you?", "are you real?", "dame tu número", "te amo mami", "where did you get that dress?",
              "send you money for pics", "cuánto cuesta el pack", "de dónde eres?", "you're gorgeous", "follow me https://bit.ly/x", "tengo 15 años"]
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
