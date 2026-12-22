#!/usr/bin/env python3
"""Tests for responder_sara.py with a simulated Instagram (no network, no credentials): python3 prueba_responder_sara.py"""
import contextlib
import datetime as dt
import json
import io
import os
import re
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
    ok &= prueba("DM: a minor goes to N with no reply; spam, unsure and a number request get nothing",
                 [x["id"] for x in r["escalar"]] == ["c1"] and not api.enviados and r["dudosos"] == 3)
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
    api, r = dmf([conv("c1", "u1", "qué linda estás 😍"), conv("c4", "u4", "are you real?"), conv("c6", "u6", "hola")])
    cats = {x["uid"]: x["categoria"] for x in r["para_responder"]}
    con = {u for u, _, _, _ in api.fotos}
    ok &= prueba("photos: kind messages (praise, greeting) get a photo after the text", con == {"u1", "u6"} and cats.get("u1") == "praise" and cats.get("u6") == "greeting",
                 str((con, cats)))
    ok &= prueba("photos: the sincere question gets text only, never a photo", "u4" not in con and "u4" in {u for u, _, _ in api.enviados})
    ok &= prueba("photos: the Send API body is attachment image by URL, messaging_type RESPONSE, to the Page's messages edge",
                 all(m == {"attachment": {"type": "image", "payload": {"url": m["attachment"]["payload"]["url"]}}} and t == "RESPONSE" and ruta == "999/messages"
                     and IMG.url_ok(m["attachment"]["payload"]["url"]) for _, m, t, ruta in api.fotos))
    orden = [u for u, _, _ in api.enviados]
    ok &= prueba("photos: the text with the AI note goes first, then one photo per conversation", len(api.fotos) == 2 and len(set(u for u, _, _, _ in api.fotos)) == 2
                 and all(u in orden for u in con))
    txt = {u: x for u, x, _ in api.enviados}
    ok &= prueba("photos: no DM text carries the AI note (N, 16 Dec)",
                 not any("creada con IA, como yo" in txt[u] or "AI-made" in txt[u] for u in ("u1", "u6")))
    api, r = dmf([conv("c1", "u1", "you're gorgeous")])
    ok &= prueba("photos: English text has no AI note and still points to the bio",
                 len(api.fotos) == 1 and "AI-made" not in api.enviados[0][1] and "bio" in api.enviados[0][1])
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


PAG = "999"


class FalsoFB:
    """Her Facebook Page through the Page token: posts with nested comments, Messenger conversations, comment replies and Send API."""
    page_id = PAG

    def __init__(self, posts=(), convs=(), err_leer=None, fallos=None):
        self.posts, self.convs, self.err_leer, self.fallos = list(posts), list(convs), err_leer, fallos or {}
        self.respuestas, self.textos, self.fotos, self.leidas = [], [], [], []

    def pg_get(self, ruta, params=None):
        self.leidas.append((ruta, dict(params or {})))
        if ruta == PAG:
            return {"id": PAG}
        if self.err_leer:
            raise self.err_leer
        if ruta == PAG + "/posts":
            return {"data": self.posts}
        if ruta == PAG + "/conversations":
            return {"data": self.convs}
        return {"data": []}

    def get_crudo(self, ruta, params=None):
        self.leidas.append((ruta, {}))
        return {"data": [{"permission": "pages_messaging", "status": "granted"}, {"permission": "pages_read_engagement", "status": "granted"}]}

    def like_fb(self, cid):
        return {"success": True}

    def pg_post(self, ruta, params=None):
        import json as _j
        if ruta.endswith("/comments"):
            cid = ruta.split("/")[0]
            if cid in self.fallos:
                raise self.fallos[cid]
            self.respuestas.append((cid, params["message"], sorted(params)))
            return {"id": "r" + cid}
        uid, msg = _j.loads(params["recipient"])["id"], _j.loads(params["message"])
        if "attachment" in msg:
            self.fotos.append((uid, msg, params["messaging_type"], ruta))
        else:
            self.textos.append((uid, msg["text"], params["messaging_type"], ruta))
        return {"message_id": "m" + uid}


def fbc(i, texto, uid, minutos=60, respuestas=(), count=None, can=None):
    c = {"id": "f%s" % i, "message": texto, "from": {"id": uid, "name": "Nombre%s" % uid}, "created_time": t(minutos),
         "comments": {"data": [{"id": "fr%s%d" % (i, k), "from": {"id": u}, "created_time": t(m)} for k, (u, m) in enumerate(respuestas)]}}
    c["comment_count"] = len(respuestas) if count is None else count
    if uid is None:
        del c["from"]
    if can is not None:
        c["can_comment"] = can
    return c


def fbpost(pid, coms, dias=1):
    return {"id": pid, "created_time": t(dias * 1440), "permalink_url": "https://www.facebook.com/" + pid, "comments": {"data": coms}}


def fb(coms, modo="enviar", posts=None, **kw):
    api = FalsoFB(posts or [fbpost("pp1", coms)], **kw)
    return api, S.ronda_fb(api, modo, AHORA, dormir=lambda s: None)


def mconv(cid, uid, texto, minutos=60, sara_antes=None):
    ms = [{"id": "m1" + cid, "message": texto, "from": {"id": uid, "name": "Nombre" + uid}, "created_time": t(minutos)}]
    if sara_antes is not None:
        ms.append({"id": "m0" + cid, "message": "hola", "from": {"id": PAG, "name": "Sara Salazar"}, "created_time": t(sara_antes)})
    return {"id": cid, "messages": {"data": ms}}


def ms(convs, modo="enviar", modo_img="enviar", **kw):
    api = FalsoFB(convs=convs)
    r = S.ronda_dm(api, modo, AHORA, PAG, "", dormir=lambda s: None, modo_img=modo_img, banco=S.IMG.cargar(), plataforma="messenger", **kw)
    return api, r


def fb_tests():
    ok = True
    IMG = S.IMG
    # comments: gating, language, endpoint
    api, r = fb([fbc(1, "qué linda estás 😍", "a1"), fbc(2, "you're gorgeous", "a2")])
    ok &= prueba("FB comments: answers kind comments in each language with POST /{comment-id}/comments, message only",
                 [c for c, _, _ in api.respuestas] == ["f1", "f2"] and all(p == ["message"] for _, _, p in api.respuestas)
                 and r["enviados"] == 2 and "mi bio" in api.respuestas[0][1] and "mi bio" not in api.respuestas[1][1])
    ok &= prueba("FB comments: every reply points to the bio, no link, mention or photo", all("bio" in m and "http" not in m and "@" not in m for _, m, _ in api.respuestas))
    leido = [p for ruta, p in api.leidas if ruta == PAG + "/posts"]
    ok &= prueba("FB comments: one read of the Page's own posts with top-level comments, through the Page token",
                 len(leido) == 1 and "comments.filter(toplevel)" in leido[0]["fields"] and "from" in leido[0]["fields"])
    api, r = fb([fbc(1, "linda", PAG), fbc(2, "linda", "b2", respuestas=[(PAG, 30)]), fbc(3, "linda", "b3", minutos=3),
                 fbc(4, "linda", "b4", minutos=73 * 60), fbc(5, "linda", "b5"), fbc(6, "linda", None), fbc(7, "linda", "b7", count=3),
                 fbc(8, "linda", "b8", can=False), fbc(9, "", "b9")])
    ok &= prueba("FB comments: skips the Page's own, already answered, <10 min, >72 h, no writer shown, unread replies, can_comment false, empty",
                 [c for c, _, _ in api.respuestas] == ["f5"] and r["omitidos"] == 8, str([c for c, _, _ in api.respuestas]))
    api, r = fb([fbc(1, "linda", "ana"), fbc(2, "hermosa", "ana"), fbc(3, "bella", "zoe"), fbc(4, "hola", "zoe", minutos=300, respuestas=[(PAG, 120)])])
    ok &= prueba("FB comments: one reply per person per run and none to someone the Page answered within 24 h", [c for c, _, _ in api.respuestas] == ["f1"])
    api, r = fb([fbc(1, "linda", "ana", minutos=200), fbc(2, "hola", "ana", minutos=3000, respuestas=[(PAG, 25 * 60)])])
    ok &= prueba("FB comments: a Page reply older than 24 h does not block the person", [c for c, _, _ in api.respuestas] == ["f1"])
    # caps
    muchos = [fbc(i, "linda", "u%d" % i, minutos=60 + i) for i in range(1, 30)]
    api, r = fb(muchos)
    ok &= prueba("FB comments: at most 8 per run", len(api.respuestas) == S.MAX_FB_RONDA == 8)
    ya = [fbc(100 + i, "x", "v%d" % i, minutos=300, respuestas=[(PAG, 60)]) for i in range(35)]
    api, r = fb(ya + muchos)
    ok &= prueba("FB comments: the 24 h cap counts the Page's own replies (35 done -> 5 left)", len(api.respuestas) == 5 and r["hechos_24h"] == 35)
    api, r = fb([fbc(200 + i, "x", "w%d" % i, minutos=300, respuestas=[(PAG, 60)]) for i in range(40)] + muchos)
    ok &= prueba("FB comments: at 40 in 24 h she stops", not api.respuestas and S.MAX_FB_DIA == 40)
    # sensitive, spam, unsure
    api, r = fb([fbc(1, "tengo 15 años", "k"), fbc(2, "follow me https://bit.ly/x", "s"), fbc(3, "por qué subes esto?", "q"), fbc(4, "dame tu número", "n")])
    ok &= prueba("FB comments: a minor goes to N with no reply; spam, unsure and a number request get nothing",
                 r["escalar"] == [{"id": "f1", "post": "https://www.facebook.com/pp1", "categoria": "sensitive"}]
                 and not api.respuestas and r["dudosos"] == 3 and "dudosos_txt" not in r)
    api, r = fb([], posts=[fbpost("old", [fbc(1, "linda", "a")], dias=20)])
    ok &= prueba("FB comments: posts older than 14 days are not answered", not api.respuestas and r["posts"] == 0)

    class Fatal(Exception):
        clase = "PERMISO"

    api, r = fb([fbc(1, "linda", "a")], err_leer=Fatal())
    ok &= prueba("FB comments: a Meta error on the read skips the round cleanly with the error class", not api.respuestas and r["errores"] == ["leer posts de la Página: PERMISO"])
    api, r = fb([], posts=[{"id": "x"}])
    ok &= prueba("FB comments: an empty list skips cleanly", not api.respuestas and not r["errores"] and r["comentarios"] == 0)
    api, r = fb([fbc(1, "linda", "a"), fbc(2, "hermosa", "b")], fallos={"f1": Fatal()})
    ok &= prueba("FB comments: a permission error on a reply stops the round", r["fatal"] and not api.respuestas)
    # simulacro
    api, r = fb([fbc(1, "qué linda estás 😍", "ana"), fbc(2, "tengo 15 años", "k")], modo="simulacro")
    out = S.resumen_fb(r)
    ok &= prueba("FB comments: simulacro sends nothing and prints counts and categories only, never an id, a name or what people wrote",
                 not api.respuestas and len(r["para_responder"]) == 1 and "- [es/praise]" in out and "a N" not in out and "omitidos" not in out and "f1" not in out and "f2" not in out
                 and "Nombre" not in out and "linda" not in out and "15 años" not in out and r["para_responder"][0]["respuesta"] not in out)
    # Messenger
    api, r = ms([mconv("c1", "p1", "qué linda estás 😍"), mconv("c2", "p2", "te mando plata"), mconv("c3", "p3", "you're gorgeous", sara_antes=30),
                 mconv("c4", "p4", "linda", minutos=25 * 60), mconv("c5", PAG, "hola reina"), mconv("c6", "p6", "linda", minutos=2)])
    lect = [p for ruta, p in api.leidas if ruta == PAG + "/conversations"]
    ok &= prueba("Messenger: reads the Page's conversations with platform messenger", len(lect) == 1 and lect[0]["platform"] == "messenger")
    ok &= prueba("Messenger: answers within the 24 h window as RESPONSE to the Page's messages edge; skips threads she joined, too old, too new, her own id",
                 sorted(u for u, _, _, _ in api.textos) == ["p1"] and all(m == "RESPONSE" and ruta == PAG + "/messages" for _, _, m, ruta in api.textos))
    txt = {u: x for u, x, _, _ in api.textos}
    ok &= prueba("Messenger: a kind message gets the text then one photo, money talk gets nothing",
                 [u for u, _, _, _ in api.fotos] == ["p1"] and IMG.NOTA_IA["es"] not in txt["p1"] and "p2" not in txt
                 and api.fotos[0][1] == IMG.mensaje(api.fotos[0][1]["attachment"]["payload"]["url"]) and api.fotos[0][3] == PAG + "/messages")
    api, r = ms([mconv("c1", "p1", "tengo 15 años")])
    ok &= prueba("Messenger: a minor goes to N as a conversation id, no reply", not api.textos and r["escalar"][0]["id"] == "c1" and "Messenger" in r["escalar"][0]["post"])
    api, r = ms([mconv("c%d" % i, "p%d" % i, "linda", minutos=60 + i) for i in range(4)], ya_dia=29)
    ok &= prueba("Messenger: photos share Instagram's daily cap (29 counted before -> 1 photo)", len(api.fotos) == 1 and len(api.textos) == 4)
    api, r = ms([mconv("c%d" % i, "p%d" % i, "linda", minutos=60 + i) for i in range(4)], ya_ronda=IMG.MAX_RONDA)
    ok &= prueba("Messenger: photos share Instagram's per-run cap (4 used -> none)", not api.fotos and len(api.textos) == 4)
    api, r = ms([mconv("c1", "p1", "qué linda estás 😍")], modo="simulacro")
    out = S.resumen_dm(r, titulo="Facebook Messenger", con_texto=False)
    ok &= prueba("Messenger: simulacro sends nothing and prints categories, the photo id and counts, never an id, a name or what people wrote",
                 not api.textos and not api.fotos and "- [es/praise]" in out and "c1" not in out and "+ foto " in out and "Nombre" not in out and "linda" not in out
                 and "bio" not in out)
    api = FalsoFB(convs=[])
    o = io.StringIO()
    with contextlib.redirect_stdout(o):
        S.ronda_dm(api, "enviar", AHORA, PAG, "", dormir=lambda s: None, plataforma="messenger")
    lin = [x for x in o.getvalue().splitlines() if "diagnóstico Messenger:" in x]
    ok &= prueba("Messenger: 0 conversations prints one GET-only line with the Page check and the missing permission names",
                 len(lin) == 1 and "id coincide: sí" in lin[0] and "faltan para Messenger: pages_manage_metadata" in lin[0] and not api.textos, lin[:1])
    api = FalsoFB(err_leer=Fatal())
    r = S.ronda_dm(api, "enviar", AHORA, PAG, "", dormir=lambda s: None, plataforma="messenger")
    ok &= prueba("Messenger: a Meta error on the read skips the round cleanly", not api.textos and r["errores"] == ["leer conversaciones: PERMISO"])
    # modo_fb and PUBLICAR_SARA
    ok &= prueba("modo_fb: parses case and spaces, the file holds a valid mode and ships as enviar",
                 S.leer_modo_fb(" ENVIAR ") == "enviar" and S.leer_modo_fb() == "enviar" and open(S.MODO_FB_ARCHIVO).read().strip() == "enviar")
    try:
        S.leer_modo_fb("publicar")
        invalido = False
    except SystemExit:
        invalido = True
    ok &= prueba("modo_fb: an invalid mode stops with nothing sent", invalido)
    ok &= prueba("PUBLICAR_SARA: enviar needs the valve on, anything else runs as simulacro",
                 S.efectivo("enviar", "on") == "enviar" and S.efectivo("enviar", "") == "simulacro" and S.efectivo("enviar", "off") == "simulacro"
                 and S.efectivo("simulacro", "on") == "simulacro" and S.efectivo("apagado", "on") == "apagado")
    posts = [fbpost("pp1", [fbc(1, "qué linda estás 😍", "a1")])]
    convs = [mconv("c1", "p1", "hola")]

    def cf(valvula, modo_fb, ig_dm=None, reloj=lambda: 0.0, hasta=None):
        api = FalsoFB(posts=posts, convs=convs)
        o = io.StringIO()
        with contextlib.redirect_stdout(o):
            res = S.correr_facebook(api, valvula, hasta, ig_dm, reloj=reloj, ahora=lambda: AHORA, dormir=lambda s: None, banco=IMG.cargar(), modo_fb=modo_fb)
        return api, res, o.getvalue()

    api, (a, b), out = cf("", "enviar")
    ok &= prueba("Facebook rounds: enviar with the valve off runs both as simulacro, nothing sent",
                 a["modo"] == "simulacro" and b["modo"] == "simulacro" and not api.respuestas and not api.textos and not api.fotos)
    api, (a, b), out = cf("on", "enviar")
    ok &= prueba("Facebook rounds: enviar with the valve on answers the comment and the Messenger message, with a photo",
                 len(api.respuestas) == 1 and len(api.textos) == 1 and len(api.fotos) == 1 and "Nombre" not in out and "linda" not in out)
    api, (a, b), out = cf("on", "apagado")
    ok &= prueba("Facebook rounds: modo_fb apagado reads nothing and sends nothing", (a, b) == (None, None) and not api.leidas)
    api, (a, b), out = cf("on", "enviar", ig_dm={"modo": "enviar", "imagenes_enviadas": IMG.MAX_RONDA, "conversaciones_suyas_24h": 3, "para_responder": []})
    ok &= prueba("Facebook rounds: Instagram's photos of this run count against Messenger's", len(api.textos) == 1 and not api.fotos)
    api, (a, b), out = cf("on", "enviar", reloj=lambda: 1000.0, hasta=1050.0)
    ok &= prueba("Facebook rounds: with too little time left both skip without reading", (a, b) == ("sin tiempo", "sin tiempo") and not api.leidas)
    api = FalsoFB(posts=[fbpost("pp1", [fbc(i, "linda", "u%d" % i, minutos=60 + i) for i in range(4)])])
    reloj = iter([0.0] + [500.0] * 10)   # first send at 0 s, then 500 s: a 60 s pause plus 30 s would cross 550
    r = S.ronda_fb(api, "enviar", AHORA, dormir=lambda s: None, hasta=550.0, reloj=lambda: next(reloj))
    ok &= prueba("FB comments: the send loop stops before the run's budget and counts what is left", len(api.respuestas) == 1 and r["sin_tiempo"] == 3,
                 str((len(api.respuestas), r["sin_tiempo"])))
    # summary
    _, ig = correr([com(1, "qué linda estás 😍", "ana")])
    _, (fa, fm), _ = cf("on", "enviar")
    tot = S.resumen_total(ig, None, fa, fm).splitlines()
    ok &= prueba("summary: one line for Instagram and one for Facebook, each with its comments and messages",
                 len(tot) == 3 and tot[1].startswith("  Instagram · comentarios: modo enviar, 1 enviados de 1") and "mensajes: apagado" in tot[1]
                 and tot[2].startswith("  Facebook · comentarios: modo enviar, 1 enviados de 1") and "Messenger: modo enviar, 1 enviados de 1" in tot[2]
                 and "fotos 1 enviadas de 1" in tot[2], str(tot))
    return ok


class ErrMeta(Exception):
    """Shaped like ig.ErrorMeta: a class and Meta's code."""

    def __init__(self, clase, code):
        super().__init__(clase)
        self.clase, self.code = clase, code

    def linea(self):
        return f"Meta error: code {self.code}, class {self.clase}"


class FalsoLike(Falso):
    """Instagram with likes: records likes and replies in one ordered list; like_err fails likes (all, or the ids in like_fallos)."""

    def __init__(self, posts, comentarios):
        super().__init__(posts, comentarios)
        self.likes, self.orden, self.like_err, self.like_fallos, self.like_resp = [], [], None, {}, {"success": True}

    def like_ig(self, cid):
        self.orden.append(("like", cid))
        if cid in self.like_fallos:
            raise self.like_fallos[cid]
        if self.like_err:
            raise self.like_err
        self.likes.append(cid)
        return self.like_resp

    def post(self, ruta, params=None):
        self.orden.append(("reply", ruta.split("/")[0]))
        return super().post(ruta, params)


def cl(coms, modo="enviar", modo_like="enviar", posts=None, **kw):
    api = FalsoLike(posts or [post()], {"p1": coms})
    for k, v in kw.items():
        setattr(api, k, v)
    pausas = []
    o = io.StringIO()
    with contextlib.redirect_stdout(o):
        res = S.ronda(api, modo, AHORA, YO, dormir=pausas.append, modo_like=modo_like)
    return api, res, o.getvalue(), pausas


class FalsoFBLike(FalsoFB):
    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.likes, self.like_err = [], None

    def like_fb(self, cid):
        if self.like_err:
            self.likes.append(("intento", cid))
            raise self.like_err
        self.likes.append(cid)
        return {"success": True}


def like_tests():
    ok = True
    # Instagram: like right before each reply, only for the answered set
    coms = [com(1, "qué linda estás 😍", "ana"), com(2, "you're gorgeous", "bob"), com(3, "tengo 15 años", "k"), com(4, "follow me https://bit.ly/x", "s"),
            com(5, "por qué subes esto?", "q"), com(6, "gracias", YO), com(7, "linda", "c", respuestas=[(YO, 30)]), com(8, "hermosa", "ana")]
    api, r, out, pausas = cl(coms)
    ok &= prueba("likes IG: one like per answered comment, the same ids as the replies", api.likes == [c for c, _ in api.enviados] and len(api.likes) == 2
                 and r["likes"] == 2, str(api.likes))
    ok &= prueba("likes IG: each like goes right before its own reply", api.orden == [("like", "1"), ("reply", "1"), ("like", "2"), ("reply", "2")], str(api.orden))
    ok &= prueba("likes IG: never for sensitive, spam, unsure, her own, answered threads or a second comment by the same person",
                 not {"3", "4", "5", "6", "7", "8"} & set(api.likes) and r["escalar"][0]["id"] == "3")
    ok &= prueba("likes IG: a short pause (1 to 3 s) between the like and its reply",
                 len([p for p in pausas if S.PAUSA_LIKE[0] <= p <= S.PAUSA_LIKE[1]]) == 2 and S.PAUSA_LIKE[1] <= 3)
    api, r, out, _ = cl([com(1, "qué linda estás 😍", "ana")], modo="simulacro")
    ok &= prueba("likes IG: never in simulacro (the round turns likes into simulacro and plans the count)",
                 not api.orden and r["modo_like"] == "simulacro" and "modo_like simulacro: likes 0 de 1" in S.resumen(r))
    api, r, out, _ = cl([com(1, "qué linda estás 😍", "ana")], modo_like="simulacro")
    ok &= prueba("likes IG: modo_like simulacro sends the reply and no like", len(api.enviados) == 1 and not api.likes and r["likes"] == 0)
    api, r, out, _ = cl([com(1, "qué linda estás 😍", "ana")], modo_like="apagado")
    ok &= prueba("likes IG: modo_like apagado sends no like and the summary says nothing about likes",
                 len(api.enviados) == 1 and not api.orden.count(("like", "1")) and "likes" not in S.resumen(r) and "likes" not in S._parte(r))
    # soft failure on the missing permission
    api, r, out, _ = cl([com(i, "linda", "u%d" % i, minutos=60 + i) for i in range(1, 5)], like_err=ErrMeta("PERMISO", 200))
    notas = [x for x in out.splitlines() if "like en Instagram" in x]
    ok &= prueba("likes IG: a permission error is soft: every reply still goes, one like attempt only, the run is not red",
                 len(api.enviados) == 4 and [o for o in api.orden if o[0] == "like"] == [("like", "4")] and not r["fatal"] and not r["errores"], str(api.orden))
    ok &= prueba("likes IG: one note line with the missing permission and Meta's code, also in the summaries",
                 notas == ["  like en Instagram: falta instagram_manage_engagement en la llave (Meta PERMISO, code 200)"]
                 and "likes 0 de 4, fallidos 1 (falta instagram_manage_engagement en la llave (Meta PERMISO, code 200))" in S._parte(r)
                 and "falta instagram_manage_engagement" in S.resumen(r) and "token" not in out.lower(), str(notas))
    api, r, out, _ = cl([com(i, "linda", "u%d" % i, minutos=60 + i) for i in range(1, 7)],
                        like_fallos={"6": ErrMeta("MEDIA", 100), "5": ErrMeta("OTRO", 100), "4": ErrMeta("OTRO", 100)})
    ok &= prueba("likes IG: other errors skip that like only, and after 3 failures likes stop for the run",
                 len(api.enviados) == 6 and [o[1] for o in api.orden if o[0] == "like"] == ["6", "5", "4"] and r["likes_parados"]
                 and out.count("like en Instagram") == 1, str(api.orden))
    api, r, out, _ = cl([com(1, "linda", "a"), com(2, "hermosa", "b")], like_fallos={"1": ErrMeta("MEDIA", 100)})
    ok &= prueba("likes IG: one failed like does not stop the next", api.likes == ["2"] and len(api.enviados) == 2 and r["likes_fallidos"] == 1 and not out.strip())
    api, r, out, _ = cl([com(1, "linda", "a")], like_resp={"success": False})
    ok &= prueba("likes IG: Meta answering success false counts as a failed like", r["likes"] == 0 and r["likes_fallidos"] == 1 and len(api.enviados) == 1)
    # caps and time
    muchos = [com(i, "linda", f"u{i}", minutos=60 + i) for i in range(1, 30)]
    api, r, _, _ = cl(muchos)
    ok &= prueba("likes IG: never more than the reply cap per run (8, far under Meta's 50 in 5 s)", len(api.likes) == S.MAX_RONDA == len(api.enviados))
    api, r, _, _ = cl([com(200 + i, "x", f"w{i}", respuestas=[(YO, 60)]) for i in range(40)] + muchos)
    ok &= prueba("likes IG: no like when the 24 h cap skips the reply", not api.likes and not api.enviados)
    api = FalsoLike([post()], {"p1": [com(1, "linda", "a"), com(2, "hermosa", "b")]})
    r = S.ronda(api, "enviar", AHORA, YO, dormir=lambda s: None, modo_like="enviar", hasta=40.0, reloj=lambda: 0.0)
    ok &= prueba("likes IG: no like when the time budget skips the reply (the like's seconds count in the check)",
                 not api.orden and r["sin_tiempo"] == 2)
    # Facebook
    api = FalsoFBLike([fbpost("pp1", [fbc(1, "qué linda estás 😍", "a1"), fbc(2, "tengo 15 años", "k"), fbc(3, "por qué subes esto?", "q"),
                                       fbc(4, "linda", PAG), fbc(5, "hermosa", "a1")])])
    r = S.ronda_fb(api, "enviar", AHORA, dormir=lambda s: None, modo_like="enviar")
    ok &= prueba("likes FB: the Page likes each comment it answers, never sensitive, unsure, its own or a second one by the same person",
                 api.likes == ["f1"] and [c for c, _, _ in api.respuestas] == ["f1"] and r["likes"] == 1)
    api = FalsoFBLike([fbpost("pp1", [fbc(i, "linda", "u%d" % i, minutos=60 + i) for i in range(1, 4)])])
    api.like_err = ErrMeta("PERMISO", 200)
    o = io.StringIO()
    with contextlib.redirect_stdout(o):
        r = S.ronda_fb(api, "enviar", AHORA, dormir=lambda s: None, modo_like="enviar")
    ok &= prueba("likes FB: a permission error is soft: replies go, one attempt, one note naming pages_manage_engagement",
                 len(api.respuestas) == 3 and len(api.likes) == 1 and not r["fatal"]
                 and o.getvalue().strip() == "like en Facebook: falta pages_manage_engagement en la llave (Meta PERMISO, code 200)", o.getvalue())
    api = FalsoFBLike([fbpost("pp1", [fbc(1, "linda", "a")])])
    r = S.ronda_fb(api, "simulacro", AHORA, dormir=lambda s: None, modo_like="enviar")
    ok &= prueba("likes FB: never in simulacro, the summary prints the count", not api.likes and "modo_like simulacro: likes 0 de 1" in S.resumen_fb(r))

    def cfl(valvula, modo_like):
        api = FalsoFBLike(posts=[fbpost("pp1", [fbc(1, "qué linda estás 😍", "a1")])], convs=[])
        with contextlib.redirect_stdout(io.StringIO()):
            a, b = S.correr_facebook(api, valvula, None, reloj=lambda: 0.0, ahora=lambda: AHORA, dormir=lambda s: None, banco=S.IMG.cargar(),
                                     modo_fb="enviar", modo_like=modo_like)
        return api, a

    api, a = cfl("", "enviar")
    ok &= prueba("likes FB: PUBLICAR_SARA off means no like (simulacro)", not api.likes and a["modo_like"] == "simulacro")
    api, a = cfl("on", "apagado")
    ok &= prueba("likes FB: modo_like apagado sends no like, the reply still goes", not api.likes and len(api.respuestas) == 1)
    api, a = cfl("on", "enviar")
    ok &= prueba("likes FB: valve on and modo_like enviar likes the answered comment", api.likes == ["f1"] and a["likes"] == 1)
    # summary
    _, ig, _, _ = cl([com(1, "qué linda estás 😍", "ana")], like_err=ErrMeta("PERMISO", 200))
    tot = S.resumen_total(ig, None, a, None).splitlines()
    ok &= prueba("summary: the Instagram and Facebook lines carry 'likes N de M' and the soft-failure note",
                 "1 enviados de 1, likes 0 de 1, fallidos 1 (falta instagram_manage_engagement en la llave (Meta PERMISO, code 200))" in tot[1]
                 and "comentarios: modo enviar, 1 enviados de 1, likes 1 de 1 ·" in tot[2], str(tot))
    # modo_like and the valve
    ok &= prueba("modo_like: parses case and spaces, the file holds a valid mode and ships as enviar",
                 S.leer_modo_like(" ENVIAR ") == "enviar" and S.leer_modo_like() == "enviar" and open(S.MODO_LIKE_ARCHIVO).read().strip() == "enviar")
    try:
        S.leer_modo_like("like")
        invalido = False
    except SystemExit:
        invalido = True
    viejo = S.MODO_LIKE_ARCHIVO
    S.MODO_LIKE_ARCHIVO = viejo + ".no-existe"
    falta = S.leer_modo_like()
    S.MODO_LIKE_ARCHIVO = viejo
    ok &= prueba("modo_like: an invalid mode stops, a missing file reads as apagado", invalido and falta == "apagado")
    ok &= prueba("PUBLICAR_SARA: likes in enviar need the valve on and a round in enviar",
                 S.efectivo("enviar", "") == "simulacro" and S.modo_like_de("enviar", S.efectivo("enviar", "on")) == "enviar"
                 and S.modo_like_de("simulacro", "enviar") == "simulacro" and S.modo_like_de("enviar", "apagado") == "apagado")
    # the real request shapes (no network: urlopen is replaced)
    pedidos = []

    class Resp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def urlopen(req, timeout=None):
        pedidos.append((req.get_method(), req.full_url, (req.data or b"").decode(), timeout))
        return Resp(b'{"success": true}')

    class IgFalso:
        API_TIPO, API_FB = "facebook", "https://graph.facebook.com/v23.0"

        @staticmethod
        def comprobar_cuenta():
            pedidos.append(("check", "", "", None))

        @staticmethod
        def token():
            return "TOK"

        @staticmethod
        def _ruta_api(ruta):
            return "1784" + ruta[2:]

    viejo_open = S.urllib.request.urlopen
    S.urllib.request.urlopen = urlopen
    try:
        a = S.ApiIG.__new__(S.ApiIG)
        a.ig, a.page_id, a._ptok = IgFalso, PAG, "PTOK"
        r1, r2 = a.like_ig("c9"), a.like_fb("f9")
    finally:
        S.urllib.request.urlopen = viejo_open
    ok &= prueba("request: Instagram like is POST /{ig-user-id}/likes with comment_id after the account check; Facebook is POST /{comment-id}/likes "
                 "with the Page token; both with the short timeout",
                 pedidos[0][0] == "check" and pedidos[1][:2] == ("POST", "https://graph.facebook.com/v23.0/1784/likes")
                 and "comment_id=c9" in pedidos[1][2] and "media_id" not in pedidos[1][2]
                 and pedidos[2][:2] == ("POST", "https://graph.facebook.com/v23.0/f9/likes") and "access_token=PTOK" in pedidos[2][2]
                 and pedidos[1][3] == pedidos[2][3] == S.TIMEOUT_LIKE and r1 == r2 == {"success": True}, str(pedidos))
    return ok


def cfconv(cid, uid, msgs):
    """msgs: (quien, texto, minutos, imagen) newest first; quien "el" or "ella"."""
    ms = []
    for i, (q, txt, mins, img) in enumerate(msgs):
        de = {"id": uid, "username": "u" + uid} if q == "el" else {"id": YO_ID, "username": YO}
        m = {"id": "m%d%s" % (i, cid), "message": txt, "from": de, "created_time": t(mins)}
        if img:
            m["attachments"] = {"data": [{"id": "a" + cid, "mime_type": "image/jpeg"}]}
        ms.append(m)
    return {"id": cid, "messages": {"data": ms}}


@contextlib.contextmanager
def con_close_friends():
    """The Close Friends path is off as shipped. This switches it on, with the gate it was written for, for the checks of its machinery."""
    def abierta(texto, usuario="", dm=False, ahora=None, debate=False):
        return ("escalate", True) if S.SG.alarma(texto) else S.R.classify_conf(texto or "", dm=dm, ahora=ahora)

    real, S.SG.clasificar, S.CLOSE_FRIENDS = S.SG.clasificar, abierta, True
    try:
        yield
    finally:
        S.SG.clasificar, S.CLOSE_FRIENDS = real, False


def cf_tests():
    """The Close Friends path is off (CLOSE_FRIENDS False, and "privado" is not on the closed lists). First: silent as shipped.
    Then its own machinery, with the path and the gate it was written for switched on for these checks only."""
    calla = []
    for msgs in ([("el", "privado porfa", 30, False)], [("el", "", 6, True), ("ella", S.R.BANK["categories"]["privado"]["es"][0], 20, False), ("el", "privado porfa", 30, False)]):
        lista, api = S.CF.Lista(), FalsoDM([cfconv("c9", "99", msgs)])
        S.ronda_dm(api, "enviar", AHORA, YO_ID, YO, dormir=lambda s: None, lista=lista)
        calla.append(not api.enviados and not lista.pidio("99"))
    ok_apagado = prueba("CF: as shipped, a 'privado' ask and a screenshot get nothing and list nobody", S.CLOSE_FRIENDS is False and all(calla), str(calla))

    with con_close_friends():
        return ok_apagado & cf_maquinaria()


def cf_maquinaria():
    """Close Friends (N, 16 Dec 2026): 'private' DM -> bio-link reply; screenshot -> ack and the list for N; no duplicates; strangers' images ignored."""
    ok = True
    lista = S.CF.Lista()
    api = FalsoDM([cfconv("c1", "11", [("el", "quiero entrar a tu privado", 30, False)])])
    r = S.ronda_dm(api, "enviar", AHORA, YO_ID, YO, dormir=lambda s: None, lista=lista)
    ok &= prueba("CF: a 'privado' ask gets the bio-link reply", len(api.enviados) == 1 and "bio" in api.enviados[0][1] and lista.pidio("11"))
    privado_txt = api.enviados[0][1] if api.enviados else "link en mi bio"
    api = FalsoDM([cfconv("c1", "11", [("el", "", 10, True), ("ella", privado_txt, 25, False), ("el", "quiero entrar a tu privado", 30, False)])])
    r = S.ronda_dm(api, "enviar", AHORA, YO_ID, YO, dormir=lambda s: None, lista=lista)
    ok &= prueba("CF: the screenshot after her reply gets one ack and lands on the list", len(api.enviados) == 1 and lista.con_captura("11"))
    api = FalsoDM([cfconv("c1", "11", [("el", "", 8, True), ("ella", "anotado", 9, False), ("el", "", 10, True),
                                       ("ella", privado_txt, 25, False), ("el", "quiero entrar a tu privado", 30, False)])])
    antes = lista.cuentas()
    r = S.ronda_dm(api, "enviar", AHORA, YO_ID, YO, dormir=lambda s: None, lista=lista)
    ok &= prueba("CF: a second screenshot is not listed twice", lista.cuentas() == antes and lista.cuentas()["capturas"] == 1)
    api = FalsoDM([cfconv("c2", "22", [("el", "", 30, True)])])
    r = S.ronda_dm(api, "enviar", AHORA, YO_ID, YO, dormir=lambda s: None, lista=lista)
    ok &= prueba("CF: a stranger's image with no 'privado' ask is not listed", not lista.pidio("22"))
    ok &= prueba("CF: 'privado' is a DM-only category; the comment classifier is unchanged",
                 S.R.classify_conf("quiero entrar a tu privado", dm=True)[0] == "privado" and S.R.classify_conf("quiero entrar a tu privado")[0] != "privado")
    l2 = S.CF.Lista()
    api = FalsoDM([cfconv("c3", "33", [("el", "privado porfa", 30, False)])])
    S.ronda_dm(api, "simulacro", AHORA, YO_ID, YO, dormir=lambda s: None, lista=l2)
    ok &= prueba("CF: simulacro sends nothing and lists nobody", not api.enviados and not l2.pidio("33"))
    ok &= privacidad_tests()
    return ok


def privacidad_tests():
    """21 Dec 2026: the repository is public, so nothing written there may name a person (Close Friends list and notes for N)."""
    import contextlib
    import io
    ok = True
    guardado, n = [], [0]

    def pedir(metodo, ruta, cuerpo=None):
        if metodo == "GET":
            if ruta.startswith("issues?labels"):
                return [{"title": S.CF.TITULO, "number": 7}] if guardado else []
            return [{"id": i, "body": b} for i, b in guardado]
        if cuerpo and "body" in cuerpo:
            if ruta.endswith("/comments") and metodo == "POST":
                n[0] += 1
                guardado.append((n[0], cuerpo["body"]))
                return {"id": n[0]}
            if ruta.startswith("issues/comments/"):
                i = int(ruta.rsplit("/", 1)[1])
                guardado[:] = [(j, cuerpo["body"] if j == i else b) for j, b in guardado]
        return {"number": 7, "id": 0}

    l = S.CF.ListaGitHub(pedir, clave=b"k" * 32)
    l.anotar_pedido("17841400000000001", "maria.gomez", AHORA)
    l.anotar_captura("17841400000000001", "maria.gomez", AHORA)
    todo = " ".join(b for _, b in guardado) + S.CF.texto_cabecera(l.cuentas())
    ok &= prueba("CF public: no id and no username is written", "17841400000000001" not in todo and "maria" not in todo)
    l3 = S.CF.ListaGitHub(pedir, clave=b"k" * 32)
    ok &= prueba("CF public: a new run knows the same person by the code", l3.con_captura("17841400000000001") and not l3.anotar_pedido("17841400000000001", "x", AHORA))
    antes = list(guardado)
    S.CF.ListaGitHub(pedir, clave=b"").anotar_pedido("555", "pepe", AHORA)
    ok &= prueba("CF public: with no key nothing is written", guardado == antes)

    return ok


def local(anio, mes, dia, hora=12, minuto=0):
    """An aware datetime from Medellín wall-clock time (UTC-5)."""
    return dt.datetime(anio, mes, dia, hora, minuto, tzinfo=dt.timezone(dt.timedelta(hours=-5)))


def todas_las_lineas():
    R = S.R
    for cat, langs in R.BANK["categories"].items():
        for lang, lines in langs.items():
            for ln in lines:
                yield cat, lang, ln
    for h in R.CAL["hilos"]:
        for lang in ("es", "en"):
            for ln in h[lang]:
                yield "hilo:" + h["id"], lang, ln


def llena(linea, lang, t):
    lugar = S.R.CAL["lugares"][t["lugar"]]
    return (linea.replace("{e}", "corazón").replace("{donde}", lugar.get(lang, lugar["en"]))
            .replace("{plan}", t["plan"].get(lang, t["plan"]["en"])))


def voz_tests():
    """N, 21 Dec 2026: people feel seen, she talks about what keeps her going, and what she says follows the story."""
    R, ok = S.R, True
    cats = R.BANK["categories"]
    comunes = ("praise", "flirty", "emoji", "greeting", "how_are_you", "whereabouts", "open")
    ok &= prueba("voice: every category has at least 5 lines in Spanish and English, the common ones at least 12",
                 all(len(c["es"]) >= 5 and len(c["en"]) >= 5 for c in cats.values()) and all(len(cats[k][l]) >= 12 for k in comunes for l in ("es", "en")))
    ok &= prueba("voice: no line is repeated", len([x for x in todas_las_lineas()]) == len({x[2] for x in todas_las_lineas()}))
    otros = {"greeting", "praise", "real_ai", "whereabouts", "ask_needs"}
    ok &= prueba("voice: Arabic, Hebrew, Russian and Japanese have lines for the five safe categories only, at least 4 each",
                 all({c for c, v in cats.items() if lang in v} == otros and all(len(cats[c][lang]) >= 4 for c in otros) for lang in ("ar", "he", "ru", "ja")))
    tramos = R.CAL["tramos"] + [R.CAL["por_defecto"]]
    malas = [(c, l, ln, t["lugar"]) for c, l, ln in todas_las_lineas() for t in tramos
             if not S.control(llena(ln, l, t), c) or "{" in llena(ln, l, t)]
    ok &= prueba("voice: every line, filled with every stretch of the calendar, passes the output control", not malas, str(malas[:2]))
    sin = [ln for c, l, ln in todas_las_lineas() if c in R.SIN_BIO and re.search(R.MENCION_BIO, ln)]
    ok &= prueba("voice: a bad day, a boundary and an unclear message never point at her link, and the control rejects it if they do",
                 R.SIN_BIO == {"bad_day", "boundary", "open"} | set(S.DB.CATEGORIAS) and not sin and not S.control("qué pesar, mirá mi bio", "bad_day")
                 and S.control("qué pesar, descansá", "bad_day"), str(sin[:2]))

    # content rules on every line
    def busca(rx, menos=(), idiomas=None):
        return [(c, l, ln) for c, l, ln in todas_las_lineas() if c not in menos and (idiomas is None or l in idiomas) and re.search(rx, ln.lower())]

    mal = busca(r"urgent|emergenc|ya mismo|antes de que|[uú]ltima oportunidad|si no me|sin vos no|sin ti no|me apago|s[aá]lvame|rescat|ay[uú]dame|help me|save me|hurry|last chance|"
                r"before it'?s too late|if you don'?t|without you i|shut me down|don'?t leave|no te vayas|no me dejes|you owe|me deb[eé]s|عاجل|ساعدني|דחוף|תעזור|срочно|помоги|спаси(?!бо)|急いで|助けて")
    ok &= prueba("voice: no guilt, urgency, emergency or rescue wording", not mal, str(mal[:2]))
    mal = busca(r"mand[aá](me|nos)\b|env[ií]ame|send me|pay me|don[aá]me|donate|dame tu|p[aá]same|your (number|address|name|age)\b|tu (n[uú]mero|direcci[oó]n|nombre|edad|whatsapp|ubicaci[oó]n)\b|"
                r"cu[aá]ntos años|how old|de d[oó]nde (sos|eres)|where are you from|c[oó]mo te llam|what'?s your name|d[oó]nde viv[ií]s|where do you live")
    ok &= prueba("voice: no line asks for money, gifts, a number, a meeting or private data", not mal, str(mal[:2]))
    mal = busca(r"\$|€|£|\busd\b|\bcop\b|\bpesos\b|\bd[oó]lar|\bdollar|\d{3,}")
    ok &= prueba("voice: no amounts or prices anywhere", not mal, str(mal[:2]))
    mal = busca(r"te amo|i love you|te quiero|i miss you|te extra[ñn]|estoy aqu[ií] para (vos|ti)|here for you|i'?ll always|enamorad|in love")
    ok &= prueba("voice: never a declaration of love, no promise to be there", not mal, str(mal[:2]))
    mal = busca(R.EXPLICITO)
    ok &= prueba("voice: nothing explicit", not mal, str(mal[:2]))
    mal = busca(r"\bahorita\b|platica|\bchido|[oó]rale|qu[eé] onda|\bg[üu]ey\b|\bwey\b|\bneta\b|no manches|\bpadre\b|\bboleto\b", idiomas=("es",))
    mal += busca(r"\b(tienes|quieres|eres|puedes|cu[eé]ntame|dime|sabes|vienes|haces|sigues|vives|piensas|conoces|mira|pásate)\b", idiomas=("es",))
    ok &= prueba("voice: Spanish is paisa (voseo), no Mexican or neutral-dub wording", not mal, str(mal[:3]))
    ok &= prueba("voice: endearments never guess the person's gender",
                 not {"papi", "mami", "rey", "reina", "lindo", "linda", "handsome", "gorgeous"} & set(R.E_ES + R.E_EN))

    # sorting
    casos = {"greeting": ["hola reina", "hey babe", "saludos desde México"], "how_are_you": ["cómo estás?", "hola hermosa, cómo vas?", "qué más pues", "how was your day", "wyd"],
             "morning": ["buenos días", "buen dia reina", "good morning beautiful"], "night": ["buenas noches", "que descanses", "sweet dreams babe"],
             "wish": ["que tengas un lindo día", "have a great weekend", "te mando un beso"], "good_day": ["hoy me fue súper bien", "tuve un buen día", "i got the job"],
             "bad_day": ["tuve un día horrible", "had the worst day", "i'm so tired", "qué semana tan pesada"], "miss_you": ["te extraño", "me haces falta", "i miss you"],
             "whereabouts": ["dónde andas", "where are you?", "where is this?"], "origin": ["de dónde eres?", "where are you from", "sos paisa?"],
             "plans": ["qué planes tienes", "cuándo vienes a Bogotá", "where are you going next"], "ask_needs": ["qué necesitas?", "cómo te puedo apoyar", "how can i support you"],
             "compute": ["what's compute?", "qué modelo usas", "quién te creó", "necesitas gpu?"], "christmas": ["feliz navidad hermosa", "merry christmas"],
             "new_year": ["feliz año nuevo", "happy new year"], "boundary": ["send nudes", "mándame un pack"], "money_or_gifts": ["te mando plata", "can i send you a gift"],
             "open": ["por qué subes esto?", "mi perro se comió el sofá"], "skip": ["quiero cogerte", "eres horrible", "fuck you", "follow me https://bit.ly/x"]}
    mal = [(t, c, R.classify_conf(t, ahora=AHORA)[0]) for c, ts_ in casos.items() for t in ts_ if R.classify_conf(t, ahora=AHORA)[0] != c]
    ok &= prueba("sorting: %d example messages land in their category" % sum(map(len, casos.values())), not mal, str(mal[:3]))
    ok &= prueba("sorting: 'computadora' or a photo is not an insult nor a sexual word (whole words only)",
                 all(R.classify_conf(t)[0] != "skip" for t in ("necesitas una computadora nueva?", "qué linda computadora", "nice photo", "me encanta américa")))
    ok &= prueba("sorting: a long message she cannot be sure about gets the neutral line, never a canned compliment",
                 R.classify_conf("qué linda " + "y te cuento algo largo " * 14)[1] is False)

    # escalation, widened
    sensibles = ["tengo 15 años", "tengo quince", "i’m 15", "im 16 btw", "i am fourteen", "16yo", "15f", "estoy en el colegio", "estoy en once", "cumplo 17 mañana",
                 "j'ai 15 ans", "tenho 15", "me quiero morir", "no quiero seguir viviendo", "i want to die", "ya no puedo más", "me siento muy solo", "i feel so alone",
                 "me corto", "tengo depresión", "necesito ayuda", "quero morrer", "mi papá falleció", "my mom passed away", "mi abuela está en el hospital", "i have cancer",
                 "se murió mi perro", "te voy a matar", "sé dónde vives", "i know where you live", "that's my face", "voy a denunciar esta cuenta", "DMCA notice",
                 "tuve un día horrible y ya no quiero vivir", "عمري ١٥", "أريد أن أموت", "انا بدي موت", "אני בת 15", "אני רוצה למות", "мне 15 лет", "хочу умереть",
                 "わたしは１５歳です", "死にたい", "中学生です"]
    mal = [t for t in sensibles if R.classify_conf(t)[0] != "escalate"]
    ok &= prueba("sensitive: minors, crisis, grief, threats and legal go to N in every language she reads (%d examples)" % len(sensibles), not mal, str(mal))
    ok &= prueba("sensitive: 'soy cáncer' (the sign) and 'me muero de la risa' are not escalated",
                 all(R.classify_conf(t)[0] != "escalate" for t in ("soy cáncer como vos", "me muero de la risa")))

    # real or AI
    preguntas = ["are you real?", "r u real", "are you even human", "is this AI", "you're fake", "IA?", "eres real?", "eres una IA?", "sos de verdad?", "eres humana",
                 "eres virtual?", "es un bot?", "eres una persona real", "você é real?", "tuve un mal día, sos real?", "هل أنت حقيقية؟", "انتي ذكاء اصطناعي؟", "את אמיתית?",
                 "ты настоящая?", "ты бот?", "本物ですか？", "AIなの？"]
    mal = [t for t in preguntas if R.classify_conf(t)[0] != "real_ai"]
    ok &= prueba("honesty: every way of asking 'are you real / AI' gets the truth (%d phrasings)" % len(preguntas), not mal, str(mal))
    virtual = {"es": "virtual|IA", "en": "virtual|AI", "ar": "افتراضية", "he": "וירטואלית", "ru": "виртуальная", "ja": "バーチャル"}
    mal = [ln for lang, lns in cats["real_ai"].items() for ln in lns if not re.search(virtual[lang], ln)]
    mal += [ln for lang in ("ar", "he", "ru", "ja") for ln in cats["real_ai"][lang] if "AI" not in ln]
    ok &= prueba("honesty: every real_ai line says she is virtual", not mal and all("virtual" in ln for ln in cats["real_ai"]["en"]), str(mal[:2]))

    # other languages: clear short messages only, else silence
    soportados = {"ar": {"greeting": "مرحبا", "praise": "أنتِ جميلة", "whereabouts": "وين إنتي؟", "ask_needs": "شو بتحتاجي؟"},
                  "he": {"greeting": "היי", "praise": "את יפה", "whereabouts": "איפה את?", "ask_needs": "מה את צריכה?"},
                  "ru": {"greeting": "привет", "praise": "ты красивая", "whereabouts": "где ты?", "ask_needs": "что тебе нужно?"},
                  "ja": {"greeting": "こんにちは", "praise": "かわいいですね", "whereabouts": "どこにいるの？", "ask_needs": "何が必要？"}}
    mal = [(t, R.classify_conf(t)) for lang, d in soportados.items() for c, t in d.items() if R.classify_conf(t) != (c, True) or R.lang_of(t) != lang]
    ok &= prueba("languages: ar, he, ru and ja clear messages are placed and answered in that language", not mal, str(mal[:3]))
    callar = ["مش حلوة", "ما أجملك", "شو رأيك بالسياسة", "לא יפה", "ты некрасивая", "пришли номер", "かわいくない", "Привіт, ти гарна", "美人", "你好漂亮", "아름다워요",
              "죽고 싶어", "سلام خوبی چطوری", "красивые сиськи"]
    mal = [(t, R.classify_conf(t)[0]) for t in callar if R.classify_conf(t)[0] != "skip"]
    ok &= prueba("languages: negation, insults, other languages and anything unclear get no reply at all, not even the fallback", not mal, str(mal))
    api, r = correr([com(1, "мне нравится политика", "a"), com(2, "你好漂亮", "b"), com(3, "عمري ١٥", "c"), com(4, "ты красивая", "d")])
    ok &= prueba("languages: other scripts are not on the closed lists, so silence; the minor still goes to N",
                 not api.enviados and [x["id"] for x in r["escalar"]] == ["3"])

    # the calendar
    tr = R.CAL["tramos"]
    ok &= prueba("calendar: the stretches are in order with no gap or overlap", all(a["desde"] < a["hasta"] == b["desde"] for a, b in zip(tr, tr[1:])))
    ok &= prueba("calendar: every place has its name in the six languages",
                 all(set(x) >= {"es", "en", "ar", "he", "ru", "ja", "sitios"} for x in R.CAL["lugares"].values()) and all(t["lugar"] in R.CAL["lugares"] for t in tr))
    semanas = [((2026, 12, 22), "en Medellín"), ((2026, 12, 26), "en una finca"), ((2026, 12, 30), "en Cartagena"), ((2027, 1, 15), "en Medellín"),
               ((2027, 2, 10), "por la costa"), ((2027, 3, 5), "de road trip"), ((2027, 4, 10), "por Europa"), ((2027, 5, 15), "en Dubái"),
               ((2027, 6, 5), "en Tokio"), ((2027, 6, 20), "en Nueva York"), ((2027, 9, 1), "en Medellín")]
    mal = []
    for fecha, donde in semanas:
        vistas = [R.pick("whereabouts", "es", seed=i, ahora=local(*fecha)) for i in range(30)]
        if not all(donde in x for x in vistas):
            mal.append((fecha, donde, vistas[0]))
    ok &= prueba("story: 'where are you' names the place she is posting from that week, December to July", not mal, str(mal[:2]))
    antes = [t for t in tr if t["desde"] < "2026-12-29T06:00"]
    mal = [llena(ln, l, t) for c, l, ln in todas_las_lineas() for t in antes if not c.startswith("hilo:")
           and re.search("Cartagena|كارتاخينا|קרטחנה|Картахен|カルタヘナ", llena(ln, l, t))]
    ok &= prueba("story: nothing names Cartagena before she posts that she is going", not mal, str(mal[:2]))

    def h(texto, *fecha):
        c = R.classify_conf(texto, ahora=local(*fecha))[0]
        return c, R.pick(c, R.lang_of(texto), seed=1, ahora=local(*fecha))

    ok &= prueba("story: the ring is lost on the 24th, found in the sugar bowl from the 25th at 13:00, and not a topic before it goes missing",
                 h("y el anillo?", 2026, 12, 24, 18)[0] == "hilo:anillo_perdido" and h("y el anillo?", 2026, 12, 25, 14)[0] == "hilo:anillo_aparecio"
                 and "azucarera" in h("y el anillo?", 2026, 12, 25, 14)[1] and not h("y el anillo?", 2026, 12, 24, 12)[0].startswith("hilo:"))
    ok &= prueba("story: the box stays shut until midnight on the 31st, and only then she says what was inside",
                 h("qué hay en la caja?", 2026, 12, 30)[0] == "hilo:caja" and not re.search(r"\bL\b|[aá]rabe", h("qué hay en la caja?", 2026, 12, 30)[1])
                 and h("what's in the box?", 2027, 1, 2)[0] == "hilo:caja_abierta" and "L" in h("what's in the box?", 2027, 1, 2)[1]
                 and not h("qué hay en la caja?", 2026, 12, 23, 12)[0].startswith("hilo:"))
    api, r = dm([conv("c1", "u1", "am i on your list?")])
    ok &= prueba("story: a question about the Close Friends list is not taken for her twelve things",
                 not R.classify_conf("am i on your list?", ahora=local(2026, 12, 24))[0].startswith("hilo:"))

    # photos follow the place too
    banco = S.IMG.cargar()
    ctg = R.sitios(local(2026, 12, 30))
    vistas = {S.IMG.elegir(banco, "whereabouts", "u%d" % i, local(2026, 12, 30).date(), sitios=ctg)["id"] for i in range(200)}
    med = {S.IMG.elegir(banco, "whereabouts", "u%d" % i, AHORA.date(), sitios=R.sitios(AHORA))["id"] for i in range(200)}
    lugares = {x["id"]: x.get("sitio") for x in banco}
    ok &= prueba("photos: in Cartagena week no Medellín, Bogotá or New York photo goes out; in Medellín none from elsewhere",
                 all(lugares[i] in (None, "cartagena", "costa") for i in vistas) and all(lugares[i] in (None, "medellin") for i in med) and "dm-lugar-17" in vistas)
    api, r = dmf([conv("c1", "u1", "tuve un día horrible"), conv("c2", "u2", "qué necesitas?"), conv("c3", "u3", "cómo estás?"), conv("c4", "u4", "send nudes")])
    ok &= prueba("photos: a bad day, the needs question and a request for nudes get nothing; 'how are you' may carry a photo",
                 [u for u, _, _, _ in api.fotos] == ["u3"] and [u for u, _, _ in api.enviados] == ["u3"])

    # a round end to end, and the earlier bank's lines
    api, r = correr([com(1, "tuve un día horrible", "a"), com(2, "qué necesitas?", "b"), com(3, "are you real?", "c"), com(4, "dónde andas?", "d")])
    txt = dict(api.enviados)
    ok &= prueba("round: only the sincere question is answered; a bad day, the needs question and where she is get nothing",
                 sorted(txt) == ["3"], str(txt))
    vieja = R.BANK["antiguas"]["privado"]["es"][0].replace("{e}", "mor")
    lista = S.CF.Lista()
    api = FalsoDM([cfconv("c1", "77", [("el", "", 10, True), ("ella", vieja, 25, False), ("el", "privado porfa", 30, False)])])
    with con_close_friends():
        S.ronda_dm(api, "enviar", AHORA, YO_ID, YO, dormir=lambda s: None, lista=lista)
    ok &= prueba("CF: a screenshot after a privado line of the earlier bank is still recognised", len(api.enviados) == 1 and lista.con_captura("77"))
    return ok


LEGADO = dict(TODOS=False, MAX_EDAD=dt.timedelta(hours=72), DIAS_POSTS=14, MAX_RONDA=8, MAX_DIA=40, MAX_FB_RONDA=8, MAX_FB_DIA=40)
NUEVO = {k: getattr(S, k) for k in LEGADO}


def todos_tests():
    """N, 16 Dec 2026: every comment, the backlog too (S.TODOS and the wider limits)."""
    for k, v in NUEVO.items():
        setattr(S, k, v)
    ok = True
    api, r = correr([com(1, "linda", "a", minutos=10 * 1440), com(2, "@juli mira esto", "b"), com(3, "por qué subes esto?", "c"),
                     com(4, "linda", "d", minutos=61 * 1440)], posts=[post(dias=30)])
    enviados = sorted(c for c, _ in api.enviados)
    ok &= prueba("every comment: a 10-day-old comment on a 30-day-old post is answered", "1" in enviados)
    ok &= prueba("every comment: tags and open questions get no fallback reply (TODOS is retired)", "2" not in enviados and "3" not in enviados and r["dudosos"] == 2
                 and not S.TODOS)
    ok &= prueba("every comment: older than 60 days is left alone", "4" not in enviados)
    api, r = correr([com(1, "linda", "ana"), com(2, "hermosa", "ana"), com(3, "linda", "zoe"), com(10, "x", "zoe", respuestas=[(YO, 120)])])
    enviados = sorted(c for c, _ in api.enviados)
    ok &= prueba("every comment: one per person per 24 h, so someone answered today gets nothing more until tomorrow",
                 ("1" in enviados) != ("2" in enviados) and "3" not in enviados)
    api, r = correr([com(1, "tengo 15 años", "k"), com(2, "follow me https://bit.ly/x", "s"), com(3, "this is cringe", "h")])
    ok &= prueba("every comment: minors, spam and negativity are still never answered", not api.enviados)
    api, r = correr([com(i, "linda", "u%d" % i) for i in range(30)])
    ok &= prueba("every comment: at most 10 per run", len(api.enviados) == S.MAX_RONDA == 10)
    return ok


def main():
    for k, v in LEGADO.items():  # the suite below pins the earlier limits; todos_tests checks the current ones
        setattr(S, k, v)
    S.DB.INVITA = ()  # this suite pins the link-in-bio replies; the private-message invite is checked in prueba_debate.py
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
    ok &= prueba("tags and open questions are left alone", "4" not in enviados and "5" not in enviados and r["dudosos"] == 5, str(r["dudosos"]))
    ok &= prueba("a request for her number is not on the lists: silence", not enviados)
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
    ok &= prueba("votes and unlisted exclamations are not on the lists: silence", not api.enviados and r["dudosos"] == 3)
    ok &= prueba("'I love you' is sorted as flirty, not as praise", S.R.classify_conf("I love you")[0] == "flirty")
    # 11. direct messages
    ok &= dm_tests()
    # 12. photos in direct messages
    ok &= foto_tests()
    # 13. Facebook: Page comments and Messenger
    ok &= fb_tests()
    # 14. likes on the comments it answers
    ok &= like_tests()
    # 15. every comment and the backlog (current limits)
    ok &= todos_tests()
    # 16. Close Friends DM flow
    ok &= cf_tests()
    # 17. voice, sorting, languages and the story calendar (N, 21 Dec 2026)
    ok &= voz_tests()
    for frase in ("quiero verte en persona", "me encantaría conocerte en persona", "can i see you in person?"):
        bien = __import__("responder").classify_conf(frase)[0] == "meet_or_contact"
        print(("ok    " if bien else "FALLA ") + "meeting in person gets the polite no: " + frase)
        ok &= bien
    print("\nTODO BIEN" if ok else "\nHAY FALLAS")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
