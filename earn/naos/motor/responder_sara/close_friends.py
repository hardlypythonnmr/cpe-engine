#!/usr/bin/env python3
"""close_friends.py: the Close Friends list for N (16 Dec 2026).

N: "promote as dm me private who wants in, then automatic replies tell them to go to the link and follow the instructions and then send a
screenshot to that same thing and you give me the list, i add them, only 25 spots but we keep track of all the 100-200 who reach out".

Every person who asks to get in (the privado category) and every person who sends the screenshot is one entry: Instagram id, username,
first-contact time, screenshot time. Persisted like the escalations: one GitHub issue "Sara Close Friends: list", one comment per person
(edited when the screenshot arrives), the counts in the issue body. No message text is ever stored or printed. A person is a marker inside
the comment (`<!-- sara-cf:{json} -->`), so a new run reads the list back from GitHub and never duplicates anyone."""
import datetime as dt
import json
import re
import urllib.request

TITULO = "Sara Close Friends: list"
ETIQUETA = "sara-closefriends"
CUPOS = 25
MARCA = re.compile(r"<!-- sara-cf:(\{.*?\}) -->")


def _iso(cuando):
    if isinstance(cuando, dt.datetime):
        return cuando.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return str(cuando)


class Lista:
    """In memory. `personas`: uid -> {"uid", "user", "pidio", "captura"}; times are ISO strings in UTC."""

    def __init__(self):
        self.personas = {}
        self.ok = True   # False when the saved list could not be read: nothing is written then, so nobody is listed twice

    def pidio(self, uid):
        return uid in self.personas

    def con_captura(self, uid):
        return bool((self.personas.get(uid) or {}).get("captura"))

    def cuentas(self):
        return {"pidieron": len(self.personas), "capturas": sum(1 for p in self.personas.values() if p.get("captura")), "cupos": CUPOS}

    def anotar_pedido(self, uid, user, cuando):
        """True when the person is new to the list."""
        if uid in self.personas:
            return False
        self.personas[uid] = {"uid": uid, "user": _usuario(user), "pidio": _iso(cuando), "captura": None}
        self._guardar(uid, nuevo=True)
        return True

    def anotar_captura(self, uid, user, cuando, pidio=None):
        """True when this is the person's first screenshot. A screenshot from someone not yet listed lists them too (first contact = `pidio`)."""
        p = self.personas.get(uid)
        if p and p.get("captura"):
            return False
        nuevo = p is None
        if nuevo:
            p = self.personas[uid] = {"uid": uid, "user": _usuario(user), "pidio": _iso(pidio or cuando), "captura": None}
        p["captura"] = _iso(cuando)
        self._guardar(uid, nuevo=nuevo)
        return True

    def _guardar(self, uid, nuevo):
        pass


def _usuario(user):
    return re.sub(r"[^\w.]", "", user or "")[:60]


def texto_persona(p):
    return (f"Instagram `{p['user'] or '?'}` (id `{p['uid']}`)\n- first contact: {p['pidio']}\n- screenshot: {p['captura'] or 'not yet'}\n"
            f"<!-- sara-cf:{json.dumps(p, separators=(',', ':'))} -->")


def texto_cabecera(c):
    return (f"Close Friends list for N. Sara's DM replies send people to the link in her bio; the person then sends a screenshot in the same chat. "
            f"One comment per person (edited when the screenshot arrives). Add them to Close Friends yourself.\n\n"
            f"- asked or reached out: {c['pidieron']}\n- sent a screenshot: {c['capturas']}\n- spots: {c['cupos']} "
            f"(screenshots beyond that wait)\n\nNo message text is stored, only Instagram username and id and the times.")


class ListaGitHub(Lista):
    """The same list kept in one GitHub issue. `pedir(metodo, ruta, cuerpo)` returns the parsed JSON (injectable for tests). Best effort: a
    GitHub error is reported by class only, never raises, and a failed read turns writing off (ok False)."""

    def __init__(self, pedir, escribir=True):
        super().__init__()
        self.pedir, self.escribir = pedir, escribir
        self.issue = None          # issue number once it exists
        self.comentarios = {}      # uid -> comment id
        self.errores = []
        self._cargar()

    def _cargar(self):
        try:
            for i in self.pedir("GET", f"issues?labels={ETIQUETA}&state=all&per_page=100") or []:
                if i.get("title") == TITULO and "pull_request" not in i:
                    self.issue = i["number"]
                    break
            pagina = 1
            while self.issue:
                cs = self.pedir("GET", f"issues/{self.issue}/comments?per_page=100&page={pagina}") or []
                for c in cs:
                    m = MARCA.search(c.get("body") or "")
                    if m:
                        p = json.loads(m.group(1))
                        self.personas[p["uid"]] = {"uid": p["uid"], "user": p.get("user", ""), "pidio": p.get("pidio", ""), "captura": p.get("captura")}
                        self.comentarios[p["uid"]] = c["id"]
                if len(cs) < 100:
                    break
                pagina += 1
        except Exception as e:  # noqa: BLE001
            self.ok = False
            self.errores.append(f"leer la lista: {type(e).__name__}")

    def _guardar(self, uid, nuevo):
        if not (self.escribir and self.ok):
            return
        try:
            if not self.issue:
                r = self.pedir("POST", "issues", {"title": TITULO, "body": texto_cabecera(self.cuentas()), "labels": [ETIQUETA]})
                self.issue = r["number"]
            cuerpo = texto_persona(self.personas[uid])
            if uid in self.comentarios:
                self.pedir("PATCH", f"issues/comments/{self.comentarios[uid]}", {"body": cuerpo})
            else:
                self.comentarios[uid] = self.pedir("POST", f"issues/{self.issue}/comments", {"body": cuerpo})["id"]
            self.pedir("PATCH", f"issues/{self.issue}", {"body": texto_cabecera(self.cuentas())})
        except Exception as e:  # noqa: BLE001
            self.errores.append(f"guardar la lista: {type(e).__name__}")


def desde_entorno(escribir=True):
    """The GitHub-backed list (GITHUB_TOKEN and GITHUB_REPOSITORY as the workflow provides them), or None when they are missing."""
    import os
    tok, repo = os.environ.get("GITHUB_TOKEN", ""), os.environ.get("GITHUB_REPOSITORY", "")
    if not tok or not repo:
        return None
    cab = {"Authorization": f"Bearer {tok}", "Accept": "application/vnd.github+json", "Content-Type": "application/json"}

    def pedir(metodo, ruta, cuerpo=None):
        req = urllib.request.Request(f"https://api.github.com/repos/{repo}/{ruta}", method=metodo, headers=cab,
                                     data=json.dumps(cuerpo).encode() if cuerpo is not None else None)
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.load(r)

    return ListaGitHub(pedir, escribir=escribir)
