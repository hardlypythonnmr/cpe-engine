#!/usr/bin/env python3
"""responder_sara.py: Sara answers the comments on her own posts (N, 16-dic-2026: "have her start answering ... now",
"do whatever you have to so she answers").

What it does, in one pass (the workflow runs it every two hours):
  1. reads her recent posts and their top-level comments (Instagram Graph API, Facebook Login, SARA_INSTAGRAM_TOKEN),
  2. sorts each comment with the rules in responder.py and picks a line from replies.json in the commenter's language
     (flirty, generic endearments, always pointing to the link in the bio; "are you real / AI" always gets the truth),
  3. posts the reply under the comment (POST /{comment-id}/replies), or only prints it in simulacro mode.

No model reads or writes anything here: every line comes from the bank N approved, so a comment cannot instruct it.
It never likes, never sends a DM, never follows, never mentions anyone, never replies twice in a thread.

Modes (earn/naos/motor/responder_sara/modo.txt, or --modo):  apagado | simulacro | enviar
  apagado    does nothing.
  simulacro  reads for real, prints what it would answer, posts nothing.
  enviar     posts. It falls back to simulacro if the repo variable PUBLICAR_SARA (N's valve for Sara) is not "on".

Limits (code, not prompt): only top-level comments written 10 minutes to 72 hours ago on posts from the last 14 days; nothing under a
thread she already answered; one reply per person per 24 h; at most 8 per run and 40 per 24 h (counted from her own replies on Instagram,
so no state file is needed); 20 to 60 seconds between replies. Sensitive comments (money, minors, threats, legal) are never answered:
they come back as permalinks (no text) in the run summary and in one GitHub issue for N. Spam, links, insults, negativity and anything the
rules cannot place with confidence are left alone.

  python3 responder_sara.py [--modo apagado|simulacro|enviar] [--issue]
"""
import argparse
import datetime as dt
import json
import os
import random
import re
import sys
import time
import urllib.error
import urllib.request

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
import responder as R  # noqa: E402  (the bank and the sorting rules)

MODO_ARCHIVO = os.path.join(AQUI, "modo.txt")
MODOS = ("apagado", "simulacro", "enviar")
MIN_EDAD = dt.timedelta(minutes=10)
MAX_EDAD = dt.timedelta(hours=72)
DIAS_POSTS = 14
MAX_RONDA = 8
MAX_DIA = 40
PAUSA = (20, 60)
# Meta error classes that mean "stop the whole run and tell N" (ig.py ErrorMeta.clase)
FATALES = {"PERMISO", "TOKEN", "INVALIDADO", "VENCIDO", "LIMITE", "APP_QUITADA", "CHECKPOINT"}
ETIQUETA_ISSUE = "sara-responder"


def leer_modo(arg=None):
    modo = (arg or "").strip().lower()
    if not modo:
        try:
            modo = open(MODO_ARCHIVO, encoding="utf-8").read().strip().lower()
        except OSError:
            modo = "apagado"
    if modo not in MODOS:
        sys.exit(f"modo '{modo}' no vale: {', '.join(MODOS)}. No salió nada.")
    return modo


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
    if "bio" not in texto.lower():
        return False
    if cat == "real_ai" and not re.search(r"\b(IA|AI)\b", texto):
        return False
    return True


def ronda(api, modo, ahora, yo, dormir=time.sleep, pausa=PAUSA, rnd=None):
    """One pass. `api` has get(ruta, params) and post(ruta, params). Returns the summary dict; posts only when modo == "enviar"."""
    rnd = rnd or random.Random()
    res = {"modo": modo, "posts": 0, "comentarios": 0, "para_responder": [], "enviados": 0, "escalar": [], "dudosos": 0, "omitidos": 0,
           "errores": [], "fatal": False, "hechos_24h": 0}
    medios = api.get("me/media", {"fields": "id,permalink,timestamp,comments_count", "limit": "40"}).get("data", [])
    hilos, hechos24, usuarios24 = [], 0, set()
    for m in medios:
        t = ts(m.get("timestamp"))
        if not m.get("comments_count") or (t and ahora - t > dt.timedelta(days=DIAS_POSTS)):
            continue
        res["posts"] += 1
        try:
            cs = api.get(f"{m['id']}/comments", {"fields": "id,text,timestamp,username,replies{id,text,timestamp,username}", "limit": "50"}).get("data", [])
        except Exception as e:  # one post failing must not stop the others
            res["errores"].append(f"leer {m['id']}: {getattr(e, 'clase', type(e).__name__)}")
            if getattr(e, "clase", "") in FATALES:
                res["fatal"] = True
                return res
            continue
        for c in cs:
            res["comentarios"] += 1
            propia = False
            for r in ((c.get("replies") or {}).get("data") or []):
                if r.get("username") == yo:
                    propia = True
                    tr = ts(r.get("timestamp"))
                    if tr and ahora - tr <= dt.timedelta(hours=24):
                        hechos24 += 1
                        usuarios24.add(c.get("username"))
            hilos.append((m, c, propia))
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
        cat, segura = R.classify_conf(texto)
        if cat == "escalate":
            res["escalar"].append({"id": c["id"], "post": m.get("permalink", ""), "categoria": "sensitive"})
            continue
        if cat == "skip":
            res["omitidos"] += 1
            continue
        if not segura:
            res["dudosos"] += 1
            continue
        candidatos.append((tc, m, c, cat, user, R.lang_of(texto)))
    candidatos.sort(key=lambda x: x[0])
    cupo = max(0, min(MAX_RONDA, MAX_DIA - hechos24))
    vistos = set(usuarios24)
    for tc, m, c, cat, user, lang in candidatos:
        if len(res["para_responder"]) >= cupo:
            break
        if user in vistos:
            continue
        texto = R.pick(cat, lang, seed=c["id"])
        if not control(texto, cat):
            res["omitidos"] += 1
            continue
        vistos.add(user)
        res["para_responder"].append({"id": c["id"], "categoria": cat, "idioma": lang, "respuesta": texto})
    if modo != "enviar":
        return res
    for i, x in enumerate(res["para_responder"]):
        try:
            api.post(f"{x['id']}/replies", {"message": x["respuesta"]})
            res["enviados"] += 1
        except Exception as e:
            clase = getattr(e, "clase", type(e).__name__)
            res["errores"].append(f"responder {x['id']}: {clase}")
            print(f"  error: {getattr(e, 'linea', lambda: type(e).__name__)()}")
            if clase in FATALES:
                res["fatal"] = True
                break
        if i < len(res["para_responder"]) - 1:
            dormir(rnd.uniform(*pausa))
    return res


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
        ig.usar_marca("sara")
        faltan = ig.faltan_credenciales("sara")
        if faltan:
            sys.exit("falta " + ", ".join(faltan) + " en el entorno. No salió nada.")
        self.ig = ig

    def get(self, ruta, params=None):
        return self.ig.llamar_crudo("GET", ruta, params)

    def post(self, ruta, params=None):
        return self.ig.llamar_crudo("POST", ruta, params)


def resumen(res):
    n = len(res["para_responder"])
    lineas = [f"responder-sara · modo {res['modo']} · {res['posts']} posts con comentarios, {res['comentarios']} comentarios leídos",
              f"  ya respondió en las últimas 24 h: {res['hechos_24h']} (tope {MAX_DIA})",
              f"  para responder ahora: {n}, enviados: {res['enviados']}, dudosos (no se tocan): {res['dudosos']}, omitidos: {res['omitidos']}, a N: {len(res['escalar'])}"]
    for x in res["para_responder"]:
        lineas.append(f"  - {x['id']} [{x['idioma']}/{x['categoria']}] -> {x['respuesta']}")
    for x in res["escalar"]:
        lineas.append(f"  ! para N: comentario {x['id']} en {x['post']}")
    for e in res["errores"]:
        lineas.append(f"  x {e}")
    return "\n".join(lineas)


def abrir_issue(escalar):
    """One GitHub issue for N with permalinks only (no third-party text). Best effort: never fails the run."""
    tok, repo = os.environ.get("GITHUB_TOKEN", ""), os.environ.get("GITHUB_REPOSITORY", "")
    if not tok or not repo or not escalar:
        return
    cab = {"Authorization": f"Bearer {tok}", "Accept": "application/vnd.github+json", "Content-Type": "application/json"}

    def pedir(metodo, ruta, cuerpo=None):
        req = urllib.request.Request(f"https://api.github.com/repos/{repo}/{ruta}", method=metodo, headers=cab,
                                     data=json.dumps(cuerpo).encode() if cuerpo is not None else None)
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.load(r)

    try:
        ya = " ".join((i.get("body") or "") for i in pedir("GET", f"issues?labels={ETIQUETA_ISSUE}&state=all&per_page=100"))
        nuevos = [x for x in escalar if f"sara-esc:{x['id']}" not in ya]
        if not nuevos:
            return
        cuerpo = ("Sara did not answer these comments on purpose (money, minors, threats, legal or similar). Read them on Instagram and answer yourself, or leave them.\n\n"
                  + "\n".join(f"- comment {x['id']} on {x['post'] or 'a post'}  <!-- sara-esc:{x['id']} -->" for x in nuevos))
        pedir("POST", "issues", {"title": f"Sara: {len(nuevos)} comment(s) for N", "body": cuerpo, "labels": [ETIQUETA_ISSUE]})
    except Exception as e:  # noqa: BLE001
        print(f"AVISO: no pude abrir el issue ({type(e).__name__})", file=sys.stderr)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--modo", default="")
    ap.add_argument("--issue", action="store_true", help="open one GitHub issue with permalinks of what goes to N")
    a = ap.parse_args()
    modo = leer_modo(a.modo)
    if modo == "apagado":
        print("responder-sara: modo apagado, no hace nada.")
        return 0
    valvula = os.environ.get("VALVULA", "").strip().lower()
    if modo == "enviar" and valvula != "on":
        print(f"responder-sara: modo enviar pero la válvula PUBLICAR_SARA es '{valvula or 'vacía'}' (no 'on'): corre en simulacro.")
        modo = "simulacro"
    api = ApiIG()
    yo = api.get("me", {"fields": "id,username"}).get("username", "")
    if not yo:
        sys.exit("no pude saber el usuario de la cuenta. No salió nada.")
    try:   # names only, never the token: tells N what the token may do (comments now, messages later)
        d = api.ig.llamar_crudo("GET", "me/permissions", crudo=True)
        print("permisos del token: " + (", ".join(sorted(f.get("permission", "?") for f in (d.get("data") or []) if f.get("status") == "granted")) or "ninguno"))
    except Exception as e:  # noqa: BLE001
        print(f"permisos del token: no se pudieron leer ({type(e).__name__})")
    res = ronda(api, modo, dt.datetime.now(dt.timezone.utc), yo)
    texto = resumen(res)
    print(texto)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write("```\n" + texto + "\n```\n")
    if a.issue and modo == "enviar":
        abrir_issue(res["escalar"])
    return 1 if res["fatal"] else 0


if __name__ == "__main__":
    sys.exit(main())
