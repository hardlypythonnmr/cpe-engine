#!/usr/bin/env python3
"""Tests for responder_sara.py with a simulated Instagram (no network, no credentials): python3 prueba_responder_sara.py"""
import contextlib
import datetime as dt
import io
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import responder_sara as S  # noqa: E402

AHORA = dt.datetime(2026, 12, 17, 12, 0, tzinfo=dt.timezone.utc)
YO = "sarasalazar.69"


def t(minutos):
    return (AHORA - dt.timedelta(minutes=minutos)).strftime("%Y-%m-%dT%H:%M:%S+0000")


class Falso:
    def __init__(self, posts, comentarios):
        self.posts, self.comentarios, self.enviados, self.fallos = posts, comentarios, [], {}

    def get(self, ruta, params=None):
        if ruta == "me/media":
            return {"data": self.posts}
        pid = ruta.split("/")[0]
        return {"data": self.comentarios.get(pid, [])}

    def post(self, ruta, params=None):
        cid = ruta.split("/")[0]
        if cid in self.fallos:
            raise self.fallos[cid]
        self.enviados.append((cid, params["message"]))
        return {"id": "r" + cid}


class ErrFatal(Exception):
    clase = "PERMISO"

    def linea(self):
        return "Meta error: permission"


def com(i, texto, user, minutos=60, respuestas=()):
    c = {"id": str(i), "text": texto, "username": user, "timestamp": t(minutos)}
    if respuestas:
        c["replies"] = {"data": [{"id": "x" + str(i), "text": "ok", "username": u, "timestamp": t(m)} for u, m in respuestas]}
    return c


def post(pid="p1", n=5, dias=1):
    return {"id": pid, "permalink": f"https://www.instagram.com/p/{pid}/", "timestamp": t(dias * 1440), "comments_count": n}


def correr(coms, modo="enviar", posts=None, **kw):
    api = Falso(posts or [post()], {"p1": coms})
    for k, v in kw.items():
        setattr(api, k, v)
    res = S.ronda(api, modo, AHORA, YO, dormir=lambda s: None)
    return api, res


def prueba(nombre, cond, extra=""):
    print(("ok   " if cond else "FALLA"), nombre, extra)
    return cond


YO_ID = "1784"


class FalsoDM:
    page_id = "999"

    def __init__(self, convs):
        self.convs, self.enviados, self.fallos = convs, [], {}

    def pg_get(self, ruta, params=None):
        return {"data": self.convs}

    def pg_post(self, ruta, params=None):
        import json as _j
        uid = _j.loads(params["recipient"])["id"]
        if uid in self.fallos:
            raise self.fallos[uid]
        self.enviados.append((uid, _j.loads(params["message"])["text"], params["messaging_type"]))
        return {"message_id": "m" + uid}


def conv(cid, uid, texto, minutos=60, sara_antes=None):
    ms = [{"id": "m1" + cid, "message": texto, "from": {"id": uid, "username": "u" + uid}, "created_time": t(minutos)}]
    if sara_antes is not None:
        ms.append({"id": "m0" + cid, "message": "hola", "from": {"id": YO_ID, "username": YO}, "created_time": t(sara_antes)})
    return {"id": cid, "messages": {"data": ms}}


def dm(convs, modo="enviar", **kw):
    api = FalsoDM(convs)
    for k, v in kw.items():
        setattr(api, k, v)
    return api, S.ronda_dm(api, modo, AHORA, YO_ID, YO, dormir=lambda s: None)


def dm_tests():
    ok = True
    api, r = dm([conv("c1", "u1", "qué linda estás 😍"), conv("c2", "u2", "you're gorgeous")])
    ok &= prueba("DM: answers a kind message in each language, as RESPONSE", len(api.enviados) == 2 and all(m == "RESPONSE" for _, _, m in api.enviados))
    ok &= prueba("DM: every reply points to the bio, no link or mention", all("bio" in x and "http" not in x and "@" not in x for _, x, _ in api.enviados))
    api, r = dm([conv("c1", "u1", "hola reina")], modo="simulacro")
    ok &= prueba("DM: simulacro sends nothing but plans it", not api.enviados and len(r["para_responder"]) == 1)
    api, r = dm([conv("c1", "999", "hola reina"), conv("c2", YO_ID, "hola reina")])
    ok &= prueba("DM: never answers a message that comes from her own ids (Page or Instagram account)", not api.enviados)
    api, r = dm([conv("c1", "u1", "hola", minutos=2), conv("c2", "u2", "hola", minutos=25 * 60), conv("c3", "u3", "linda", sara_antes=30),
                 {"id": "c4", "messages": {"data": [{"id": "x", "message": "gracias", "from": {"id": YO_ID, "username": YO}, "created_time": t(60)}]}},
                 conv("c5", "u5", "")])
    ok &= prueba("DM: skips too new, outside the 24 h window, threads she already joined, her own last message and empty text", not api.enviados)
    api, r = dm([conv("c1", "u1", "tengo 15 años"), conv("c2", "u2", "dame tu número"), conv("c3", "u3", "follow me https://bit.ly/x"), conv("c4", "u4", "por qué subes esto?")])
    ok &= prueba("DM: a minor goes to N with no reply, spam and unsure are left alone, a number request gets the polite no",
                 [x["id"] for x in r["escalar"]] == ["c1"] and [u for u, _, _ in api.enviados] == ["u2"] and r["dudosos"] == 1)
    ok &= prueba("DM: 'the comments' becomes 'here' in private", all("comentarios" not in x and "in the comments" not in x for _, x, _ in api.enviados))
    api, r = dm([conv("c1", "u1", "are you real?")])
    ok &= prueba("DM: 'are you real' gets the AI truth", len(api.enviados) == 1 and ("AI" in api.enviados[0][1] or "IA" in api.enviados[0][1]))
    api, r = dm([conv("c%d" % i, "u%d" % i, "linda", minutos=60 + i) for i in range(20)])
    ok &= prueba("DM: at most 8 per run", len(api.enviados) == S.MAX_DM_RONDA)

    class Fatal(Exception):
        clase = "PERMISO"

        def linea(self):
            return "Meta error: permission"

    api, r = dm([conv("c1", "u1", "linda"), conv("c2", "u2", "hermosa")], fallos={"u1": Fatal()})
    ok &= prueba("DM: a permission error stops the run and is reported", r["fatal"] and not api.enviados)
    ok &= prueba("DM: para_dm swaps comment wording", S.para_dm("aquí en los comentarios no recibo regalos") == "por aquí no recibo regalos")

    class DiagDM(FalsoDM):
        def __init__(self):
            super().__init__([])
            self.leidas = []

        def get_crudo(self, ruta, params=None):
            self.leidas.append(("GET", ruta))
            if ruta == "me/permissions":
                return {"data": [{"permission": "instagram_basic", "status": "granted"}, {"permission": "pages_messaging", "status": "declined"}]}
            return {"id": YO_ID, "username": "persona_secreta"}

        def get(self, ruta, params=None):
            return {"data": []}

        def pg_get(self, ruta, params=None):
            self.leidas.append(("GET", ruta))
            return {"instagram_business_account": {"id": YO_ID}} if ruta == self.page_id else {"data": []}

    api = DiagDM()
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        S.ronda_dm(api, "enviar", AHORA, YO_ID, YO, dormir=lambda s: None)
    linea = [l for l in out.getvalue().splitlines() if "diagnóstico DM:" in l]
    ok &= prueba("DM: 0 conversations prints one GET-only line with permission names, the missing DM ones and the Page link, no names",
                 len(linea) == 1 and "id coincide: sí" in linea[0] and "permisos: instagram_basic;" in linea[0]
                 and "instagram_manage_messages" in linea[0].split("faltan para DMs:")[1] and "pages_messaging" in linea[0].split("faltan")[1]
                 and "Página enlazada a la cuenta: sí" in linea[0] and "persona_secreta" not in out.getvalue()
                 and not api.enviados and {m for m, _ in api.leidas} == {"GET"}, linea[:1])
    return ok


class FalsoFotos(FalsoDM):
    """Records text and photo messages apart; `fallos_texto` fails only the text to one person."""

    def __init__(self, convs):
        super().__init__(convs)
        self.fotos, self.fallos_texto = [], {}

    def pg_post(self, ruta, params=None):
        import json as _j
        uid, msg = _j.loads(params["recipient"])["id"], _j.loads(params["message"])
        if "attachment" in msg:
            self.fotos.append((uid, msg, params["messaging_type"], ruta))
            return {"message_id": "f" + uid}
        if uid in self.fallos_texto:
            raise self.fallos_texto[uid]
        return super().pg_post(ruta, params)


def dmf(convs, modo="enviar", modo_img="enviar", banco=None):
    api = FalsoFotos(convs)
    r = S.ronda_dm(api, modo, AHORA, YO_ID, YO, dormir=lambda s: None, modo_img=modo_img, banco=S.IMG.cargar() if banco is None else banco)
    return api, r


def foto_tests():
    ok = True
    IMG = S.IMG
    banco = IMG.cargar()
    ok &= prueba("photos: the bank in the repo loads 27 photos, all https on the sara-site host, jpeg or png", len(banco) == 27
                 and all(x["url"].startswith("https://hardlypythonnmr.github.io/sara-site/assets/respuestas/") and IMG.url_ok(x["url"]) for x in banco))
    ok &= prueba("photos: no bank photo is tagged for money, meeting, real_ai, vote or sensitive",
                 all(set(x["categorias"]) <= IMG.CATEGORIAS for x in banco) and not IMG.CATEGORIAS & {"money_or_gifts", "meet_or_contact", "real_ai", "vote", "escalate", "skip"})
    ok &= prueba("photos: url_ok refuses http, another host, a look-alike host, a query, a gif and a path outside respuestas/",
                 not any(IMG.url_ok(u) for u in ("http://hardlypythonnmr.github.io/sara-site/assets/respuestas/a.jpg",
                                                 "https://evil.example/sara-site/assets/respuestas/a.jpg",
                                                 "https://hardlypythonnmr.github.io.evil.example/sara-site/assets/respuestas/a.jpg",
                                                 "https://hardlypythonnmr.github.io/sara-site/assets/respuestas/a.jpg?x=1",
                                                 "https://hardlypythonnmr.github.io/sara-site/assets/respuestas/a.gif",
                                                 "https://hardlypythonnmr.github.io/sara-site/assets/otras/a.jpg", "", None)))
    # gating by category
    api, r = dmf([conv("c1", "u1", "qué linda estás 😍"), conv("c2", "u2", "te mando plata"), conv("c3", "u3", "dame tu número"),
                  conv("c4", "u4", "are you real?"), conv("c5", "u5", "La 3"), conv("c6", "u6", "hola")])
    cats = {x["uid"]: x["categoria"] for x in r["para_responder"]}
    con = {u for u, _, _, _ in api.fotos}
    ok &= prueba("photos: kind messages (praise, greeting) get a photo after the text", con == {"u1", "u6"} and cats.get("u1") == "praise" and cats.get("u6") == "greeting",
                 str((con, cats)))
    ok &= prueba("photos: money, meeting, real_ai and vote get text only, never a photo",
                 not con & {"u2", "u3", "u4", "u5"} and {"u2", "u3", "u4", "u5"} <= {u for u, _, _ in api.enviados})
    ok &= prueba("photos: the Send API body is attachment image by URL, messaging_type RESPONSE, to the Page's messages edge",
                 all(m == {"attachment": {"type": "image", "payload": {"url": m["attachment"]["payload"]["url"]}}} and t == "RESPONSE" and ruta == "999/messages"
                     and IMG.url_ok(m["attachment"]["payload"]["url"]) for _, m, t, ruta in api.fotos))
    orden = [u for u, _, _ in api.enviados]
    ok &= prueba("photos: the text with the AI note goes first, then one photo per conversation", len(api.fotos) == 2 and len(set(u for u, _, _, _ in api.fotos)) == 2
                 and all(u in orden for u in con))
    txt = {u: x for u, x, _ in api.enviados}
    ok &= prueba("photos: the text that goes with a photo says it is AI-made in the person's language, the others do not",
                 txt["u1"].endswith(IMG.NOTA_IA["es"]) and txt["u6"].endswith(IMG.NOTA_IA["es"]) and not any("creada con IA, como yo" in txt[u] for u in ("u2", "u3", "u5")))
    api, r = dmf([conv("c1", "u1", "you're gorgeous")])
    ok &= prueba("photos: English gets the English AI note and still points to the bio",
                 len(api.fotos) == 1 and api.enviados[0][1].endswith(IMG.NOTA_IA["en"]) and "bio" in api.enviados[0][1])
    # deterministic choice
    import datetime as _dt
    d0 = _dt.date(2026, 12, 17)
    mismo = all(IMG.elegir(banco, "praise", "u%d" % i, d0) is IMG.elegir(banco, "praise", "u%d" % i, d0) for i in range(20))
    cambia = all(IMG.elegir(banco, c, "u%d" % i, d0)["id"] != IMG.elegir(banco, c, "u%d" % i, d0 + _dt.timedelta(days=1))["id"]
                 for i in range(20) for c in IMG.CATEGORIAS)
    varias = len({IMG.elegir(banco, "greeting", "u%d" % i, d0)["id"] for i in range(40)}) > 5
    ok &= prueba("photos: the choice is fixed per person and day, changes the next day, spreads across people", mismo and cambia and varias)
    ok &= prueba("photos: the choice only uses photos tagged with the reply's category and refuses other categories",
                 all("outfit" in IMG.elegir(banco, "outfit", "u%d" % i, d0)["categorias"] for i in range(30))
                 and IMG.elegir(banco, "money_or_gifts", "u1", d0) is None and IMG.elegir(banco, "real_ai", "u1", d0) is None)
    api1, _ = dmf([conv("c1", "u1", "qué linda estás 😍")])
    api2, _ = dmf([conv("c9", "u1", "qué linda estás 😍"), conv("c2", "u2", "hola")])
    ok &= prueba("photos: two runs on the same day pick the same photo for the same person", api1.fotos[0][1] == [f for f in api2.fotos if f[0] == "u1"][0][1])
    # one per conversation per day, daily cap
    api, r = dmf([conv("c1", "u1", "linda", sara_antes=120)])
    ok &= prueba("photos: a conversation she already wrote in within 24 h gets no text and no photo", not api.enviados and not api.fotos)
    ya = [conv("y%d" % i, "v%d" % i, "linda", minutos=200, sara_antes=100) for i in range(28)]
    nuevos = [conv("n%d" % i, "w%d" % i, "linda", minutos=60 + i) for i in range(5)]
    api, r = dmf(ya + nuevos)
    ok &= prueba("photos: daily cap of 30 counts conversations she wrote in within 24 h (28 -> 2 photos, texts still go)",
                 len(api.fotos) == 2 and len(api.enviados) == 5 and r["conversaciones_suyas_24h"] == 28, f"({len(api.fotos)})")
    ya = [conv("y%d" % i, "v%d" % i, "linda", minutos=200, sara_antes=100) for i in range(30)]
    api, r = dmf(ya + nuevos)
    ok &= prueba("photos: at 30 no photo goes out, and no text carries the AI note", not api.fotos and len(api.enviados) == 5
                 and not any(IMG.NOTA_IA["es"] in x for _, x, _ in api.enviados))
    api, r = dmf([conv("c%d" % i, "u%d" % i, "linda", minutos=60 + i) for i in range(8)])
    ok &= prueba("photos: at most %d photos per run" % IMG.MAX_RONDA, len(api.fotos) == IMG.MAX_RONDA and len(api.enviados) == 8)
    # own ids
    api, r = dmf([conv("c1", "999", "hola reina"), conv("c2", YO_ID, "linda")])
    ok &= prueba("photos: never to her own ids (Page or Instagram account)", not api.fotos and not api.enviados)
    # switches and simulacro
    api, r = dmf([conv("c1", "u1", "qué linda estás 😍")], modo_img="apagado")
    ok &= prueba("photos: modo_imagen apagado sends the plain text, no note, no photo", not api.fotos and len(api.enviados) == 1 and "IA" not in api.enviados[0][1])
    api, r = dmf([conv("c1", "u1", "qué linda estás 😍")], modo_img="simulacro")
    out = S.resumen_dm(r)
    ok &= prueba("photos: simulacro sends no photo and prints the photo id and URL, never the person's words or name",
                 not api.fotos and "+ foto dm-" in out and "https://hardlypythonnmr.github.io/sara-site/assets/respuestas/" in out
                 and "qué linda" not in out and "uu1" not in out and "fotos · modo simulacro" in out)
    api, r = dmf([conv("c1", "u1", "qué linda estás 😍")], modo="simulacro", modo_img="enviar")
    ok &= prueba("photos: DMs in simulacro force photos to simulacro", not api.fotos and not api.enviados and r["modo_imagen"] == "simulacro")

    class Menor(Exception):
        clase = "MEDIA"

    api = FalsoFotos([conv("c1", "u1", "linda"), conv("c2", "u2", "hermosa")])
    api.fallos_texto = {"u1": Menor()}
    r = S.ronda_dm(api, "enviar", AHORA, YO_ID, YO, dormir=lambda s: None, modo_img="enviar", banco=banco)
    ok &= prueba("photos: when the text fails, the photo for that conversation is not sent", [u for u, _, _, _ in api.fotos] == ["u2"])
    ok &= prueba("photos: modo_imagen.txt holds a valid mode", IMG.leer_modo() in IMG.MODOS)
    ok &= prueba("photos: no comment reply ever carries a photo (comments path unchanged)", "imagen" not in str(correr([com(1, "qué linda", "ana")])[1]))
    return ok


def main():
    ok = True
    # 1. basic answer, language, link in bio, no URL
    api, r = correr([com(1, "qué linda estás 😍", "ana"), com(2, "you're gorgeous", "bob")])
    ok &= prueba("answers a compliment in each language", len(api.enviados) == 2 and r["enviados"] == 2)
    es = [m for c, m in api.enviados if c == "1"][0]
    en = [m for c, m in api.enviados if c == "2"][0]
    ok &= prueba("Spanish reply for Spanish, English for English", ("link de mi bio" in es or "link en mi bio" in es or "mi bio" in es) and "bio" in en and "mi bio" not in en)
    ok &= prueba("every reply points to the bio and carries no URL or mention", all("bio" in m and "http" not in m and "@" not in m for _, m in api.enviados))
    # 2. simulacro posts nothing
    api, r = correr([com(1, "hola reina", "ana")], modo="simulacro")
    ok &= prueba("simulacro posts nothing but plans the reply", not api.enviados and len(r["para_responder"]) == 1)
    # 3. her own comments, answered threads, too new, too old
    api, r = correr([com(1, "gracias", YO), com(2, "linda", "a", respuestas=[(YO, 30)]), com(3, "linda", "b", minutos=3),
                     com(4, "linda", "c", minutos=73 * 60), com(5, "linda", "d")])
    ok &= prueba("skips her own, answered, too new (<10 min) and too old (>72 h)", [c for c, _ in api.enviados] == ["5"])
    # 4. one reply per person per run and per 24 h
    api, r = correr([com(1, "linda", "ana"), com(2, "hermosa", "ana"), com(3, "linda", "luis", respuestas=[]),
                     com(4, "hermosa", "zoe"), com(10, "x", "zoe", respuestas=[(YO, 120)])])
    users = {c: u for c, u in [("1", "ana"), ("2", "ana"), ("4", "zoe")]}
    enviados = [c for c, _ in api.enviados]
    ok &= prueba("one reply per person per run", sorted(enviados).count("1") + sorted(enviados).count("2") == 1)
    ok &= prueba("nobody she already answered in the last 24 h gets a second one", "4" not in enviados)
    # 5. sensitive goes to N, spam and negativity are left alone, unsure is left alone
    api, r = correr([com(1, "tengo 15 años", "k"), com(2, "follow me https://bit.ly/x", "s"), com(3, "this is cringe", "h"),
                     com(4, "@juli mira esto", "m"), com(5, "por qué subes esto?", "q"), com(6, "dame tu número", "n")])
    enviados = [c for c, _ in api.enviados]
    ok &= prueba("minor goes to N with no reply and no text", [x["id"] for x in r["escalar"]] == ["1"] and "1" not in enviados and "text" not in r["escalar"][0])
    ok &= prueba("spam and negativity get nothing", "2" not in enviados and "3" not in enviados)
    ok &= prueba("tags and open questions the rules cannot place are left alone", "4" not in enviados and "5" not in enviados and r["dudosos"] == 2)
    ok &= prueba("a request for her number gets the polite no", enviados == ["6"])
    # 6. truth about being AI
    api, r = correr([com(1, "are you real?", "q"), com(2, "eres una IA?", "w")])
    ok &= prueba("'are you real / eres IA' always gets the truth", len(api.enviados) == 2 and all(("AI" in m or "IA" in m) for _, m in api.enviados))
    # 7. caps
    muchos = [com(i, "linda", f"u{i}", minutos=60 + i) for i in range(1, 30)]
    api, r = correr(muchos)
    ok &= prueba("at most 8 per run", len(api.enviados) == S.MAX_RONDA)
    ya = [com(100 + i, "x", f"v{i}", respuestas=[(YO, 60)]) for i in range(35)]
    api, r = correr(ya + muchos)
    ok &= prueba("24 h cap counts her own replies on Instagram (35 done -> 5 left)", len(api.enviados) == 5, f"({len(api.enviados)})")
    ya40 = [com(200 + i, "x", f"w{i}", respuestas=[(YO, 60)]) for i in range(40)]
    api, r = correr(ya40 + muchos)
    ok &= prueba("at 40 in 24 h she stops", not api.enviados)
    # 8. posts: old posts and posts without comments are not read
    api = Falso([post("old", dias=20), post("p1", n=0)], {"old": [com(1, "linda", "a")], "p1": [com(2, "linda", "b")]})
    r = S.ronda(api, "enviar", AHORA, YO, dormir=lambda s: None)
    ok &= prueba("posts older than 14 days or with no comments are not read", not api.enviados and r["posts"] == 0)
    # 9. a fatal Meta error stops the run; a minor one does not
    api, r = correr([com(1, "linda", "a"), com(2, "hermosa", "b"), com(3, "bella", "c")], fallos={"1": ErrFatal()})
    ok &= prueba("a permission error stops the run and is reported", r["fatal"] and not api.enviados)

    class Menor(Exception):
        clase = "MEDIA"

    api, r = correr([com(1, "linda", "a"), com(2, "hermosa", "b")], fallos={"1": Menor()})
    ok &= prueba("a minor error on one comment does not stop the others", not r["fatal"] and [c for c, _ in api.enviados] == ["2"])
    # 10. the output control and the bank
    ok &= prueba("control rejects links, mentions, no-bio lines and a real_ai line that does not say AI",
                 not S.control("mira https://x.com mi bio", "praise") and not S.control("hola @ana, mi bio", "praise")
                 and not S.control("gracias", "praise") and not S.control("soy yo, el link en mi bio", "real_ai") and S.control("soy una IA, link en mi bio", "real_ai"))
    bad = []
    for cat, langs in S.R.BANK["categories"].items():
        for lang, lines in langs.items():
            for ln in lines:
                x = ln.replace("{e}", "papi")
                if not S.control(x, cat):
                    bad.append((cat, lang, ln))
    ok &= prueba("every line of the bank passes the output control", not bad, str(bad[:2]))
    ok &= prueba("no line in the bank asks for money, data or a meeting, or declares feelings",
                 not [1 for langs in S.R.BANK["categories"].values() for ls in langs.values() for ln in ls
                      if S.re.search(r"te amo|i love you|te quiero|i miss you|te extra|send me|mándame|dame tu|pay me|págame|nos vemos|let's meet", ln.lower())])
    # 10b. votes for a picture and kind exclamations are answered, "I love you" is not treated as praise
    api, r = correr([com(1, "La 3", "a"), com(2, "Siiiiii plantitas! Amo! 😍😍😍", "b"), com(3, "number 2", "c")])
    ok &= prueba("a vote ('La 3') and a kind exclamation ('Amo!') get a warm reply", len(api.enviados) == 3 and r["dudosos"] == 0)
    ok &= prueba("'I love you' is sorted as flirty, not as praise", S.R.classify_conf("I love you")[0] == "flirty")
    # 11. direct messages
    ok &= dm_tests()
    # 12. photos in direct messages
    ok &= foto_tests()
    print("\nTODO BIEN" if ok else "\nHAY FALLAS")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
