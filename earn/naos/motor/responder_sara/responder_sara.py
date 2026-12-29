#!/usr/bin/env python3
"""responder_sara.py: Sara answers the comments on her own posts (N, 16-dic-2026: "have her start answering ... now",
"do whatever you have to so she answers").

What it does, in one pass (the workflow runs it every 30 minutes):
  1. reads her recent posts and their top-level comments (Instagram Graph API, Facebook Login, SARA_INSTAGRAM_TOKEN),
  2. sorts each comment (amplio.py) and puts together a line in the commenter's language (voz.py: a line of the bank and, most times,
     one light question; "are you real / AI" always gets the truth),
  3. posts the reply under the comment (POST /{comment-id}/replies), or only prints it in simulacro mode.

No model reads or writes anything here: every line comes from text written ahead of time, so a comment cannot instruct it. The line is
composed by banco_sara.py from the batch banks in motor/lotes/ (name, post, topic, hour, place, returning; no repeats), and falls back to
replies.json when the bank has nothing fit or cannot be read.
It never follows, never mentions anyone, and answers a thread once more at most, when that same person wrote back. It likes each comment it answers, right before the reply
(N, 16 Dec 2026: "darle like a todos los comentarios que responde"; switch modo_like.txt, see dar_like). DMs: ronda_dm below (text, and one photo from
imagenes.py when modo_imagen.txt allows it).

Modes (earn/naos/motor/responder_sara/modo.txt, or --modo):  apagado | simulacro | enviar
  apagado    does nothing.
  simulacro  reads for real, prints what it would answer, posts nothing.
  enviar     posts. It falls back to simulacro if the repo variable PUBLICAR_SARA (N's valve for Sara) is not "on".

Limits (code, not prompt): comments written 10 minutes to 21 days ago, newest first; at most 10 per run, 100 per 24 h and 3 per person per
24 h (counted from her own replies on Instagram). Private messages: ronda_dm. 20 to 60 seconds between answers.

What she may answer: amplio.py, for every channel, risk signals first (seguro.py). Danger to the person gets one fixed help message, in
private only; any other risk no reply; both, nothing more ever (memoria.py). What it does not understand silences that message. Every
channel is read before anything is sent, comments over every page of the last 90 days, and nothing is sent if any read fails, if the
notes cannot be read or written, if the brake is on (freno.py), or if SARA_LISTA_SAL is missing or shorter than 16 characters. Notes for
N: to the private repository (SARA_NOTAS_REPO and SARA_NOTAS_TOKEN) when set; without it only flags from private messages are noted in this
one, and a flag from a comment writes nothing. The public log shows what was read and sent and counts per reason code, never that
something was flagged.

Facebook (N, 16 Dec 2026: "Haz el resto para dejar todo esto listo y armado con respuestas a comentarios y mensajes"): after the
Instagram rounds, ronda_fb answers top-level comments on her Page's posts (POST /{comment-id}/comments, text only) and ronda_dm with
plataforma="messenger" answers Messenger conversations of the Page (same rules and photo hook as Instagram DMs). Switch: modo_fb.txt.
Both Facebook rounds read and write with the Page token and print only what was read and sent, by category.

Time: every send loop stops before the run's budget (SARA_PRESUPUESTO_MIN, default 18 minutes from the start) so the workflow's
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
import seguro as SG  # noqa: E402  (the closed lists and the risk signals)
import debate as DB  # noqa: E402  (the debate kinds and the private-message invite, comments only)
import amplio as A  # noqa: E402  (what she may answer, messages and comments)
import voz as V  # noqa: E402  (how she says it)
import freno as FR  # noqa: E402  (stops everything when Meta says so)
import memoria as MEM  # noqa: E402  (who she sends nothing, and the notes for N)

MODO_ARCHIVO = os.path.join(AQUI, "modo.txt")
MODOS = ("apagado", "simulacro", "enviar")
MIN_EDAD = dt.timedelta(minutes=10)
MAX_EDAD = dt.timedelta(days=21)   # the backlog she still answers, newest first
DIAS_POSTS = 90
MAX_RONDA = 10
MAX_DIA = 100
CLOSE_FRIENDS = True    # N, 29 Dec 2026: whoever writes "privado" in a private message gets one answer and a place on the list
CF_EN_PUBLICO = True    # N, 29 Dec 2026 ("Answer and list them"): the same for a public comment under her Instagram posts that only says "privado"
CF_ABRE = dt.datetime(2027, 1, 12, 5, tzinfo=dt.timezone.utc)   # Close Friends opens (midnight in Medellin): from then on her answer would be old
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


MAX_PERSONA_DIA = 3                     # answers to one person's comments in 24 h; the last one asks nothing
SEGUIDA = dt.timedelta(hours=72)        # in a thread she already answered, how long the same person's reply can still get one more answer
DIA = dt.timedelta(hours=24)


def planear_comentarios(res, hilos, *, ahora, cupo, semilla, usuarios24, dijeron, lotes, historial, memoria, yo="", tope=MAX_PERSONA_DIA, lista=None):
    """Fills res["para_responder"] and the reason counts (res["motivos"]) for the comments of one platform, newest first.
    hilos: one dict per top-level comment: id, texto, t, quien, clave (of memoria.py), usuario, mostrado, caption, media_id, post, propio, cerrado,
    respuestas [(is hers, who, text, time)]. usuarios24: her answers of the last 24 h per person. semilla is the seed prefix.
    lista (close_friends.Lista) with CF_EN_PUBLICO: "privado" as a comment gets its answer too. The key is not the one of the block list, so
    the time of a public comment cannot tell whose block code is whose.
    A risk signal counts as "fuera_de_lista": the public log never says that there was one."""
    con_lista = CF_EN_PUBLICO and lista is not None and lista.ok and ahora < CF_ABRE
    motivos = res.setdefault("motivos", {})
    om = lambda k: (motivos.__setitem__(k, motivos.get(k, 0) + 1), res.__setitem__("omitidos", res["omitidos"] + 1))  # noqa: E731
    dichas_en = {}   # her lines under each post
    for h in hilos:
        dichas_en.setdefault(h["post"], []).extend(t for ella, _, t, _ in h["respuestas"] if ella and t)
    cand = []
    for h in hilos:
        if h["propio"]:
            om("propio")
            continue
        if not h["quien"] or h["t"] is None:
            om("sin_autor")
            continue
        texto, t, suyas, pregunto = h["texto"], h["t"], [r for r in h["respuestas"] if r[0]], A.pregunto(h["caption"])   # "both" answers a caption that asked
        if suyas or h["cerrado"]:   # answered already: one more, when that same person wrote back to her and nobody else did
            sigue = [r for r in h["respuestas"] if suyas and not r[0] and r[3] and suyas[0][3] and r[3] > suyas[0][3]]
            if (h["cerrado"] or len(suyas) != 1 or not sigue or any(r[1] != h["quien"] for r in sigue)
                    or ahora - max(r[3] for r in sigue) > SEGUIDA):
                om("ya_respondido")
                continue
            sigue.sort(key=lambda r: r[3])
            pregunto = A.pregunto(suyas[0][2])
            if any(A.clasificar(r[2], h["usuario"], False, ahora, True, pregunto, yo)[0] == "skip" for r in sigue[:-1]):
                om("fuera_de_lista")
                continue
            texto, t = (sigue[-1][2] or "").strip(), sigue[-1][3]
        if not texto:
            om("sin_texto")
            continue
        if A.riesgo(texto):
            res["escalar"].append({"id": h["id"], "post": h["enlace"], "categoria": "sensitive"})
            om("fuera_de_lista")
            continue
        if ahora - t < MIN_EDAD:
            om("muy_reciente")
            continue
        if ahora - t > MAX_EDAD:
            om("antiguo")
            continue
        cat, lang = A.clasificar(texto, h["usuario"], con_lista, ahora, True, pregunto, yo)
        if cat == "privado" and lista.dicho("cf:" + h["clave"]):
            om("privado_ya_respondido")
            continue
        if cat == "skip" or memoria.calla([h["clave"]]):
            om("fuera_de_lista")
            continue
        cand.append((t, h, cat, lang, texto))
    cand.sort(key=lambda x: x[0], reverse=True)
    vistos = set()   # one answer per person and run: the rest of the day's come with the next runs
    for t, h, cat, lang, texto in cand:
        if len(res["para_responder"]) >= cupo:
            om("tope_corrida")
            continue
        quien, van = h["quien"], usuarios24.get(h["quien"], 0)
        # a sincere "are you real?" not yet answered that day goes over the cap
        if quien in vistos or (van >= tope and (cat != "real_ai" or quien in dijeron)):
            om("tope_persona")
            continue
        linea = V.componer(lotes, cat, lang, texto=texto, cuenta=quien, usuario=h["usuario"], mostrado=h["mostrado"], caption=h["caption"],
                           media_id=h["media_id"], historial=historial, control=control, ahora=ahora, semilla=semilla + h["id"], publico=True,
                           ultima=van >= tope - 1, evitar=dichas_en.get(h["post"], ()))
        if van < tope - 1:
            linea = DB.invitar(cat, lang, h["id"], cuenta=quien, historial=historial, control=control, usuario=h["usuario"], mostrado=h["mostrado"],
                               texto=texto, ahora=ahora) or linea
        if not linea:
            om("sin_linea")
            continue
        vistos.add(quien)
        historial.anotar(linea, quien, ahora)
        dichas_en.setdefault(h["post"], []).append(linea)
        res["para_responder"].append({"id": h["id"], "categoria": cat, "idioma": lang or "es", "respuesta": linea, "clave": h["clave"], "t": t})


def linea_motivos(res):
    """Why the rest got nothing, as counts. Only reason codes: never who, never a word, never that something was a risk."""
    m = res.get("motivos") or {}
    return "  sin respuesta: " + (", ".join(f"{k} {n}" for k, n in sorted(m.items())) or "ninguno")


def ronda(api, modo, ahora, yo, dormir=time.sleep, pausa=PAUSA, rnd=None, hasta=None, reloj=time.monotonic, modo_like="apagado",
          lotes=None, historial=None, memoria=None, freno=None, lista=None):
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
    freno = freno if freno is not None else FR.Freno()

    def viejo(m):
        t = ts(m.get("timestamp"))
        return bool(t and ahora - t > dt.timedelta(days=DIAS_POSTS))

    medios = []   # she answers on every post of DIAS_POSTS: until 29 Dec 2026 only on the last 40, a few days' worth, and the rest got silence
    for tanda in paginas(api.get, "me/media", {"fields": "id,permalink,timestamp,comments_count,caption", "limit": "40"}):
        medios += tanda
        if tanda and all(viejo(m) for m in tanda):
            break
    hilos, hechos24, usuarios24, dijeron = [], 0, {}, set()   # dijeron: told in the last 24 h that she is virtual

    def oir(x, canal, m):
        u = x.get("username") or ""
        if u != yo:
            memoria.oir([f"ig:{u.lower()}"] if u else [], x.get("text"), ts(x.get("timestamp")), x.get("id"), canal, ahora=ahora,
                        enlace=m.get("permalink", ""))

    for m in medios:
        if not m.get("comments_count") or viejo(m):
            continue
        res["posts"] += 1
        try:
            tandas = paginas(api.get, f"{m['id']}/comments", {"fields": "id,text,timestamp,username,replies{id,text,timestamp,username}", "limit": "50"})
            for cs in tandas:
                for c in cs:   # remembered as it is read, before any early return: a risk signal silences the person everywhere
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
                    for r in respuestas:
                        if r.get("username") == yo:
                            tr = ts(r.get("timestamp"))
                            historial.anotar(r.get("text"), c.get("username"), tr)
                            if tr and ahora - tr <= DIA:
                                hechos24 += 1
                                usuarios24[c.get("username")] = usuarios24.get(c.get("username"), 0) + 1
                                if SG.ya_dijo_virtual(r.get("text")):
                                    dijeron.add(c.get("username"))
                    user = c.get("username") or ""
                    hilos.append({"id": c["id"], "texto": (c.get("text") or "").strip(), "t": ts(c.get("timestamp")), "quien": user, "usuario": user,
                                  "clave": f"ig:{user.lower()}", "mostrado": "", "caption": m.get("caption") or "", "media_id": m["id"], "post": m["id"],
                                  "enlace": m.get("permalink", ""), "propio": user == yo, "cerrado": False,
                                  "respuestas": [(r.get("username") == yo, r.get("username") or "", r.get("text") or "", ts(r.get("timestamp")))
                                                 for r in respuestas]})
        except Exception as e:  # one post failing must not stop the others
            res["errores"].append(f"leer comentarios de un post: {getattr(e, 'clase', type(e).__name__)}")
            if getattr(e, "clase", "") in FATALES:
                res["fatal"] = True
                return res
    res["hechos_24h"] = hechos24
    planear_comentarios(res, hilos, ahora=ahora, cupo=max(0, min(MAX_RONDA, MAX_DIA - hechos24)), semilla="", usuarios24=usuarios24, dijeron=dijeron,
                        lotes=lotes, historial=historial, memoria=memoria, yo=yo, lista=lista)
    if modo != "enviar":
        return res
    for i, x in enumerate(res["para_responder"]):
        if freno.puesto:
            break
        con_like = modo_like == "enviar" and not res["likes_parados"]
        if sin_tiempo(hasta, reloj, TIEMPO_LIKE if con_like else 0):
            res["sin_tiempo"] = len(res["para_responder"]) - i
            break
        if con_like and dar_like(res, lambda cid: api.like_ig(cid), x["id"], "Instagram", "instagram_manage_engagement"):
            dormir(rnd.uniform(*PAUSA_LIKE))
        try:
            api.post(f"{x['id']}/replies", {"message": x["respuesta"]})
            res["enviados"] += 1
            if x["categoria"] == "privado":
                lista.anotar("cf:" + x["clave"], x["t"], dicho=True)
        except Exception as e:
            clase = getattr(e, "clase", type(e).__name__)
            res["errores"].append(f"responder: {clase}")
            print(f"  error: {linea_segura(e)}")
            if FR.es_freno(e, privado=False):
                freno.poner(linea_segura(e))
                break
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
MARGEN_VENTANA = dt.timedelta(minutes=20)   # a run can take that long to get to a message; past the 24 h Meta refuses it
MAX_DM_RONDA = 12
MAX_DM_DIA = 100
MAX_DM_PERSONA = 6                       # answers to one person in 24 h (N, 29 Dec 2026)
MAX_LISTA_RONDA = 20                     # new people written to the Close Friends list per run
POR_HILO = 20                            # messages read per conversation
A_MANO = dt.timedelta(hours=2)           # how long she stays quiet after somebody wrote by hand from her account
FOTO_TRAS = dt.timedelta(minutes=3)      # a photo of hers this soon after a line of hers went out with it
JUNTOS = dt.timedelta(minutes=10)        # messages this close together are read as one
SIN_FOTO = frozenset({"boundary", "money_or_gifts", "meet_or_contact", "bad_day", "real_ai", "ayuda", "privado"})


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


def con_imagen(m):
    """True when a conversation message carries an image attachment. Instagram's conversation read returns attachments(id, mime_type, name,
    image_data, file_url) only when the `attachments` field is asked for (CAMPOS_MENSAJE); story shares and posts have no image mime type."""
    for a in ((m.get("attachments") or {}).get("data") or []):
        if a.get("image_data") or str(a.get("mime_type", "")).lower().startswith("image/"):
            return True
    return False


CAMPOS_MENSAJE = "id,message,from,created_time,attachments"


def leer_conversaciones(api, plataforma, desde=None):
    """(threads, class of the failure or None): every thread, 30 to a page with 20 messages each, following the cursor from the first
    call, back to a page whose threads were all last touched before `desde`. If Meta refuses that much in one go, the same is asked
    in pages of 5 threads. Whatever was read before a failure comes back too, to be remembered."""
    campos = "id,updated_time,messages.limit(%d){%s}" % (POR_HILO, CAMPOS_MENSAJE)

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
             ya_dia=0, ya_ronda=0, hasta=None, reloj=time.monotonic, lista=None, lotes=None, historial=None, memoria=None, freno=None, ya_mensajes=0):
    """Direct messages through the Page: plataforma "instagram" (her Instagram DMs, instagram_manage_messages) or "messenger" (her Facebook Page's
    Messenger, pages_messaging). Rules (N, 29 Dec 2026, LEEME.md): only when the person wrote last, 5 minutes to 24 h ago; at most MAX_DM_PERSONA answers
    to one person in 24 h, counted from her own messages in the thread, the last one a goodbye; quiet for A_MANO after a message of hers that is
    in no bank (a person wrote it). Somebody in danger gets the fixed help message once ever and nothing else. Never prints what people wrote.
    modo_img (imagenes.py): one photo per person per 24 h after a kind text, IMG.MAX_DIA a day; none near anything in SIN_FOTO.
    ya_dia / ya_ronda / ya_mensajes: photos and messages already counted by an earlier round of this run (Instagram): both platforms share the caps.
    lista (close_friends.Lista): who wrote "privado" (Instagram only), as codes and times; written only in modo enviar.
    freno (freno.Freno): a refusal about her account stops everything."""
    rnd = rnd or random.Random()
    historial = historial if historial is not None else BS.L.Historial()
    memoria = memoria if memoria is not None else MEM.Memoria()
    freno = freno if freno is not None else FR.Freno()
    cf = plataforma == "instagram"
    if cf and lista is None:
        lista = CF.Lista()
    if modo != "enviar" and modo_img == "enviar":
        modo_img = "simulacro"   # no photo goes out when the text does not
    res = {"modo": modo, "plataforma": plataforma, "conversaciones": 0, "para_responder": [], "enviados": 0, "escalar": [], "dudosos": 0, "omitidos": 0,
           "errores": [], "fatal": False, "modo_imagen": modo_img, "imagenes_enviadas": 0, "conversaciones_con_foto_24h": 0, "sin_tiempo": 0,
           "privado": 0, "anotados": 0, "mensajes_suyos_24h": 0, "motivos": {}}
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
    # her Instagram id and her Page id are both "her"
    minimo, propios = dt.datetime.min.replace(tzinfo=dt.timezone.utc), {yo_id, getattr(api, "page_id", "")} - {""}
    suya = lambda m: (m.get("from") or {}).get("id") in propios or (bool(yo) and (m.get("from") or {}).get("username") == yo)  # noqa: E731
    cuando = lambda m: ts(m.get("created_time")) or minimo  # noqa: E731
    dicho = lambda m: (m.get("message") or "").strip()  # noqa: E731
    for c in convs:   # everything read is remembered first, anywhere in a thread, before any early return
        for m in ((c.get("messages") or {}).get("data") or []):
            if not suya(m):
                memoria.oir(MEM.claves_dm(m.get("from") or {}, cf), m.get("message"), ts(m.get("created_time")), m.get("id") or f"{c['id']}:{m.get('created_time')}",
                            "Instagram direct message" if cf else "Messenger message", ahora=ahora)
    if fallo:
        return res   # a read failed: nothing is sent from a partial picture
    lineas = A.suyas(lotes, para_dm)
    motivos, cand = res["motivos"], []
    if 0 < len(convs) <= DIAGNOSTICO_HASTA:
        res["edades"] = [edades(c, suya, cuando, ahora) for c in convs]

    def om(k):   # reason codes only, never message text; whatever has to do with risk is counted as "fuera_de_lista"
        res["omitidos"] += 1
        motivos[k] = motivos.get(k, 0) + 1

    for c in convs:
        res["conversaciones"] += 1
        msgs = sorted(((c.get("messages") or {}).get("data") or []), key=cuando, reverse=True)
        if not msgs:
            continue
        mias, suyos = [m for m in msgs if suya(m)], [m for m in msgs if not suya(m)]
        mias24 = [m for m in mias if cuando(m) >= ahora - VENTANA_DM and dicho(m)]
        res["mensajes_suyos_24h"] += len(mias24)
        con_foto_hoy = any(cuando(m) >= ahora - VENTANA_DM and (con_imagen(m) or not dicho(m)) for m in mias)   # no text from her: a photo
        res["conversaciones_con_foto_24h"] += con_foto_hoy
        ultimo, otro = msgs[0], next((m.get("from") or {} for m in suyos if m.get("from")), {})
        claves, usuario, cuenta = MEM.claves_dm(otro, cf), otro.get("username", ""), otro.get("username") or otro.get("id") or c["id"]
        for m in mias:
            historial.anotar(m.get("message"), cuenta, ts(m.get("created_time")))
        riesgos = [(m, A.riesgo(m.get("message"))) for m in suyos]
        en_riesgo = any(r for _, r in riesgos)
        pidio = [cuando(m) for m in suyos if A.clasificar(m.get("message"), usuario, cf)[0] == "privado" and ts(m.get("created_time"))]
        if (CLOSE_FRIENDS and pidio and otro.get("id") and modo == "enviar" and not en_riesgo and not memoria.bloqueada(claves)
                and res["anotados"] < MAX_LISTA_RONDA and not lista.pidio(otro["id"])):   # the list first: it holds whether or not she can still answer
            res["anotados"] += lista.anotar(otro["id"], min(pidio))
        if suya(ultimo) or not suyos:
            om("ultimo_suyo")
            continue
        tl, texto = ts(ultimo.get("created_time")), dicho(ultimo)
        de = ultimo.get("from") or {}
        if tl is None or not de.get("id"):
            om("sin_texto")
            continue
        edad = ahora - tl
        a_tiempo = MIN_EDAD_DM <= edad <= VENTANA_DM - MARGEN_VENTANA
        x = {"id": c["id"], "uid": de["id"], "t": tl, "cuenta": cuenta, "usuario": usuario, "mostrado": otro.get("name", ""), "claves": claves, "texto": texto,
             "ultima": len(mias24) >= MAX_DM_PERSONA - 1, "con_foto": False}
        en_peligro = next((m for m, r in riesgos if r == "ayuda"), None)
        if en_peligro is not None and not memoria.ayudada(claves) and not any("ayuda" in lineas.categorias(dicho(m)) for m in mias):
            if a_tiempo:   # one fixed message, once per person ever: before every other rule, also for somebody who seems under 18
                lang = A.idioma(dicho(en_peligro), " ".join(dicho(m) for m in suyos))
                cand.append(dict(x, categoria="ayuda", idioma=lang, respuesta=A.ayuda(lang)))
                res["escalar"].append({"id": c["id"], "post": "an Instagram direct message" if cf else "a Facebook Messenger conversation", "categoria": "sensitive"})
            else:
                om("muy_reciente" if edad < MIN_EDAD_DM else "fuera_24h")
            continue
        if en_riesgo or memoria.calla(claves):
            if en_riesgo:
                res["escalar"].append({"id": c["id"], "post": "an Instagram direct message" if cf else "a Facebook Messenger conversation", "categoria": "sensitive"})
            om("fuera_de_lista")
            continue
        if not a_tiempo:
            om("muy_reciente" if edad < MIN_EDAD_DM else "fuera_24h")
            continue
        if not texto:
            om("sin_texto")
            continue
        if len(mias24) >= MAX_DM_PERSONA or (len(msgs) >= POR_HILO and cuando(msgs[-1]) >= ahora - VENTANA_DM):   # more of today than was read: count it as full
            om("tope_dia")
            continue
        de_banco = [cuando(m) for m in mias if dicho(m) and lineas.categorias(dicho(m))]
        if any(cuando(m) >= ahora - A_MANO and not (lineas.categorias(dicho(m)) if dicho(m)   # her photo goes out right after its text
                                                    else any(dt.timedelta(0) <= cuando(m) - t <= FOTO_TRAS for t in de_banco)) for m in mias):
            om("humano_hace_poco")
            continue
        pregunto = A.pregunto(dicho(mias[0])) if mias else ""
        pendientes = [m for m in suyos if not mias or cuando(m) > cuando(mias[0])]   # newest first
        tipos = [A.clasificar(dicho(m), usuario, cf, ahora, False, pregunto) if dicho(m) else ("", "") for m in pendientes]
        cat, lang = tipos[0]
        real = next((k for k in tipos if k[0] == "real_ai"), None)
        privado = next((k for k in tipos if k[0] == "privado"), None)
        if real and cat != "real_ai":
            cat, lang = real
        elif privado and cat != "real_ai":
            cat, lang = privado
        if cat == "privado":
            if not CLOSE_FRIENDS or ahora >= CF_ABRE:
                om("fuera_de_lista")
                continue
            if lista.dicho(de["id"]) or any("privado" in lineas.categorias(dicho(m)) for m in mias):
                om("privado_ya_respondido")
                continue
        elif cat == "skip":
            res["dudosos"] += 1
            om("fuera_de_lista")
            continue
        elif cat != "real_ai":   # something she does not understand right next to it: a light line could land on the wrong message
            mixto, antes = False, tl
            for m, k in zip(pendientes[1:], tipos[1:]):
                if antes - cuando(m) > JUNTOS:
                    break
                antes, mixto = cuando(m), mixto or k[0] == "skip"
            if mixto or (cat == "bad_day" and (any(k[0] == "skip" for k in tipos) or any(lineas.categorias(dicho(m)) == {"bad_day"} for m in mias24))):
                om("mensaje_mixto")
                continue
        hoy = [m for m in msgs if cuando(m) >= ahora - VENTANA_DM and dicho(m)]
        fria = lambda m: (lineas.categorias(dicho(m)) and lineas.categorias(dicho(m)) <= SIN_FOTO) if suya(m) else (  # noqa: E731
            A.explicito(dicho(m)) or A.clasificar(dicho(m), usuario, cf)[0] in SIN_FOTO)
        cand.append(dict(x, categoria=cat, idioma=lang, con_foto=not con_foto_hoy and not any(fria(m) for m in hoy)))
    cand.sort(key=lambda x: (x["categoria"] != "ayuda", x["t"]))
    cupo = max(0, min(MAX_DM_RONDA, MAX_DM_DIA - res["mensajes_suyos_24h"] - ya_mensajes))
    for x in cand:
        cat = x["categoria"]
        if cat != "ayuda":   # the fixed message has the approved words, whatever the caps say
            if sum(y["categoria"] != "ayuda" for y in res["para_responder"]) >= cupo:
                om("tope_corrida")
                continue
            x["respuesta"] = para_dm(V.componer(lotes, cat, x["idioma"], texto=x["texto"], cuenta=x["cuenta"], usuario=x["usuario"], mostrado=x["mostrado"],
                                                historial=historial, control=control, ahora=ahora, semilla=f"dm{x['id']}:{x['t']:%d%H%M}", ultima=x["ultima"]))
            if not x["respuesta"] or not lineas.categorias(x["respuesta"]):   # a line she would not recognise tomorrow reads as written by hand
                om("sin_linea")
                continue
        historial.anotar(x["respuesta"], x["cuenta"], ahora)
        res["para_responder"].append(x)
    if modo_img != "apagado":
        banco = IMG.cargar() if banco is None else banco
        cupo, puestas = max(0, min(IMG.MAX_RONDA - ya_ronda, IMG.MAX_DIA - res["conversaciones_con_foto_24h"] - ya_dia)), 0
        for x in res["para_responder"]:
            if puestas >= cupo:
                break
            cat_foto = IMG.categoria_foto(x["categoria"])
            if not x["con_foto"] or x["categoria"] in SIN_FOTO or cat_foto not in IMG.CATEGORIAS or x["uid"] in propios:
                continue
            foto = IMG.elegir(banco, cat_foto, x["uid"], ahora.astimezone(dt.timezone.utc).date(), sitios=R.sitios(ahora))
            if not foto or not IMG.url_ok(foto["url"]):
                continue
            x["imagen"] = {"id": foto["id"], "url": foto["url"]}
            puestas += 1
    if cf:
        res["lista"], res["errores_lista"] = lista.cuentas(), list(getattr(lista, "errores", []))
    if modo != "enviar":
        return res
    fallos = 0
    for i, x in enumerate(res["para_responder"]):
        if freno.puesto:
            break
        if sin_tiempo(hasta, reloj, IMG.PAUSA_FOTO[1] if x.get("imagen") else 0):
            res["sin_tiempo"] = len(res["para_responder"]) - i
            break
        try:
            api.pg_post(f"{api.page_id}/messages", {"recipient": json.dumps({"id": x["uid"]}), "messaging_type": "RESPONSE",
                                                    "message": json.dumps({"text": x["respuesta"]})})
        except Exception as e:  # noqa: BLE001
            clase = getattr(e, "clase", type(e).__name__)
            fallos += 1
            res["errores"].append(f"mensaje: {clase}")
            print(f"  error: {linea_segura(e)}")
            if FR.es_freno(e) or fallos >= FR.FALLOS_SEGUIDOS:
                freno.poner(linea_segura(e))
            if clase in FATALES or freno.puesto:
                res["fatal"] = clase in FATALES
                break
            continue   # no text, no photo
        fallos = 0
        if x["categoria"] == "ayuda":
            memoria.anotar_ayuda(x["claves"])
        else:
            res["enviados"] += 1
        if x["categoria"] == "privado":
            res["privado"] += 1
            lista.anotar(x["uid"], x["t"], dicho=True)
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
                if FR.es_freno(e):
                    freno.poner(linea_segura(e))
                if clase in FATALES or freno.puesto:
                    res["fatal"] = clase in FATALES
                    break
        if i < len(res["para_responder"]) - 1:
            if sin_tiempo(hasta, reloj, pausa[1]):
                res["sin_tiempo"] = len(res["para_responder"]) - i - 1
                break
            dormir(rnd.uniform(*pausa))
    return res


def edades(c, suya, cuando, ahora):
    """Of one thread, while there are only N's own tests: minutes since the newest message of each side and whether it had text. Nothing else."""
    msgs = sorted(((c.get("messages") or {}).get("data") or []), key=cuando, reverse=True)
    partes = []
    for quien, m in (("de la persona", next((m for m in msgs if not suya(m)), None)), ("de ella", next((m for m in msgs if suya(m)), None))):
        partes.append(f"{quien}: " + (f"hace {int((ahora - cuando(m)).total_seconds() // 60)} min, {'con texto' if (m.get('message') or '').strip() else 'adjunto' if m.get('attachments') else 'vacío'}" if m else "nada"))
    return f"{len(msgs)} mensajes; " + "; ".join(partes)


DIAGNOSTICO_HASTA = 3   # with this many conversations or fewer (N's own test) the log also says why each got nothing


def resumen_dm(res, titulo="mensajes directos"):
    """Language and category only: never an id, the planned line or anything the person wrote. The fixed help message is never shown nor counted."""
    visibles = [x for x in res["para_responder"] if x["categoria"] != "ayuda"]
    l = [f"responder-sara · {titulo} · modo {res['modo']} · {res['conversaciones']} conversaciones leídas",
         f"  para responder ahora: {len(visibles)}, enviados: {res['enviados']}"]
    if 0 < res["conversaciones"] <= DIAGNOSTICO_HASTA:
        m = dict(res["motivos"])
        if len(visibles) < len(res["para_responder"]):
            m["fuera_de_lista"] = m.get("fuera_de_lista", 0) + len(res["para_responder"]) - len(visibles)
        l.append(linea_motivos({"motivos": m}))
        l += [f"  conversación {i}: {e}" for i, e in enumerate(res.get("edades", []), 1)]
    if res.get("sin_tiempo"):
        l.append(f"  sin tiempo en esta corrida: {res['sin_tiempo']} (quedan para la próxima)")
    if res.get("lista"):
        l.append(f"  Close Friends: en la lista {res['lista']['pidieron']}, cupos {res['lista']['cupos']}; respuestas privado {res.get('privado', 0)}")
        for e in res.get("errores_lista", []):
            l.append(f"  x lista: {e}")
    fotos = [x for x in visibles if x.get("imagen")]
    if res.get("modo_imagen", "apagado") != "apagado":
        l.append(f"  fotos · modo {res['modo_imagen']} · con foto ahora: {len(fotos)}, enviadas: {res.get('imagenes_enviadas', 0)}, "
                 f"conversaciones con foto en 24 h: {res.get('conversaciones_con_foto_24h', 0)} (tope {IMG.MAX_DIA})")
    for x in visibles:
        l.append(f"  - [{x['idioma']}/{x['categoria']}]")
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
             lotes=None, historial=None, memoria=None, freno=None):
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
    freno = freno if freno is not None else FR.Freno()
    hilos, hechos24, usuarios24, dijeron = [], 0, {}, set()   # dijeron: told in the last 24 h that she is virtual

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
                for r in respuestas:
                    if str((r.get("from") or {}).get("id") or "") in propios:
                        tr = ts(r.get("created_time"))
                        historial.anotar(r.get("message"), de, tr)
                        if tr and ahora - tr <= DIA:
                            hechos24 += 1
                            if de:
                                usuarios24[de] = usuarios24.get(de, 0) + 1
                                if SG.ya_dijo_virtual(r.get("message")):
                                    dijeron.add(de)
                if en_primera and p.get("id") in primeros:
                    quien = lambda r: str((r.get("from") or {}).get("id") or "")  # noqa: E731
                    hilos.append({"id": c["id"], "texto": (c.get("message") or "").strip(), "t": ts(c.get("created_time")), "quien": de, "usuario": "",
                                  "clave": f"fb:{de}", "mostrado": (c.get("from") or {}).get("name", ""), "caption": p.get("message") or "", "media_id": "",
                                  "post": p.get("id"), "enlace": p.get("permalink_url", ""), "propio": de in propios,
                                  "cerrado": c.get("can_comment") is False or int(c.get("comment_count") or 0) > leidas,
                                  "respuestas": [(quien(r) in propios, quien(r), r.get("message") or "", ts(r.get("created_time"))) for r in respuestas]})
        except Exception as e:  # noqa: BLE001  (one post failing must not stop the others)
            clase = getattr(e, "clase", type(e).__name__)
            res["errores"].append(f"leer comentarios de un post: {clase}")
            if clase in FATALES:
                res["fatal"] = True
                return res
    res["hechos_24h"] = hechos24
    planear_comentarios(res, hilos, ahora=ahora, cupo=max(0, min(MAX_FB_RONDA, MAX_FB_DIA - hechos24)), semilla="fb", usuarios24=usuarios24,
                        dijeron=dijeron, lotes=lotes, historial=historial, memoria=memoria)
    if modo != "enviar":
        return res
    for i, x in enumerate(res["para_responder"]):
        if freno.puesto:
            break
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
            if FR.es_freno(e, privado=False):
                freno.poner(linea_segura(e))
                break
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
         f"  para responder ahora: {len(res['para_responder'])}, enviados: {res['enviados']}", linea_motivos(res)]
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
    s = f"modo {r['modo']}, {r['enviados']} enviados de {sum(x['categoria'] != 'ayuda' for x in r['para_responder'])}"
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
              f"  para responder ahora: {n}, enviados: {res['enviados']}", linea_motivos(res)]
    if texto_likes(res):
        lineas.append(f"  modo_like {res['modo_like']}: {texto_likes(res)}")
    if res.get("sin_tiempo"):
        lineas.append(f"  sin tiempo en esta corrida: {res['sin_tiempo']} (quedan para la próxima)")
    for x in res["para_responder"]:
        lineas.append(f"  - [{x['idioma']}/{x['categoria']}]")
    for e in res["errores"]:
        lineas.append(f"  x {e}")
    return "\n".join(lineas)


PRESUPUESTO_MIN = 18   # the workflow allows 25 minutes; checkout and setup take about one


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
    freno = FR.Freno(pedir)
    freno.cargar()
    if freno.puesto:   # the rounds still read and plan; nothing goes out, likes included
        print(f"responder-sara: el freno está puesto (nota {FR.ETIQUETA} abierta). No sale nada en ningún canal hasta que alguien la cierre.")
        modo, modo_like = "simulacro", "simulacro" if modo_like == "enviar" else modo_like
        modo_dm, modo_fb = ("simulacro" if m == "enviar" else m for m in (modo_dm, modo_fb))
    lotes, historial = BS.cargar(), BS.L.Historial()
    print(f"respuestas: banco de lotes ({len(lotes.posts)} publicaciones con líneas propias)" if lotes else "respuestas: replies.json (sin banco)")
    rd, lista = None, None   # private messages first: they have 24 h and the help lines go there; a comment can wait for the next run
    if modo_dm != "apagado":
        try:
            modo_img = efectivo(IMG.leer_modo(), valvula)
            lista = CF.desde_entorno(escribir=a.issue and modo_dm == "enviar") if CLOSE_FRIENDS and a.issue else None
            if lista is not None and not lista.ok:
                print(f"Close Friends: la lista no se pudo leer ({'; '.join(lista.errores)}): no se escribe en esta corrida")
            rd = ronda_dm(api, modo_dm, dt.datetime.now(dt.timezone.utc), api.ig.CUENTA["user_id"], yo, modo_img=modo_img, hasta=hasta, lista=lista,
                          lotes=lotes, historial=historial, memoria=memoria, freno=freno)
            mostrar(resumen_dm(rd))
        except SystemExit as e:
            print(f"mensajes directos: no corrieron ({e})")
            rd = "no corrió"
        except Exception as e:  # noqa: BLE001  (a DM problem must not turn the comment run red)
            print(f"mensajes directos: error {linea_segura(e)}")
            rd = "error"
    res = ronda(api, modo, dt.datetime.now(dt.timezone.utc), yo, hasta=hasta, modo_like=modo_like, lotes=lotes, historial=historial,
                memoria=memoria, freno=freno, lista=lista)
    mostrar(resumen(res))
    fb, fb_dm = correr_facebook(api, valvula, hasta, rd if isinstance(rd, dict) else None, modo_fb=modo_fb, modo_like=modo_like,
                                lotes=lotes, historial=historial, memoria=memoria, freno=freno)
    mostrar(resumen_total(res, None if modo_dm == "apagado" else rd, fb, fb_dm))
    if modo == "enviar":
        try:   # anything first seen while answering, and who got the help lines
            memoria.guardar(pedir, privado)
        except MEM.ListaError as e:
            print(f"responder-sara: la lista de bloqueados {e}.")
            return 1
    return 1 if res["fatal"] or freno.sin_nota else 0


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
                    modo_like=None, lotes=None, historial=None, memoria=None, freno=None):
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
    freno = freno if freno is not None else FR.Freno()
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
                             historial=historial, memoria=memoria, freno=freno)
                mostrar(resumen_fb(r))
            else:
                ya_dia = ya_ronda = ya_mensajes = 0
                if ig_dm:
                    ya_ronda = ig_dm.get("imagenes_enviadas", 0) if ig_dm.get("modo") == "enviar" else sum(1 for x in ig_dm["para_responder"] if x.get("imagen"))
                    ya_dia = ig_dm.get("conversaciones_con_foto_24h", 0) + ya_ronda
                    ya_mensajes = ig_dm.get("mensajes_suyos_24h", 0) + len(ig_dm["para_responder"])
                r = ronda_dm(api, modo_fb, ahora(), str(api.page_id), "", dormir=dormir, modo_img=efectivo(IMG.leer_modo(), valvula), banco=banco,
                             plataforma="messenger", ya_dia=ya_dia, ya_ronda=ya_ronda, hasta=hasta, reloj=reloj, lotes=lotes,
                             historial=historial, memoria=memoria, freno=freno, ya_mensajes=ya_mensajes)
                mostrar(resumen_dm(r, titulo="Facebook Messenger"))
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
