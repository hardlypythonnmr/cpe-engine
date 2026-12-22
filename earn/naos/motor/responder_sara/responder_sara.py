#!/usr/bin/env python3
"""responder_sara.py: Sara answers the comments on her own posts (N, 16-dic-2026: "have her start answering ... now",
"do whatever you have to so she answers").

What it does, in one pass (the workflow runs it every 30 minutes):
  1. reads her recent posts and their top-level comments (Instagram Graph API, Facebook Login, SARA_INSTAGRAM_TOKEN),
  2. sorts each comment with the rules in responder.py and picks a line from replies.json in the commenter's language
     (flirty, generic endearments, always pointing to the link in the bio; "are you real / AI" always gets the truth),
  3. posts the reply under the comment (POST /{comment-id}/replies), or only prints it in simulacro mode.

No model reads or writes anything here: every line comes from text written ahead of time, so a comment cannot instruct it. The line is
composed by banco_sara.py from the batch banks in motor/lotes/ (name, post, topic, hour, place, returning; no repeats), and falls back to
replies.json when the bank has nothing fit or cannot be read.
It never follows, never mentions anyone, never replies twice in a thread. It likes each comment it answers, right before the reply
(N, 16 Dec 2026: "darle like a todos los comentarios que responde"; switch modo_like.txt, see dar_like). DMs: ronda_dm below (text, and one photo from
imagenes.py when modo_imagen.txt allows it).

Modes (earn/naos/motor/responder_sara/modo.txt, or --modo):  apagado | simulacro | enviar
  apagado    does nothing.
  simulacro  reads for real, prints what it would answer, posts nothing.
  enviar     posts. It falls back to simulacro if the repo variable PUBLICAR_SARA (N's valve for Sara) is not "on".

Limits (code, not prompt): only top-level comments written 10 minutes to 60 days ago on posts from the last 90 days; nothing under a
thread she already answered; one reply per person per 24 h; at most 10 per run and 100 per 24 h (counted from her own replies on
Instagram); 20 to 60 seconds between replies.

What she may answer (seguro.py, the narrow gate of 22 Dec, every channel): only a whole message that is affection emoji, one entry of
the closed lists, or a sincere "are you a real person?" (she is virtual). A risk signal gets no reply and that person nothing more;
anything unrecognised silences that person while it is among what is read (memoria.py). Every channel is read before anything is
sent, comments over every page of the last 90 days, and nothing is sent if any read fails, if the notes cannot be read or written, or
if SARA_LISTA_SAL is missing or shorter than 16 characters. Notes for N: to the private repository (SARA_NOTAS_REPO and
SARA_NOTAS_TOKEN) when set; without it only flags from private messages are noted in this one, and a flag from a comment writes
nothing. The public log shows what was read and sent, never a count of what was flagged or skipped.

Facebook (N, 16 Dec 2026: "Haz el resto para dejar todo esto listo y armado con respuestas a comentarios y mensajes"): after the
Instagram rounds, ronda_fb answers top-level comments on her Page's posts (POST /{comment-id}/comments, text only) and ronda_dm with
plataforma="messenger" answers Messenger conversations of the Page (same rules and photo hook as Instagram DMs). Switch: modo_fb.txt.
Both Facebook rounds read and write with the Page token and print only what was read and sent, by category.

Time: every send loop stops before the run's budget (SARA_PRESUPUESTO_MIN, default 12 minutes from the start) so the workflow's
timeout is never hit in the middle of a reply; what was left is counted as "sin tiempo" and waits for the next run.

  python3 responder_sara.py [--modo apagado|simulacro|enviar] [--issue]
"""
import argparse
import contextlib
import io
import datetime as dt
import json
import os
import random
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
import responder as R  # noqa: E402  (the bank and the sorting rules)
import imagenes as IMG  # noqa: E402  (the photo bank for DMs)
import close_friends as CF  # noqa: E402  (the Close Friends list for N)
import banco_sara as BS  # noqa: E402  (composes the line from the batch banks)
import seguro as SG  # noqa: E402  (what she may answer at all)
import debate as DB  # noqa: E402  (the debate kinds and the private-message invite, comments only)
import memoria as MEM  # noqa: E402  (who she sends nothing, and the notes for N)

MODO_ARCHIVO = os.path.join(AQUI, "modo.txt")
MODOS = ("apagado", "simulacro", "enviar")
MIN_EDAD = dt.timedelta(minutes=10)
# N, 16 Dec 2026: "answering comments flirty and playful ... to every comment we get and ... replies to previous comments":
# the backlog (60 days, posts from the last 90) and the comments the rules cannot place get a reply too; one per person per run.
MAX_EDAD = dt.timedelta(days=60)
DIAS_POSTS = 90
MAX_RONDA = 10
MAX_DIA = 100
TODOS = False  # retired: seguro.py has no "unsure" class any more; a message is on its closed lists or it gets nothing
CLOSE_FRIENDS = False   # off under the narrow gate: "privado" asks and screenshots are not on the lists, so they get nothing
PAUSA = (20, 60)
# Meta error classes that mean "stop the whole run and tell N" (ig.py ErrorMeta.clase)
FATALES = {"PERMISO", "TOKEN", "INVALIDADO", "VENCIDO", "LIMITE", "APP_QUITADA", "CHECKPOINT"}
ETIQUETA_ISSUE = "sara-responder"
MARGEN = 30   # seconds a send needs, kept free before the budget ends


def sin_tiempo(hasta, reloj, extra=0):
    """True when starting one more send (plus `extra` seconds of pause) would cross the run's budget. hasta=None means no budget."""
    return hasta is not None and reloj() + extra + MARGEN > hasta


MODO_LIKE_ARCHIVO = os.path.join(AQUI, "modo_like.txt")
PAUSA_LIKE = (1, 3)       # seconds between a like and its reply
TIMEOUT_LIKE = 15         # seconds a like request may take (ApiIG.like_ig, like_fb)
TIEMPO_LIKE = TIMEOUT_LIKE + PAUSA_LIKE[1]   # kept free in the time check when a like goes before the reply
MAX_FALLOS_LIKE = 3       # like failures in one round before likes stop for the rest of the run


def modo_de(arg, archivo, nombre):
    """The mode typed by hand, else the file's. "apagado" in the file (or no readable file) wins over whatever was typed."""
    try:
        with open(archivo, encoding="utf-8") as f:
            en_archivo = f.read().strip().lower()
    except OSError:
        en_archivo = "apagado"
    pedido = (arg or "").strip().lower()
    modo = "apagado" if en_archivo == "apagado" and pedido in ("", *MODOS) else (pedido or en_archivo)
    if modo not in MODOS:
        sys.exit(f"{nombre} '{modo}' no vale: {', '.join(MODOS)}. No salió nada.")
    return modo


def linea_segura(e):
    """What the public log may say about an error: class and Meta's numbers, never its message (it can quote ids or text)."""
    partes = [f"Meta {getattr(e, 'clase', type(e).__name__)}"]
    partes += [f"{n} {getattr(e, n)}" for n in ("code", "http") if getattr(e, n, None) not in (None, "")]
    return ", ".join(partes)


def leer_modo_like(arg=None):
    """modo_like.txt: apagado | simulacro | enviar. Ships as enviar; a missing file reads as apagado, like the other switches."""
    return modo_de(arg, MODO_LIKE_ARCHIVO, "modo_like")


def modo_like_de(modo, modo_like):
    """No like goes out when the reply does not: a round in simulacro turns likes in enviar into simulacro."""
    modo_like = (modo_like or "apagado").strip().lower()
    return "simulacro" if modo != "enviar" and modo_like == "enviar" else modo_like


def dar_like(res, hacer, cid, donde, permiso):
    """One like for the comment about to be answered. Never raises, never stops the reply. Meta answers {"success": true}.
    A permission, token or limit error (FATALES), or MAX_FALLOS_LIKE failures, stop likes for the rest of the run with ONE printed line
    (error class and Meta code, no secrets). Returns True when Meta said yes."""
    if res.get("likes_parados"):
        return False
    try:
        d = hacer(cid)
        if not (isinstance(d, dict) and d.get("success")):
            raise RuntimeError("Meta no dijo success")
        res["likes"] += 1
        return True
    except Exception as e:  # noqa: BLE001  (a like never turns anything red)
        clase = getattr(e, "clase", type(e).__name__)
        res["likes_fallidos"] += 1
        if clase in FATALES or res["likes_fallidos"] >= MAX_FALLOS_LIKE:
            res["likes_parados"] = True
            causa = f"falta {permiso} en la llave" if clase == "PERMISO" else "parados en esta corrida"
            res["nota_like"] = f"{causa} (Meta {clase}, code {getattr(e, 'code', '-')})"
            print(f"  like en {donde}: {res['nota_like']}")
        return False


def texto_likes(res):
    """'likes N de M' for the summaries: M is what the round planned to answer, N what Meta accepted."""
    if res.get("modo_like", "apagado") == "apagado":
        return ""
    s = f"likes {res.get('likes', 0)} de {len(res['para_responder'])}"
    if res.get("likes_fallidos"):
        s += f", fallidos {res['likes_fallidos']}"
    if res.get("nota_like"):
        s += f" ({res['nota_like']})"
    return s


def leer_modo(arg=None):
    return modo_de(arg, MODO_ARCHIVO, "modo")


def ts(s):
    """Meta timestamps look like 2026-12-16T03:40:00+0000."""
    s = (s or "").replace("Z", "+0000")
    try:
        return dt.datetime.strptime(s, "%Y-%m-%dT%H:%M:%S%z")
    except ValueError:
        try:
            return dt.datetime.fromisoformat(s)
        except ValueError:
            return None


def control(texto, cat):
    """Output control on the line itself (the bank is fixed, so this is a belt on top of the braces)."""
    if not texto or len(texto) > 320:
        return False
    if re.search(r"https?://|www\.|\.com\b|\.co\b|@|#", texto):
        return False
    con_bio = bool(re.search(R.MENCION_BIO, texto, re.I))
    if cat in R.SIN_BIO:   # a bad day, a boundary or a message she did not understand never points at her link
        return not con_bio
    if cat == "real_ai":   # a sincere question gets the plain truth, with or without the link
        return bool(re.search(r"(?<![A-Za-z])(IA|AI)(?![A-Za-z])", texto))
    if not con_bio and (cat in BS.BIO_SIEMPRE or not texto.endswith(BS.GUINO)):   # without the link, only a banked line and its wink
        return False
    return True


TOPE_PAGINAS = 200   # per edge and run; more than this counts as a failed read, so nothing is sent from a partial picture


class LecturaIncompleta(Exception):
    clase = "PAGINAS"


def paginas(lee, ruta, params):
    """Every page of an edge, following its cursor from the first call. A next page that cannot be asked for, or more than
    TOPE_PAGINAS of them, is a failed read."""
    despues = {}
    for _ in range(TOPE_PAGINAS):
        r = lee(ruta, {**params, **despues}) or {}
        yield r.get("data") or []
        mas = r.get("paging") or {}
        if not mas.get("next"):
            return
        cursor = (mas.get("cursors") or {}).get("after")
        if not cursor or despues.get("after") == cursor:
            break
        despues = {"after": cursor}
    raise LecturaIncompleta()


def ronda(api, modo, ahora, yo, dormir=time.sleep, pausa=PAUSA, rnd=None, hasta=None, reloj=time.monotonic, modo_like="apagado",
          lotes=None, historial=None, memoria=None):
    """lotes (banco_sara.cargar()): compose from the batch banks; None keeps replies.json. historial: what she already said this run.
    One pass. `api` has get(ruta, params) and post(ruta, params), and like_ig(comment_id) when modo_like is enviar. Returns the summary
    dict; posts only when modo == "enviar". modo_like enviar: each comment it answers gets a like right before its reply (dar_like)."""
    rnd = rnd or random.Random()
    modo_like = modo_like_de(modo, modo_like)
    res = {"modo": modo, "posts": 0, "comentarios": 0, "para_responder": [], "enviados": 0, "escalar": [], "dudosos": 0, "omitidos": 0,
           "errores": [], "fatal": False, "hechos_24h": 0, "sin_tiempo": 0, "modo_like": modo_like, "likes": 0, "likes_fallidos": 0,
           "likes_parados": False}
    historial = historial if historial is not None else BS.L.Historial()
    memoria = memoria if memoria is not None else MEM.Memoria()
    def viejo(m):
        t = ts(m.get("timestamp"))
        return bool(t and ahora - t > dt.timedelta(days=DIAS_POSTS))

    medios, primeros = [], set()   # primeros: the posts she may answer on (the first page); the others are only listened to
    for n, tanda in enumerate(paginas(api.get, "me/media", {"fields": "id,permalink,timestamp,comments_count,caption", "limit": "40"})):
        medios += tanda
        if not n:
            primeros = {m.get("id") for m in tanda}
        if tanda and all(viejo(m) for m in tanda):
            break
    hilos, hechos24, usuarios24, dijeron = [], 0, set(), set()   # dijeron: told in the last 24 h that she is virtual

    def oir(x, canal, m):
        u = x.get("username") or ""
        if u != yo:
            memoria.oir([f"ig:{u.lower()}"] if u else [], x.get("text"), ts(x.get("timestamp")), x.get("id"), canal, usuario=u, ahora=ahora,
                        enlace=m.get("permalink", ""))

    for m in medios:
        if not m.get("comments_count") or viejo(m):
            continue
        res["posts"] += 1
        try:
            tandas = paginas(api.get, f"{m['id']}/comments", {"fields": "id,text,timestamp,username,replies{id,text,timestamp,username}", "limit": "50"})
            for n, cs in enumerate(tandas):
                for c in cs:   # remembered as it is read, before any early return: one bad message silences the person everywhere
                    oir(c, "Instagram comment", m)
                    respuestas = (c.get("replies") or {}).get("data") or []
                    for r in respuestas:
                        oir(r, "Instagram comment reply", m)
                    if ((c.get("replies") or {}).get("paging") or {}).get("next"):   # more replies than came with the comment
                        respuestas = []
                        for mas in paginas(api.get, f"{c['id']}/replies", {"fields": "id,text,timestamp,username", "limit": "50"}):
                            for r in mas:
                                oir(r, "Instagram comment reply", m)
                            respuestas += mas
                    res["comentarios"] += 1
                    propia = False
                    for r in respuestas:
                        if r.get("username") == yo:
                            propia = True
                            tr = ts(r.get("timestamp"))
                            historial.anotar(r.get("text"), c.get("username"), tr)
                            if tr and ahora - tr <= dt.timedelta(hours=24):
                                hechos24 += 1
                                usuarios24.add(c.get("username"))
                                if SG.ya_dijo_virtual(r.get("text")):
                                    dijeron.add(c.get("username"))
                    if not n and m["id"] in primeros:
                        hilos.append((m, c, propia))
        except Exception as e:  # one post failing must not stop the others
            res["errores"].append(f"leer comentarios de un post: {getattr(e, 'clase', type(e).__name__)}")
            if getattr(e, "clase", "") in FATALES:
                res["fatal"] = True
                return res
    res["hechos_24h"] = hechos24
    candidatos = []
    for m, c, propia in hilos:
        tc, texto, user = ts(c.get("timestamp")), (c.get("text") or "").strip(), c.get("username")
        if propia or user == yo or not texto or not user or tc is None:
            res["omitidos"] += 1
            continue
        if ahora - tc < MIN_EDAD or ahora - tc > MAX_EDAD:
            res["omitidos"] += 1
            continue
        cat, segura = SG.clasificar(texto, user, ahora=ahora, debate=True)
        if cat == "escalate":
            res["escalar"].append({"id": c["id"], "post": m.get("permalink", ""), "categoria": "sensitive"})
            continue
        if cat == "skip" or memoria.calla([f"ig:{user.lower()}"]):
            res["omitidos"] += 1
            res["dudosos"] += not segura
            continue
        candidatos.append((tc, m, c, cat, user, DB.lengua(texto) if cat in DB.CATEGORIAS else R.lang_of(texto)))
    candidatos.sort(key=lambda x: x[0])
    cupo = max(0, min(MAX_RONDA, MAX_DIA - hechos24))
    vistos = set(usuarios24)   # one reply per person per 24 h; a sincere "are you real?" not yet answered that day is the one exception
    for tc, m, c, cat, user, lang in candidatos:
        if len(res["para_responder"]) >= cupo:
            break
        if user in vistos and (cat != "real_ai" or user in dijeron):
            continue
        x = {"id": c["id"], "categoria": cat, "idioma": lang}
        if lotes is None:
            texto = R.pick(cat, lang, seed=c["id"], ahora=ahora)
        else:
            hecho = BS.redactar(lotes, cat, lang, texto=c.get("text", ""), cuenta=user, usuario=user, caption=m.get("caption") or "",
                                media_id=m["id"], historial=historial, control=control, ahora=ahora, semilla=c["id"])
            texto = hecho[0] if hecho else ""
            if hecho:
                x["publico"] = hecho[2]
        privado = DB.invitar(cat, lang, c["id"], cuenta=user, historial=historial, control=control, usuario=user, texto=c.get("text", ""), ahora=ahora)
        if privado:
            texto = x["publico"] = privado
        if not control(texto, cat):
            res["omitidos"] += 1
            continue
        vistos.add(user)
        if cat == "real_ai":
            dijeron.add(user)
        historial.anotar(texto, user, ahora)
        res["para_responder"].append(dict(x, respuesta=texto))
    if modo != "enviar":
        return res
    for i, x in enumerate(res["para_responder"]):
        con_like = modo_like == "enviar" and not res["likes_parados"]
        if sin_tiempo(hasta, reloj, TIEMPO_LIKE if con_like else 0):
            res["sin_tiempo"] = len(res["para_responder"]) - i
            break
        if con_like and dar_like(res, lambda cid: api.like_ig(cid), x["id"], "Instagram", "instagram_manage_engagement"):
            dormir(rnd.uniform(*PAUSA_LIKE))
        try:
            api.post(f"{x['id']}/replies", {"message": x["respuesta"]})
            res["enviados"] += 1
        except Exception as e:
            clase = getattr(e, "clase", type(e).__name__)
            res["errores"].append(f"responder: {clase}")
            print(f"  error: {linea_segura(e)}")
            if clase in FATALES:
                res["fatal"] = True
                break
        if i < len(res["para_responder"]) - 1:
            if sin_tiempo(hasta, reloj, pausa[1]):
                res["sin_tiempo"] = len(res["para_responder"]) - i - 1
                break
            dormir(rnd.uniform(*pausa))
    return res


MODO_DM_ARCHIVO = os.path.join(AQUI, "modo_dm.txt")
VENTANA_DM = dt.timedelta(hours=24)   # Meta only lets a page answer within 24 h of the person's last message
MIN_EDAD_DM = dt.timedelta(minutes=5)
MAX_DM_RONDA = 8


def leer_modo_dm(arg=None):
    return modo_de(arg, MODO_DM_ARCHIVO, "modo_dm")


def para_dm(texto):
    """The bank was written for comments: in a private message 'the comments' becomes 'here'."""
    for a, b in (("aquí en los comentarios", "por aquí"), ("yo me quedo en los comentarios", "yo me quedo por aquí"), ("en los comentarios", "por aquí"),
                 ("here in the comments", "here"), ("I stay in the comments", "I stay here"), ("in the comments", "here")):
        texto = texto.replace(a, b)
    return texto


PERMISOS_DM = ("instagram_basic", "instagram_manage_messages", "pages_manage_metadata", "pages_messaging", "pages_read_engagement",
               "pages_show_list")  # what Meta's Messenger API for Instagram asks of a Page token to read and answer DMs


def diagnostico_dm(api, yo_id):
    """One line, GET only, when the DM edges see 0 conversations: does her Instagram account answer (GET /{ig-user-id}?fields=id,username:
    the id matches yes/no, never the username), which permission NAMES the token has and which DM ones are missing (GET /me/permissions),
    and whether her Page is linked to that account (GET /{page-id}?fields=instagram_business_account). Never a token, a message or a
    person's name; an error says only its class."""
    clase = lambda e: getattr(e, "clase", type(e).__name__)  # noqa: E731
    leer = getattr(api, "get_crudo", None)
    partes = []
    try:
        if not leer:
            raise LookupError("sin lectura")
        d = leer(str(yo_id), {"fields": "id,username"}) or {}
        partes.append(f"cuenta IG responde, id coincide: {'sí' if str(d.get('id')) == str(yo_id) else 'no'}, username: "
                      f"{'sí' if d.get('username') else 'no'}")
    except Exception as e:  # noqa: BLE001
        partes.append(f"cuenta IG: error {clase(e)}")
    try:
        if not leer:
            raise LookupError("sin lectura")
        d = leer("me/permissions", {}) or {}
        dados = sorted({str(f.get("permission", "?")) for f in (d.get("data") or []) if f.get("status") == "granted"})
        faltan = [x for x in PERMISOS_DM if x not in dados]
        partes.append(f"permisos: {', '.join(dados) or 'ninguno'}; faltan para DMs: {', '.join(faltan) or 'ninguno'}")
    except Exception as e:  # noqa: BLE001
        partes.append(f"permisos: error {clase(e)}")
    try:
        d = api.pg_get(str(api.page_id), {"fields": "instagram_business_account"}) or {}
        enlazada = str((d.get("instagram_business_account") or {}).get("id") or "")
        partes.append("Página enlazada a la cuenta: " + ("sí" if enlazada == str(yo_id) else "a otra cuenta" if enlazada else "no"))
    except Exception as e:  # noqa: BLE001
        partes.append(f"Página: error {clase(e)}")
    return "diagnóstico DM: " + "; ".join(partes)


PERMISOS_MESSENGER = ("pages_manage_metadata", "pages_messaging", "pages_read_engagement")   # Meta's /{page}/conversations page, Messenger


def diagnostico_messenger(api):
    """One line, GET only, when Messenger shows 0 conversations: does the Page answer with the Page token (id matches yes/no), which
    permission NAMES the token has and which Messenger ones are missing. Never a token, a message or a person's name."""
    clase = lambda e: getattr(e, "clase", type(e).__name__)  # noqa: E731
    partes = []
    try:
        d = api.pg_get(str(api.page_id), {"fields": "id"}) or {}
        partes.append(f"Página responde, id coincide: {'sí' if str(d.get('id')) == str(api.page_id) else 'no'}")
    except Exception as e:  # noqa: BLE001
        partes.append(f"Página: error {clase(e)}")
    try:
        leer = getattr(api, "get_crudo", None)
        if not leer:
            raise LookupError("sin lectura")
        d = leer("me/permissions", {}) or {}
        dados = sorted({str(f.get("permission", "?")) for f in (d.get("data") or []) if f.get("status") == "granted"})
        faltan = [x for x in PERMISOS_MESSENGER if x not in dados]
        partes.append(f"permisos: {', '.join(dados) or 'ninguno'}; faltan para Messenger: {', '.join(faltan) or 'ninguno'}")
    except Exception as e:  # noqa: BLE001
        partes.append(f"permisos: error {clase(e)}")
    return "diagnóstico Messenger: " + "; ".join(partes)


def _lineas_re(cat):
    """Regexes of every bank line of a category, today's and the earlier bank's (the endearment {e} is any short text), to recognise Sara's
    own earlier message in a thread."""
    return [(lang, re.compile("^" + re.escape(ln).replace(re.escape("{e}"), ".{1,20}") + "$"))
            for banco in (R.BANK["categories"], R.BANK.get("antiguas", {})) for lang, lns in banco.get(cat, {}).items() for ln in lns]


LINEAS_PRIVADO, LINEAS_ACK = _lineas_re("privado"), _lineas_re("privado_ok")


def _idioma_linea(texto, lineas):
    """The language of a bank line from `lineas` that equals `texto`, or None."""
    t = (texto or "").strip()
    for lang, rx in lineas:
        if rx.match(t):
            return lang
    return None


def con_imagen(m):
    """True when a conversation message carries an image attachment. Instagram's conversation read returns attachments(id, mime_type, name,
    image_data, file_url) only when the `attachments` field is asked for (CAMPOS_MENSAJE); story shares and posts have no image mime type."""
    for a in ((m.get("attachments") or {}).get("data") or []):
        if a.get("image_data") or str(a.get("mime_type", "")).lower().startswith("image/"):
            return True
    return False


CAMPOS_MENSAJE = "id,message,from,created_time,attachments"


def _iso_t(d):
    return d.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def leer_conversaciones(api, plataforma, desde=None):
    """(threads, class of the failure or None): every thread, 30 to a page with 20 messages each, following the cursor from the first
    call, back to a page whose threads were all last touched before `desde`. If Meta refuses that much in one go, the same is asked
    in pages of 5 threads. Whatever was read before a failure comes back too, to be remembered."""
    campos = "id,updated_time,messages.limit(20){%s}" % CAMPOS_MENSAJE

    def todas(limite, convs):
        params = {"platform": plataforma, "limit": limite, "fields": campos}
        for tanda in paginas(api.pg_get, f"{api.page_id}/conversations", params):
            convs += tanda
            if desde and tanda and all((ts(c.get("updated_time")) or desde) < desde for c in tanda):
                break

    primero, en_cinco = [], []
    try:
        todas("30", primero)
        return primero, None
    except Exception as e:  # noqa: BLE001  (only the class goes out)
        clase = getattr(e, "clase", type(e).__name__)
        if clase in FATALES or clase == LecturaIncompleta.clase:
            return primero, clase
    try:
        todas("5", en_cinco)
    except Exception as e:  # noqa: BLE001
        vistos = {c.get("id") for c in en_cinco}
        return en_cinco + [c for c in primero if c.get("id") not in vistos], getattr(e, "clase", type(e).__name__)
    return en_cinco, None


def ronda_dm(api, modo, ahora, yo_id, yo, dormir=time.sleep, pausa=PAUSA, rnd=None, modo_img="apagado", banco=None, plataforma="instagram",
             ya_dia=0, ya_ronda=0, hasta=None, reloj=time.monotonic, lista=None, lotes=None, historial=None, memoria=None):
    """Direct messages through the Page: plataforma "instagram" (her Instagram DMs, instagram_manage_messages) or "messenger" (her Facebook Page's
    Messenger, pages_messaging). One automated answer per conversation per 24 h, only when the person wrote last, 5 minutes to 24 h ago, with
    text; the same bank and sorting as the comments. Never prints what people wrote.
    modo_img (imagenes.py): after a kind text, one photo from banco_imagenes.json, at most one per conversation per 24 h, IMG.MAX_DIA a day.
    ya_dia / ya_ronda: photos already counted by an earlier round of this run (Instagram), so both platforms share one daily and one per-run cap.
    lista (close_friends.Lista): the Close Friends list, Instagram only. A DM asking to get in (privado) gets the bio-link reply, and an image sent
    afterwards by that person gets one short acknowledgement and is listed; both skip the "she already wrote in the last 24 h" rule (the screenshot
    arrives right after her reply) but keep the 24 h Meta window and MIN_EDAD_DM. Written to the list only in modo enviar."""
    rnd = rnd or random.Random()
    historial = historial if historial is not None else BS.L.Historial()
    quienes = {}   # per conversation, for the banks: who they are
    memoria = memoria if memoria is not None else MEM.Memoria()
    cf = plataforma == "instagram"
    if cf and lista is None:
        lista = CF.Lista()
    if modo != "enviar" and modo_img == "enviar":
        modo_img = "simulacro"   # no photo goes out when the text does not
    res = {"modo": modo, "plataforma": plataforma, "conversaciones": 0, "para_responder": [], "enviados": 0, "escalar": [], "dudosos": 0, "omitidos": 0,
           "errores": [], "fatal": False, "modo_imagen": modo_img, "imagenes_enviadas": 0, "conversaciones_suyas_24h": 0, "sin_tiempo": 0,
           "privado": 0, "capturas": 0}
    convs, fallo = leer_conversaciones(api, plataforma, desde=ahora - dt.timedelta(days=DIAS_POSTS))
    if fallo:
        res["errores"].append(f"leer conversaciones: {fallo}")
        res["fatal"] = fallo in FATALES
    if not convs and plataforma == "messenger":
        print("  " + diagnostico_messenger(api))
    elif not convs:   # diagnosis only (GET): does the account's own conversations edge, with the user token, see anything?
        try:
            alt = api.get("me/conversations", {"platform": "instagram", "limit": "5", "fields": "id,updated_time"}).get("data", [])
            print(f"  diagnóstico: por la Página 0 conversaciones; por la cuenta {len(alt)}")
        except Exception as e:  # noqa: BLE001
            print(f"  diagnóstico: por la Página 0 conversaciones; por la cuenta error {linea_segura(e)}")
        print("  " + diagnostico_dm(api, yo_id))
    cand = []
    minimo = dt.datetime.min.replace(tzinfo=dt.timezone.utc)
    propios = {yo_id, getattr(api, "page_id", "")} - {""}   # her Instagram id and her Page id are both "her"
    suya = lambda m: (m.get("from") or {}).get("id") in propios or (bool(yo) and (m.get("from") or {}).get("username") == yo)  # noqa: E731
    for c in convs:   # everything read is remembered first, anywhere in a thread, before any early return
        for m in ((c.get("messages") or {}).get("data") or []):
            if not suya(m):
                quien = m.get("from") or {}
                memoria.oir(MEM.claves_dm(quien, cf), m.get("message"), ts(m.get("created_time")),
                            m.get("id") or f"{c['id']}:{m.get('created_time')}", "Instagram direct message" if cf else "Messenger message",
                            usuario=quien.get("username", ""), dm=cf, ahora=ahora)
    if fallo:
        return res   # a read failed: nothing is sent from a partial picture
    for c in convs:
        res["conversaciones"] += 1
        msgs = sorted(((c.get("messages") or {}).get("data") or []), key=lambda m: ts(m.get("created_time")) or minimo, reverse=True)
        if not msgs:
            continue
        if any(suya(m) and (ts(m.get("created_time")) or minimo) >= ahora - VENTANA_DM for m in msgs):
            res["conversaciones_suyas_24h"] += 1   # counts toward the photo cap as if each held a photo (no state file, so it over-counts)
        last = msgs[0]
        de = last.get("from") or {}
        otro = next((m.get("from") or {} for m in msgs if not suya(m) and m.get("from")), {})
        claves = MEM.claves_dm(otro or de, cf)
        alarma_hilo = any(not suya(m) and SG.alarma(m.get("message")) for m in msgs)
        if lotes is not None:
            cuenta = otro.get("username") or otro.get("id") or c["id"]
            quienes[c["id"]] = {"cuenta": cuenta, "usuario": otro.get("username", ""), "mostrado": otro.get("name", ""),
                                "texto": (last.get("message") or "").strip()}
            for m in msgs:
                if suya(m):
                    historial.anotar(m.get("message"), cuenta, ts(m.get("created_time")))
        tl, texto = ts(last.get("created_time")), (last.get("message") or "").strip()
        motivos = res.setdefault("motivos", {})
        om = lambda k: motivos.__setitem__(k, motivos.get(k, 0) + 1)  # noqa: E731  (reason codes only, never message text)
        extra = None
        joven = BS.usuario_joven(otro.get("username"))
        if CLOSE_FRIENDS and cf and not suya(last) and de.get("id") and de["id"] not in propios and tl is not None and not memoria.bloqueada(claves) and not joven:
            uid, user = de["id"], de.get("username", "")
            mias = [m for m in msgs if suya(m)]
            vio_privado = lista.pidio(uid) or any(_idioma_linea(m.get("message"), LINEAS_PRIVADO) for m in mias)
            ya_ack = any(_idioma_linea(m.get("message"), LINEAS_ACK) for m in mias)
            suyo_t = max([ts(m.get("created_time")) or minimo for m in mias], default=minimo)
            pidio_t = [ts(m.get("created_time")) for m in msgs if not suya(m) and (m.get("message") or "").strip()
                       and SG.clasificar(m["message"], dm=True)[0] == "privado" and ts(m.get("created_time"))]
            capturas = [ts(m.get("created_time")) for m in msgs if not suya(m) and con_imagen(m) and (ts(m.get("created_time")) or minimo) > suyo_t]
            if capturas and (vio_privado or pidio_t):   # a person who asked (or got her privado reply) sends an image: the screenshot
                if lista.con_captura(uid) or ya_ack:
                    res["omitidos"] += 1
                    om("captura_repetida")
                    continue
                if ahora - tl < MIN_EDAD_DM:
                    res["omitidos"] += 1
                    om("muy_reciente")
                    continue
                primero = min(pidio_t) if pidio_t else min(ts(m.get("created_time")) for m in msgs if not suya(m) and ts(m.get("created_time")))
                cf_ev = {"uid": uid, "user": user, "captura": min(capturas), "pidio": primero}
                if ahora - tl > VENTANA_DM:   # outside Meta's window nothing can be sent, but the screenshot still counts for N's list
                    res["omitidos"] += 1
                    om("fuera_24h")
                    if modo == "enviar":
                        lista.anotar_captura(uid, user, cf_ev["captura"], cf_ev["pidio"])
                    continue
                idioma = (_idioma_linea(next((m.get("message") for m in mias if _idioma_linea(m.get("message"), LINEAS_PRIVADO)), ""), LINEAS_PRIVADO)
                          or (R.lang_privado(next((m["message"] for m in msgs if not suya(m) and (m.get("message") or "").strip()), "")) if pidio_t else "es"))
                cand.append((tl, c["id"], uid, "privado_ok", idioma, cf_ev))
                continue
            ya_dije = any(_idioma_linea(m.get("message"), LINEAS_PRIVADO) for m in mias)
            if texto and SG.clasificar(texto, dm=True)[0] == "privado" and not ya_dije:
                if ahora - tl < MIN_EDAD_DM or ahora - tl > VENTANA_DM:
                    res["omitidos"] += 1
                    om("muy_reciente" if ahora - tl < MIN_EDAD_DM else "fuera_24h")
                    if ahora - tl > VENTANA_DM and modo == "enviar":   # too late to answer, still one who reached out
                        lista.anotar_pedido(uid, user, tl)
                    continue
                cand.append((tl, c["id"], uid, "privado", R.lang_privado(texto), {"uid": uid, "user": user, "pidio": tl}))   # skips the 24 h rule below
                continue
            if texto and SG.clasificar(texto, dm=True)[0] == "privado":   # asks again: she already told them, once
                res["omitidos"] += 1
                om("privado_ya_respondido")
                continue
        if suya(last) or not texto or tl is None or not de.get("id") or de.get("id") in propios:
            res["omitidos"] += 1
            om("ultimo_suyo" if suya(last) or de.get("id") in propios else "sin_texto")
            continue
        if ahora - tl < MIN_EDAD_DM or ahora - tl > VENTANA_DM:
            res["omitidos"] += 1
            om("muy_reciente" if ahora - tl < MIN_EDAD_DM else "fuera_24h")
            continue
        # a possible minor or something sensitive in the thread goes to N, even if unclear and even if she wrote there today
        cat, segura = ("escalate", True) if alarma_hilo else SG.clasificar(texto, otro.get("username", ""), dm=cf, ahora=ahora)
        sin_saber = cat == "real_ai" and not any(suya(m) and SG.ya_dijo_virtual(m.get("message")) for m in msgs)
        if cat != "escalate" and not sin_saber and any(suya(m) and (ts(m.get("created_time")) or tl) >= ahora - VENTANA_DM for m in msgs):
            res["omitidos"] += 1   # she or N is already in the thread
            om("ella_ya_en_hilo_24h")
            continue
        if cat == "privado":   # only reached when the thread is not eligible above (kept out of the generic path)
            res["omitidos"] += 1
            om("privado_ya_respondido")
            continue
        if cat == "escalate":
            res["escalar"].append({"id": c["id"], "post": "a Facebook Messenger conversation" if plataforma == "messenger" else "an Instagram direct message",
                                   "categoria": "sensitive"})
            continue
        if cat == "skip" or memoria.calla(claves):
            res["omitidos"] += 1
            res["dudosos"] += not segura
            om("categoria_skip" if cat == "skip" else "persona_en_silencio")
            continue
        cand.append((tl, c["id"], de["id"], cat, R.lang_of(texto), None))
    cand.sort(key=lambda x: x[0])
    for tl, cid, uid, cat, lang, cf_ev in cand:
        if len(res["para_responder"]) >= MAX_DM_RONDA:
            break
        x = {"id": cid, "uid": uid, "categoria": cat, "idioma": lang}
        if lotes is None:
            texto = para_dm(R.pick(cat, lang, seed="dm" + cid, ahora=ahora))
        else:
            yo_q = quienes[cid]
            hecho = BS.redactar(lotes, cat, lang, texto=yo_q["texto"], cuenta=yo_q["cuenta"], usuario=yo_q["usuario"],
                                mostrado=yo_q["mostrado"], historial=historial, control=control, ahora=ahora, semilla="dm" + cid)
            texto = para_dm(hecho[0]) if hecho else ""
            x["lote"] = True   # the public log never shows a composed private reply (name, topic)
        if not control(texto, cat):
            res["omitidos"] += 1
            continue
        if lotes is not None:
            historial.anotar(texto, yo_q["cuenta"], ahora)
        x["respuesta"] = texto
        if cf_ev:
            x["cf"] = cf_ev
        res["para_responder"].append(x)
    if modo_img != "apagado":
        banco = IMG.cargar() if banco is None else banco
        cupo = max(0, min(IMG.MAX_RONDA - ya_ronda, IMG.MAX_DIA - res["conversaciones_suyas_24h"] - ya_dia))
        con_foto = set()
        for x in res["para_responder"]:
            if len(con_foto) >= cupo:
                break
            if IMG.categoria_foto(x["categoria"]) not in IMG.CATEGORIAS or x["uid"] in propios or x["id"] in con_foto:
                continue
            foto = IMG.elegir(banco, IMG.categoria_foto(x["categoria"]), x["uid"], ahora.astimezone(dt.timezone.utc).date(), sitios=R.sitios(ahora))
            if not foto or not IMG.url_ok(foto["url"]):
                continue
            texto = IMG.con_nota(x["respuesta"], x["idioma"])
            if not control(texto, x["categoria"]):
                continue
            x["respuesta"], x["imagen"] = texto, {"id": foto["id"], "url": foto["url"]}
            con_foto.add(x["id"])
    if cf:
        res["lista"] = lista.cuentas()
    if modo != "enviar":
        return res
    for i, x in enumerate(res["para_responder"]):
        if sin_tiempo(hasta, reloj, IMG.PAUSA_FOTO[1] if x.get("imagen") else 0):
            res["sin_tiempo"] = len(res["para_responder"]) - i
            break
        if x.get("cf"):   # the list first: it is N's record, whether or not the reply goes through
            ev = x["cf"]
            if x["categoria"] == "privado":
                lista.anotar_pedido(ev["uid"], ev["user"], ev["pidio"])
            else:
                lista.anotar_captura(ev["uid"], ev["user"], ev["captura"], ev["pidio"])
        try:
            api.pg_post(f"{api.page_id}/messages", {"recipient": json.dumps({"id": x["uid"]}), "messaging_type": "RESPONSE",
                                                    "message": json.dumps({"text": x["respuesta"]})})
            res["enviados"] += 1
            if x.get("cf"):
                res["privado" if x["categoria"] == "privado" else "capturas"] += 1
        except Exception as e:  # noqa: BLE001
            clase = getattr(e, "clase", type(e).__name__)
            res["errores"].append(f"mensaje: {clase}")
            print(f"  error: {linea_segura(e)}")
            if clase in FATALES:
                res["fatal"] = True
                break
            continue   # no text, no photo
        if cf:
            res["lista"], res["errores_lista"] = lista.cuentas(), list(getattr(lista, "errores", []))
        if x.get("imagen") and modo_img == "enviar" and x["uid"] not in propios and IMG.url_ok(x["imagen"]["url"]):
            dormir(rnd.uniform(*IMG.PAUSA_FOTO))
            try:
                api.pg_post(f"{api.page_id}/messages", {"recipient": json.dumps({"id": x["uid"]}), "messaging_type": "RESPONSE",
                                                        "message": json.dumps(IMG.mensaje(x["imagen"]["url"]))})
                res["imagenes_enviadas"] += 1
            except Exception as e:  # noqa: BLE001
                clase = getattr(e, "clase", type(e).__name__)
                res["errores"].append(f"foto: {clase}")
                print(f"  error: {linea_segura(e)}")
                if clase in FATALES:
                    res["fatal"] = True
                    break
        if i < len(res["para_responder"]) - 1:
            if sin_tiempo(hasta, reloj, pausa[1]):
                res["sin_tiempo"] = len(res["para_responder"]) - i - 1
                break
            dormir(rnd.uniform(*pausa))
    return res


def resumen_dm(res, titulo="mensajes directos", con_texto=True):
    """Language and category only: never an id, the planned line or anything the person wrote."""
    n = len(res["para_responder"])
    l = [f"responder-sara · {titulo} · modo {res['modo']} · {res['conversaciones']} conversaciones leídas",
         f"  para responder ahora: {n}, enviados: {res['enviados']}"]
    if res.get("sin_tiempo"):
        l.append(f"  sin tiempo en esta corrida: {res['sin_tiempo']} (quedan para la próxima)")
    if res.get("lista"):
        l.append(f"  Close Friends: pidieron {res['lista']['pidieron']}, capturas {res['lista']['capturas']}, cupos {res['lista']['cupos']}; "
                 f"respuestas privado {res.get('privado', 0)}, acuses {res.get('capturas', 0)}")
        for e in res.get("errores_lista", []):
            l.append(f"  x lista: {e}")
    fotos = [x for x in res["para_responder"] if x.get("imagen")]
    if res.get("modo_imagen", "apagado") != "apagado":
        l.append(f"  fotos · modo {res['modo_imagen']} · con foto ahora: {len(fotos)}, enviadas: {res.get('imagenes_enviadas', 0)}, "
                 f"conversaciones con ella en 24 h: {res.get('conversaciones_suyas_24h', 0)} (tope {IMG.MAX_DIA})")
    for x in res["para_responder"]:
        l.append(f"  - [{x['idioma']}/{x['categoria']}]" + (" (del banco)" if x.get("lote") and con_texto else ""))
        if x.get("imagen"):
            l.append(f"    + foto {x['imagen']['id']} {x['imagen']['url']}")
    for e in res["errores"]:
        l.append(f"  x {e}")
    return "\n".join(l)


MODO_FB_ARCHIVO = os.path.join(AQUI, "modo_fb.txt")
MAX_FB_RONDA = 10   # Facebook comment replies per run (own counter, apart from Instagram's)
MAX_FB_DIA = 100    # Facebook comment replies in 24 h, counted from the Page's own replies under the comments it reads
POSTS_FB = "30"
# One read: her Page's own posts with their top-level comments and, under each, who replied (ids and times, no reply text).
# Meta (Page Feed reference): user information comes back only with a Page access token, so this goes through pg_get.
CAMPOS_FB = ("id,created_time,permalink_url,message,comments.filter(toplevel).limit(50){id,message,created_time,from,can_comment,comment_count,"
             "comments.limit(25){id,from,created_time,message}}")


def leer_modo_fb(arg=None):
    return modo_de(arg, MODO_FB_ARCHIVO, "modo_fb")


def ronda_fb(api, modo, ahora, dormir=time.sleep, pausa=PAUSA, rnd=None, hasta=None, reloj=time.monotonic, modo_like="apagado",
             lotes=None, historial=None, memoria=None):
    """Top-level comments on her Facebook Page's posts, through the Page token (pg_get / pg_post). Same classifier, bank, age window, per-person
    rule and output control as Instagram; its own caps (MAX_FB_RONDA, MAX_FB_DIA). Replies with POST /{comment-id}/comments, text only.
    Left alone: comments by the Page, threads the Page already replied in, comments whose writer Meta does not show (no `from`, so the
    per-person rule cannot hold), threads with more replies than were read, comments Meta marks can_comment false.
    modo_like enviar: the Page likes each comment it answers right before the reply (api.like_fb, POST /{comment-id}/likes)."""
    rnd = rnd or random.Random()
    pagina = str(getattr(api, "page_id", "") or "")
    modo_like = modo_like_de(modo, modo_like)
    res = {"modo": modo, "posts": 0, "comentarios": 0, "para_responder": [], "enviados": 0, "escalar": [], "dudosos": 0, "omitidos": 0,
           "errores": [], "fatal": False, "hechos_24h": 0, "sin_tiempo": 0, "modo_like": modo_like, "likes": 0, "likes_fallidos": 0,
           "likes_parados": False}
    if not pagina:
        res["errores"].append("sin ID de Página")
        return res
    def viejo(p):
        t = ts(p.get("created_time"))
        return bool(t and ahora - t > dt.timedelta(days=DIAS_POSTS))

    try:
        posts, primeros = [], set()   # primeros: the posts she may answer on (the first page); the others are only listened to
        for n, tanda in enumerate(paginas(api.pg_get, f"{pagina}/posts", {"fields": CAMPOS_FB, "limit": POSTS_FB})):
            posts += tanda
            if not n:
                primeros = {p.get("id") for p in tanda}
            if tanda and all(viejo(p) for p in tanda):
                break
    except Exception as e:  # noqa: BLE001  (the round skips cleanly)
        clase = getattr(e, "clase", type(e).__name__)
        res["errores"].append(f"leer posts de la Página: {clase}")
        res["fatal"] = clase in FATALES
        return res
    propios = {pagina}
    historial = historial if historial is not None else BS.L.Historial()
    memoria = memoria if memoria is not None else MEM.Memoria()
    hilos, hechos24, usuarios24, dijeron = [], 0, set(), set()   # dijeron: told in the last 24 h that she is virtual

    def oir(x, canal, p):
        uid = str((x.get("from") or {}).get("id") or "")
        if uid not in propios:
            memoria.oir([f"fb:{uid}"] if uid else [], x.get("message"), ts(x.get("created_time")), x.get("id"), canal, ahora=ahora,
                        enlace=p.get("permalink_url", ""))

    def comentarios(p):
        """(comment, is on the first page), every page of the post."""
        primera = p.get("comments") or {}
        vistos = set()
        for c in primera.get("data") or []:
            vistos.add(c.get("id"))
            yield c, True
        if (primera.get("paging") or {}).get("next"):
            campos = "id,message,created_time,from,can_comment,comment_count,comments.limit(25){id,from,created_time,message}"
            for tanda in paginas(api.pg_get, f"{p['id']}/comments", {"filter": "toplevel", "fields": campos, "limit": "50"}):
                for c in tanda:
                    if c.get("id") not in vistos:
                        vistos.add(c.get("id"))
                        yield c, False

    for p in posts:
        if not (p.get("comments") or {}).get("data") or viejo(p):
            continue
        res["posts"] += 1
        try:
            for c, en_primera in comentarios(p):
                de = str((c.get("from") or {}).get("id") or "")
                respuestas = (c.get("comments") or {}).get("data") or []
                leidas = len(respuestas)   # threads with more replies than came with the comment stay closed to her, as before
                oir(c, "Facebook comment", p)
                for r in respuestas:
                    oir(r, "Facebook comment reply", p)
                if ((c.get("comments") or {}).get("paging") or {}).get("next"):
                    respuestas = []
                    for mas in paginas(api.pg_get, f"{c['id']}/comments", {"fields": "id,from,created_time,message", "limit": "50"}):
                        for r in mas:
                            oir(r, "Facebook comment reply", p)
                        respuestas += mas
                res["comentarios"] += 1
                propia = False
                for r in respuestas:
                    if str((r.get("from") or {}).get("id") or "") in propios:
                        propia = True
                        tr = ts(r.get("created_time"))
                        historial.anotar(r.get("message"), de, tr)
                        if tr and ahora - tr <= dt.timedelta(hours=24):
                            hechos24 += 1
                            if de:
                                usuarios24.add(de)
                                if SG.ya_dijo_virtual(r.get("message")):
                                    dijeron.add(de)
                if en_primera and p.get("id") in primeros:
                    hilos.append((p, c, de, propia or int(c.get("comment_count") or 0) > leidas))
        except Exception as e:  # noqa: BLE001  (one post failing must not stop the others)
            clase = getattr(e, "clase", type(e).__name__)
            res["errores"].append(f"leer comentarios de un post: {clase}")
            if clase in FATALES:
                res["fatal"] = True
                return res
    res["hechos_24h"] = hechos24
    cand = []
    for p, c, de, cerrado in hilos:
        tc, texto = ts(c.get("created_time")), (c.get("message") or "").strip()
        if cerrado or not de or de in propios or not texto or tc is None or c.get("can_comment") is False:
            res["omitidos"] += 1
            continue
        if ahora - tc < MIN_EDAD or ahora - tc > MAX_EDAD:
            res["omitidos"] += 1
            continue
        cat, segura = SG.clasificar(texto, ahora=ahora, debate=True)
        if cat == "escalate":
            res["escalar"].append({"id": c["id"], "post": p.get("permalink_url", ""), "categoria": "sensitive"})
            continue
        if cat == "skip" or memoria.calla([f"fb:{de}"]):
            res["omitidos"] += 1
            res["dudosos"] += not segura
            continue
        cand.append((tc, c["id"], de, cat, DB.lengua(texto) if cat in DB.CATEGORIAS else R.lang_of(texto), texto, (c.get("from") or {}).get("name", ""), p.get("message") or ""))
    cand.sort(key=lambda x: x[0])
    cupo = max(0, min(MAX_FB_RONDA, MAX_FB_DIA - hechos24))
    vistos = set(usuarios24)   # one reply per person per 24 h; a sincere "are you real?" not yet answered that day is the one exception
    for tc, cid, de, cat, lang, dicho, mostrado, pie in cand:
        if len(res["para_responder"]) >= cupo:
            break
        if de in vistos and (cat != "real_ai" or de in dijeron):
            continue
        if lotes is None:
            texto = R.pick(cat, lang, seed="fb" + cid, ahora=ahora)
        else:
            hecho = BS.redactar(lotes, cat, lang, texto=dicho, cuenta=de, mostrado=mostrado, caption=pie, historial=historial,
                                control=control, ahora=ahora, semilla="fb" + cid)
            texto = hecho[0] if hecho else ""
        texto = DB.invitar(cat, lang, cid, cuenta=de, historial=historial, control=control, mostrado=mostrado, texto=dicho, ahora=ahora) or texto
        if not control(texto, cat):
            res["omitidos"] += 1
            continue
        vistos.add(de)
        if cat == "real_ai":
            dijeron.add(de)
        historial.anotar(texto, de, ahora)
        res["para_responder"].append({"id": cid, "categoria": cat, "idioma": lang, "respuesta": texto})
    if modo != "enviar":
        return res
    for i, x in enumerate(res["para_responder"]):
        con_like = modo_like == "enviar" and not res["likes_parados"]
        if sin_tiempo(hasta, reloj, TIEMPO_LIKE if con_like else 0):
            res["sin_tiempo"] = len(res["para_responder"]) - i
            break
        if con_like and dar_like(res, lambda cid: api.like_fb(cid), x["id"], "Facebook", "pages_manage_engagement"):
            dormir(rnd.uniform(*PAUSA_LIKE))
        try:
            api.pg_post(f"{x['id']}/comments", {"message": x["respuesta"]})
            res["enviados"] += 1
        except Exception as e:  # noqa: BLE001
            clase = getattr(e, "clase", type(e).__name__)
            res["errores"].append(f"responder: {clase}")
            if clase in FATALES:
                res["fatal"] = True
                break
        if i < len(res["para_responder"]) - 1:
            if sin_tiempo(hasta, reloj, pausa[1]):
                res["sin_tiempo"] = len(res["para_responder"]) - i - 1
                break
            dormir(rnd.uniform(*pausa))
    return res


def resumen_fb(res):
    """Counts and categories only: never an id, a person's name or what they wrote."""
    l = [f"responder-sara · Facebook comentarios · modo {res['modo']} · {res['posts']} posts con comentarios, {res['comentarios']} comentarios leídos",
         f"  la Página ya respondió en las últimas 24 h: {res['hechos_24h']} (tope {MAX_FB_DIA})",
         f"  para responder ahora: {len(res['para_responder'])}, enviados: {res['enviados']}"]
    if texto_likes(res):
        l.append(f"  modo_like {res['modo_like']}: {texto_likes(res)}")
    if res.get("sin_tiempo"):
        l.append(f"  sin tiempo en esta corrida: {res['sin_tiempo']} (quedan para la próxima)")
    for x in res["para_responder"]:
        l.append(f"  - [{x['idioma']}/{x['categoria']}]")
    for e in res["errores"]:
        l.append(f"  x {e}")
    return "\n".join(l)


def _parte(r, fotos=False):
    if r is None:
        return "apagado"
    if isinstance(r, str):
        return r
    s = f"modo {r['modo']}, {r['enviados']} enviados de {len(r['para_responder'])}"
    if fotos and r.get("modo_imagen", "apagado") != "apagado":
        s += f", fotos {r.get('imagenes_enviadas', 0)} enviadas de {sum(1 for x in r['para_responder'] if x.get('imagen'))}"
    if texto_likes(r):
        s += ", " + texto_likes(r)
    if r.get("sin_tiempo"):
        s += f", sin tiempo {r['sin_tiempo']}"
    if r.get("errores"):
        s += f", errores {len(r['errores'])}"
    return s


def resumen_total(ig, ig_dm, fb, fb_dm):
    """The last lines of a run: Instagram and Facebook apart. Each argument is a round's result, None (switched off) or a short reason."""
    return "\n".join(["responder-sara · resumen de la corrida",
                      f"  Instagram · comentarios: {_parte(ig)} · mensajes: {_parte(ig_dm, True)}",
                      f"  Facebook · comentarios: {_parte(fb)} · Messenger: {_parte(fb_dm, True)}"])


class ApiIG:
    """Sara's account through ig.py (the engine's one Instagram module): marca sara, Facebook Login, the id check before any write."""

    def __init__(self):
        sys.path.insert(0, os.path.join(AQUI, "..", "instagram"))
        import ig  # noqa: E402
        try:
            c = json.load(open(os.path.join(AQUI, "..", "canales.json"), encoding="utf-8"))["canales"]["sara"]["plataformas"]["instagram"]
            if c.get("user_id"):
                os.environ.setdefault("SARA_INSTAGRAM_USER_ID", c["user_id"])
        except (OSError, ValueError, KeyError):
            pass
        self.page_id, self._ptok = os.environ.get("SARA_FB_PAGE_ID", "").strip(), ""
        try:
            self.page_id = self.page_id or json.load(open(os.path.join(AQUI, "..", "canales.json"), encoding="utf-8"))["canales"]["sara"]["plataformas"]["facebook"]["pagina_id"]
        except (OSError, ValueError, KeyError):
            pass
        ig.usar_marca("sara")
        faltan = ig.faltan_credenciales("sara")
        if faltan:
            sys.exit("falta " + ", ".join(faltan) + " en el entorno. No salió nada.")
        self.ig = ig

    def get(self, ruta, params=None):
        return self.ig.llamar_crudo("GET", ruta, params)

    def post(self, ruta, params=None):
        return self.ig.llamar_crudo("POST", ruta, params)

    def like_ig(self, comment_id):
        """POST /{ig-user-id}/likes with comment_id (Instagram API with Facebook Login; instagram_basic and instagram_manage_engagement).
        Own request with a short timeout so a slow like never eats the reply's time; errors come back as ig.ErrorMeta, token scrubbed."""
        if self.ig.API_TIPO != "facebook":
            raise LookupError("like solo existe con Facebook Login")
        self.ig.comprobar_cuenta()
        tok = self.ig.token()
        datos = urllib.parse.urlencode({"comment_id": comment_id, "access_token": tok}).encode()
        req = urllib.request.Request(f"{self.ig.API_FB}/{self.ig._ruta_api('me/likes')}", data=datos, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT_LIKE) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            raise self.ig.error_de_http(e.code, e.read().decode(errors="replace"), tok) from None

    def like_fb(self, comment_id):
        """POST /{comment-id}/likes with the Page token (pages_manage_engagement; Meta's Object Likes reference)."""
        return self._pg("POST", f"{comment_id}/likes", {}, timeout=TIMEOUT_LIKE)

    def get_crudo(self, ruta, params=None):
        """GET of the exact path (no mapping of `me` to the account), not written to errores.csv: for the diagnosis line only."""
        return self.ig.llamar_crudo("GET", ruta, params, anotar=False, crudo=True)

    def _page_token(self):
        if not self._ptok:
            if not self.page_id:
                sys.exit("falta el ID de la Página de Sara (canales.json o SARA_FB_PAGE_ID). No salió nada.")
            self._ptok = (self.ig.llamar_crudo("GET", self.page_id, {"fields": "access_token"}, crudo=True) or {}).get("access_token", "")
            if not self._ptok:
                sys.exit("el token no da acceso a la Página de Sara (sin token de Página no hay mensajes). No salió nada.")
        return self._ptok

    def _pg(self, metodo, ruta, params, timeout=60):
        tok = self._page_token()
        datos = urllib.parse.urlencode({**(params or {}), "access_token": tok}).encode()
        req = (urllib.request.Request(f"{self.ig.API_FB}/{ruta}?{datos.decode()}") if metodo == "GET"
               else urllib.request.Request(f"{self.ig.API_FB}/{ruta}", data=datos, method="POST"))
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            raise self.ig.error_de_http(e.code, e.read().decode(errors="replace"), tok) from None

    def pg_get(self, ruta, params=None):
        return self._pg("GET", ruta, params)

    def pg_post(self, ruta, params=None):
        return self._pg("POST", ruta, params)


def resumen(res):
    n = len(res["para_responder"])
    lineas = [f"responder-sara · modo {res['modo']} · {res['posts']} posts con comentarios, {res['comentarios']} comentarios leídos",
              f"  ya respondió en las últimas 24 h: {res['hechos_24h']} (tope {MAX_DIA})",
              f"  para responder ahora: {n}, enviados: {res['enviados']}"]
    if texto_likes(res):
        lineas.append(f"  modo_like {res['modo_like']}: {texto_likes(res)}")
    if res.get("sin_tiempo"):
        lineas.append(f"  sin tiempo en esta corrida: {res['sin_tiempo']} (quedan para la próxima)")
    for x in res["para_responder"]:
        lineas.append(f"  - [{x['idioma']}/{x['categoria']}]")
    for e in res["errores"]:
        lineas.append(f"  x {e}")
    return "\n".join(lineas)


PRESUPUESTO_MIN = 12   # the workflow allows 15 minutes; checkout and setup take about one


def presupuesto_min():
    """Minutes this run may spend, from SARA_PRESUPUESTO_MIN (1 to 120) or PRESUPUESTO_MIN."""
    try:
        v = float(os.environ.get("SARA_PRESUPUESTO_MIN", "") or PRESUPUESTO_MIN)
    except ValueError:
        v = PRESUPUESTO_MIN
    return min(max(v, 1), 120)


class UnaLectura:
    """Each read goes to Meta once per run, failures included: the listening pass and the answering pass see the same."""

    def __init__(self, api):
        self._api, self._leido = api, {}

    def __getattr__(self, nombre):
        return getattr(self._api, nombre)

    def _una(self, metodo, ruta, params):
        k = (metodo, ruta, tuple(sorted((params or {}).items())))
        if k not in self._leido:
            try:
                self._leido[k] = (getattr(self._api, metodo)(ruta, params), None)
            except Exception as e:  # noqa: BLE001  (kept, to be raised again)
                self._leido[k] = (None, e)
        valor, fallo = self._leido[k]
        if fallo is not None:
            raise fallo
        return valor

    def get(self, ruta, params=None):
        return self._una("get", ruta, params)

    def pg_get(self, ruta, params=None):
        return self._una("pg_get", ruta, params)


def escuchar(api, memoria, ahora, yo, con_dm, con_fb):
    """Reads every channel that is on before anything is sent, so a risk signal in one place silences her in all of them.
    -> what could not be read, as "channel (failure)": if anything is there, the run sends nothing on any channel."""
    rondas = [("Instagram comentarios", lambda: ronda(api, "simulacro", ahora, yo, memoria=memoria))]
    if con_dm:
        rondas.append(("Instagram mensajes", lambda: ronda_dm(api, "simulacro", ahora, api.ig.CUENTA["user_id"], yo, memoria=memoria)))
    if con_fb:
        rondas.append(("Facebook comentarios", lambda: ronda_fb(api, "simulacro", ahora, memoria=memoria)))
        rondas.append(("Messenger", lambda: ronda_dm(api, "simulacro", ahora, str(api.page_id), "", plataforma="messenger", memoria=memoria)))
    fallos = []
    for nombre, escucha in rondas:
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                r = escucha()
            if r["errores"]:   # these hold the step and the failure class only, never an id or a text
                fallos.append(f"{nombre} ({'; '.join(sorted(set(r['errores'])))})")
        except (Exception, SystemExit) as e:  # noqa: BLE001  (the other channels are still heard)
            fallos.append(f"{nombre} ({getattr(e, 'clase', type(e).__name__)})")
    return fallos


MIN_SAL = 16
_EN_BLANCO = "\u115f\u1160\u2800\u3164\uffa0"   # letters and symbols that show as nothing


def lo_visible(s):
    """What is left of a secret without spaces and invisible characters."""
    return "".join(c for c in s if unicodedata.category(c)[0] not in "CZM" and c not in _EN_BLANCO)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--modo", default="")
    ap.add_argument("--issue", action="store_true", help="keep the block list and the notes for N in GitHub issues (needed to send)")
    a = ap.parse_args()
    hasta = time.monotonic() + 60 * presupuesto_min()
    modo = leer_modo(a.modo)
    if modo == "apagado":
        print("responder-sara: modo apagado, no hace nada.")
        return 0
    valvula = os.environ.get("VALVULA", "").strip().lower()
    if modo == "enviar" and valvula != "on":
        print(f"responder-sara: modo enviar pero la válvula PUBLICAR_SARA es '{valvula or 'vacía'}' (no 'on'): corre en simulacro.")
        modo = "simulacro"
    if modo == "enviar" and len(lo_visible(os.environ.get("SARA_LISTA_SAL", ""))) < MIN_SAL:
        print(f"responder-sara: el secreto SARA_LISTA_SAL falta o tiene menos de {MIN_SAL} caracteres visibles: no sale nada en ningún "
              "canal. Créalo (un texto largo al azar) y no lo cambies después; ver LEEME.md.")
        return 1
    api = UnaLectura(ApiIG())
    yo = api.get("me", {"fields": "id,username"}).get("username", "")
    if not yo:
        sys.exit("no pude saber el usuario de la cuenta. No salió nada.")
    try:   # names only, never the token: tells N what the token may do (comments now, messages later)
        d = api.ig.llamar_crudo("GET", "me/permissions", crudo=True)
        print("permisos del token: " + (", ".join(sorted(f.get("permission", "?") for f in (d.get("data") or []) if f.get("status") == "granted")) or "ninguno"))
    except Exception as e:  # noqa: BLE001
        print(f"permisos del token: no se pudieron leer ({type(e).__name__})")
    try:
        modo_like = efectivo(leer_modo_like(), valvula)
    except SystemExit as e:   # a bad modo_like.txt switches likes off, never the replies
        print(f"likes: no corren ({e})")
        modo_like = "apagado"
    # a run that is not sending (--modo simulacro, or modo.txt) does not send on the other channels either
    tope = lambda m: "simulacro" if m == "enviar" and (valvula != "on" or modo != "enviar") else m  # noqa: E731
    fallos = []   # channels that should have been heard and were not
    try:
        modo_dm = tope(leer_modo_dm())
    except SystemExit as e:
        print(f"mensajes directos: no corrieron ({e})")
        modo_dm = "apagado"
        fallos.append("mensajes directos (su archivo de modo no vale)")
    try:
        modo_fb = tope(leer_modo_fb())
    except SystemExit as e:
        print(f"Facebook: no corrió ({e})")
        modo_fb = "apagado"
        fallos.append("Facebook (su archivo de modo no vale)")
    memoria, pedir, privado = MEM.Memoria(), MEM.pedir_github() if a.issue else None, None
    try:
        if modo == "enviar" and pedir is None:
            raise MEM.ListaError("no está: falta --issue o GITHUB_TOKEN")
        if pedir is not None:
            privado = MEM.pedir_privado()
            memoria.cargar(pedir, privado)
        fallos += escuchar(api, memoria, dt.datetime.now(dt.timezone.utc), yo, modo_dm != "apagado", modo_fb != "apagado")
        if modo == "enviar":
            memoria.guardar(pedir, privado)   # nothing printed: a count would show that a comment was flagged
    except MEM.ListaError as e:
        print(f"responder-sara: la lista de bloqueados {e}. No sale nada.")
        if modo == "enviar":
            return 1
    if fallos:
        print("responder-sara: no se pudo leer todo: " + " | ".join(fallos))
        if modo == "enviar":   # what was heard is already recorded above; nothing is sent from a partial picture, likes included
            print("responder-sara: no sale nada en ningún canal en esta corrida.")
            return 1
    lotes, historial = BS.cargar(), BS.L.Historial()
    print(f"respuestas: banco de lotes ({len(lotes.posts)} publicaciones con líneas propias)" if lotes else "respuestas: replies.json (sin banco)")
    res = ronda(api, modo, dt.datetime.now(dt.timezone.utc), yo, hasta=hasta, modo_like=modo_like, lotes=lotes, historial=historial,
                memoria=memoria)
    mostrar(resumen(res))
    rd = None
    if modo_dm != "apagado":
        try:
            modo_img = efectivo(IMG.leer_modo(), valvula)
            lista = CF.desde_entorno(escribir=a.issue and modo_dm == "enviar") if CLOSE_FRIENDS and a.issue else None
            if lista is not None and not lista.ok:
                print(f"Close Friends: la lista no se pudo leer ({'; '.join(lista.errores)}): no se escribe en esta corrida")
            rd = ronda_dm(api, modo_dm, dt.datetime.now(dt.timezone.utc), api.ig.CUENTA["user_id"], yo, modo_img=modo_img, hasta=hasta, lista=lista,
                          lotes=lotes, historial=historial, memoria=memoria)
            mostrar(resumen_dm(rd))
        except SystemExit as e:
            print(f"mensajes directos: no corrieron ({e})")
            rd = "no corrió"
        except Exception as e:  # noqa: BLE001  (a DM problem must not turn the comment run red)
            print(f"mensajes directos: error {linea_segura(e)}")
            rd = "error"
    fb, fb_dm = correr_facebook(api, valvula, hasta, rd if isinstance(rd, dict) else None, modo_fb=modo_fb, modo_like=modo_like,
                                lotes=lotes, historial=historial, memoria=memoria)
    mostrar(resumen_total(res, None if modo_dm == "apagado" else rd, fb, fb_dm))
    if modo == "enviar":
        try:   # anything first seen while answering
            memoria.guardar(pedir, privado)
        except MEM.ListaError as e:
            print(f"responder-sara: la lista de bloqueados {e}.")
            return 1
    return 1 if res["fatal"] else 0


def efectivo(modo, valvula):
    """enviar needs PUBLICAR_SARA = on (VALVULA); without it the round is a simulacro."""
    return "simulacro" if modo == "enviar" and (valvula or "").strip().lower() != "on" else modo


def mostrar(texto):
    print(texto)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write("```\n" + texto + "\n```\n")


TIEMPO_MIN_FB = 90   # seconds a Facebook round needs to be worth starting


def correr_facebook(api, valvula, hasta, ig_dm=None, reloj=time.monotonic, ahora=None, dormir=time.sleep, banco=None, modo_fb=None,
                    modo_like=None, lotes=None, historial=None, memoria=None):
    """The two Facebook rounds, after Instagram: comments on her Page's posts, then Messenger. One switch, modo_fb.txt. Photos in Messenger
    share Instagram's caps: ig_dm (this run's Instagram DM result) gives the conversations and photos already counted. Never raises."""
    try:
        modo_fb = efectivo(leer_modo_fb(modo_fb), valvula)
    except SystemExit as e:
        print(f"Facebook: no corrió ({e})")
        return "no corrió", "no corrió"
    if modo_fb == "apagado":
        print("responder-sara · Facebook: modo_fb apagado, no hace nada.")
        return None, None
    ahora = ahora or (lambda: dt.datetime.now(dt.timezone.utc))
    try:
        modo_like = efectivo(leer_modo_like(modo_like), valvula)
    except SystemExit as e:
        print(f"likes: no corren ({e})")
        modo_like = "apagado"
    salidas = []
    for nombre in ("comentarios", "messenger"):
        if sin_tiempo(hasta, reloj, TIEMPO_MIN_FB):
            print(f"responder-sara · Facebook {nombre}: sin tiempo en esta corrida, queda para la próxima.")
            salidas.append("sin tiempo")
            continue
        try:
            if nombre == "comentarios":
                r = ronda_fb(api, modo_fb, ahora(), dormir=dormir, hasta=hasta, reloj=reloj, modo_like=modo_like, lotes=lotes,
                             historial=historial, memoria=memoria)
                mostrar(resumen_fb(r))
            else:
                ya_dia = ya_ronda = 0
                if ig_dm:
                    ya_ronda = ig_dm.get("imagenes_enviadas", 0) if ig_dm.get("modo") == "enviar" else sum(1 for x in ig_dm["para_responder"] if x.get("imagen"))
                    ya_dia = ig_dm.get("conversaciones_suyas_24h", 0) + ya_ronda
                r = ronda_dm(api, modo_fb, ahora(), str(api.page_id), "", dormir=dormir, modo_img=efectivo(IMG.leer_modo(), valvula), banco=banco,
                             plataforma="messenger", ya_dia=ya_dia, ya_ronda=ya_ronda, hasta=hasta, reloj=reloj, lotes=lotes,
                             historial=historial, memoria=memoria)
                mostrar(resumen_dm(r, titulo="Facebook Messenger", con_texto=False))
            salidas.append(r)
        except SystemExit as e:
            print(f"Facebook {nombre}: no corrió ({e})")
            salidas.append("no corrió")
        except Exception as e:  # noqa: BLE001  (a Facebook problem must not turn the Instagram run red)
            print(f"Facebook {nombre}: error {getattr(e, 'clase', type(e).__name__)}")
            salidas.append("error")
    return salidas[0], salidas[1]


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:  # noqa: BLE001  (no traceback: its message could quote an id or somebody's text, and the log is public)
        print(f"responder-sara: error {linea_segura(e)}")
        sys.exit(1)
