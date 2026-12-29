#!/usr/bin/env python3
"""close_friends.py: the Close Friends list for N (16 Dec 2026).

N: "promote as dm me private who wants in, then automatic replies tell them to go to the link and follow the instructions and then send a
screenshot to that same thing and you give me the list, i add them, only 25 spots but we keep track of all the 100-200 who reach out".

Since 29 Dec 2026 (N: "Answer and keep a list") there is no screenshot step: whoever writes "privado" gets one answer (they are on the
list, Close Friends opens on 12 January, no promise of a place) and one entry here. One GitHub issue "Sara Close Friends: list", one
comment per person, the count in the issue body. A person is a marker inside the comment (`<!-- sara-cf:{json} -->`), so a new run reads
the list back from GitHub and never lists or answers anyone twice.

The repository is public, so no name, username, Instagram id or message text is written there: only a code, the time they asked and
whether they were answered. The code is a keyed hash of the id (HMAC-SHA256, key from SARA_LISTA_SAL or, failing that, the Instagram
token): the same person gets the same code every run, and the code cannot be turned back into an id without the key. N finds the person in
Sara's inbox by the time. Without a key nothing is written."""
import datetime as dt
import hashlib
import hmac
import json
import os
import re
import urllib.request

TITULO = "Sara Close Friends: list"
ETIQUETA = "sara-closefriends"
CUPOS = 25
MARCA = re.compile(r"<!-- sara-cf:(\{.*?\}) -->")


def _clave():
    return (os.environ.get("SARA_LISTA_SAL") or os.environ.get("SARA_INSTAGRAM_TOKEN") or "").encode("utf-8")


def codigo(uid, clave=None):
    """A stable code for a person or an item that cannot be turned back into its id without the key. None when there is no key."""
    clave = _clave() if clave is None else clave
    if not clave:
        return None
    return hmac.new(clave, f"sara:{uid}".encode("utf-8"), hashlib.sha256).hexdigest()[:16]


def _iso(cuando):
    if isinstance(cuando, dt.datetime):
        return cuando.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return str(cuando)


class Lista:
    """In memory. `personas`: code -> {"c", "pidio", "dicho"}; pidio is an ISO time in UTC, dicho is True once she answered. With no key the
    code is the id itself, which stays in memory only (ListaGitHub writes nothing then)."""

    def __init__(self, clave=None):
        self.clave = _clave() if clave is None else clave
        self.personas = {}
        self.ok = True   # False when the saved list could not be read: nothing is written then, so nobody is listed twice

    def _k(self, uid):
        return codigo(uid, self.clave) or str(uid)

    def pidio(self, uid):
        return self._k(uid) in self.personas

    def dicho(self, uid):
        """True when she already told this person that they are on the list."""
        return bool((self.personas.get(self._k(uid)) or {}).get("dicho"))

    def cuentas(self):
        return {"pidieron": len(self.personas), "cupos": CUPOS}

    def anotar(self, uid, cuando, dicho=False):
        """Lists the person, or marks that they were answered. True when they are new to the list."""
        k = self._k(uid)
        p = self.personas.get(k)
        if p and (p["dicho"] or not dicho):
            return False
        self.personas[k] = {"c": k, "pidio": (p or {}).get("pidio") or _iso(cuando), "dicho": dicho}
        self._guardar(k, nuevo=p is None)
        return p is None

    def _guardar(self, k, nuevo):
        pass


def _legible(iso):
    """The time as N reads it in the inbox: UTC and Medellin (UTC-5, no summer time)."""
    try:
        t = dt.datetime.strptime(iso, "%Y-%m-%dT%H:%M:%SZ")
    except ValueError:
        return iso
    return f"{t:%Y-%m-%d %H:%M} UTC, {t - dt.timedelta(hours=5):%Y-%m-%d %H:%M} in Medellin"


def texto_persona(p):
    return (f"Person `{p['c']}`\n- asked: {_legible(p['pidio'])}\n- answered: {'yes' if p['dicho'] else 'no'}\n"
            f"<!-- sara-cf:{json.dumps(p, separators=(',', ':'))} -->")


def texto_cabecera(c):
    return (f"People who wrote \"privado\" to Sara, for Close Friends on 12 January. One comment per person. This repository is public, so no name, "
            f"username, id or message is written here: to add someone, open Sara's Instagram inbox, find the chat with a message at that time, "
            f"and add them to Close Friends yourself.\n\n- on the list: {c['pidieron']}\n- spots: {c['cupos']}")


class ListaGitHub(Lista):
    """The same list kept in one GitHub issue. `pedir(metodo, ruta, cuerpo)` returns the parsed JSON (injectable for tests). Best effort: a
    GitHub error is reported by class only, never raises, and a failed read turns writing off (ok False)."""

    def __init__(self, pedir, escribir=True, clave=None):
        super().__init__(clave=clave)
        self.pedir, self.escribir = pedir, escribir
        self.issue = None          # issue number once it exists
        self.comentarios = {}      # code -> comment id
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
                        k = p.get("c") or (self._k(p["uid"]) if p.get("uid") else None)
                        if not k:
                            continue
                        self.personas[k] = {"c": k, "pidio": p.get("pidio", ""), "dicho": bool(p.get("dicho"))}
                        self.comentarios[k] = c["id"]
                if len(cs) < 100:
                    break
                pagina += 1
        except Exception as e:  # noqa: BLE001
            self.ok = False
            self.errores.append(f"leer la lista: {type(e).__name__}")

    def _guardar(self, k, nuevo):
        if not (self.escribir and self.ok and self.clave):
            return
        try:
            if not self.issue:
                r = self.pedir("POST", "issues", {"title": TITULO, "body": texto_cabecera(self.cuentas()), "labels": [ETIQUETA]})
                self.issue = r["number"]
            cuerpo = texto_persona(self.personas[k])
            if k in self.comentarios:
                self.pedir("PATCH", f"issues/comments/{self.comentarios[k]}", {"body": cuerpo})
            else:
                self.comentarios[k] = self.pedir("POST", f"issues/{self.issue}/comments", {"body": cuerpo})["id"]
            if nuevo:
                self.pedir("PATCH", f"issues/{self.issue}", {"body": texto_cabecera(self.cuentas())})
        except Exception as e:  # noqa: BLE001
            self.errores.append(f"guardar la lista: {type(e).__name__}")


def desde_entorno(escribir=True):
    """The GitHub-backed list (GITHUB_TOKEN and GITHUB_REPOSITORY as the workflow provides them), or None when they are missing."""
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
