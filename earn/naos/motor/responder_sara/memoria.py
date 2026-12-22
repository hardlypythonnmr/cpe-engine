"""memoria.py: who gets nothing from Sara, and how N hears of it.

  Blocked for good: whoever sent a risk signal (seguro.py "escalate"). Kept in the GitHub issues for N as keyed codes
                    (close_friends.codigo). The repository is public: never an id, a handle or a word anyone wrote.
  Held:             whoever wrote something not on her lists in the last 24 h, or after the message she would answer.
                    Nothing is stored: it is read again from the platforms on every run.

If the block list cannot be read or written, or the key behind the codes changed, nothing is sent.
"""
import contextlib
import datetime as dt
import json
import os
import re
import urllib.request

import close_friends as CF
import seguro as SG

ETIQUETA = "sara-responder"
ESPERA = dt.timedelta(hours=24)
POR_NOTA = 100   # people and messages per issue (an issue body holds 65,536 characters)
MARCA = re.compile(r"sara-(no|clave|esc):([0-9a-f]{16})")


class ListaError(Exception):
    """The block list is not usable: nothing may be sent."""


def pedir_github():
    """pedir(method, route, body) against this repository's API, or None outside the workflow."""
    tok, repo = os.environ.get("GITHUB_TOKEN", ""), os.environ.get("GITHUB_REPOSITORY", "")
    if not tok or not repo:
        return None
    cab = {"Authorization": f"Bearer {tok}", "Accept": "application/vnd.github+json", "Content-Type": "application/json"}

    def pedir(metodo, ruta, cuerpo=None):
        req = urllib.request.Request(f"https://api.github.com/repos/{repo}/{ruta}", method=metodo, headers=cab,
                                     data=json.dumps(cuerpo).encode() if cuerpo is not None else None)
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.load(r)

    return pedir


def claves_dm(persona, instagram):
    """The keys of the other side of a private conversation. Instagram comments and messages share the handle."""
    pid, user = str(persona.get("id") or ""), (persona.get("username") or "").lower()
    if not instagram:
        return [f"fb:{pid}"] if pid else []
    return ([f"ig:{user}"] if user else []) + ([f"igid:{pid}"] if pid else [])


class Memoria:
    def __init__(self, codigo=CF.codigo):
        self.codigo = codigo
        self.guardados = set()   # codes of people blocked in earlier runs
        self.avisados = set()    # codes of messages already reported to N
        self.viejo = ""          # text of the earlier notes (they used to mark messages by id)
        self.nuevos = set()      # keys of people flagged in this run (in memory only)
        self.avisos = {}         # message key -> (channel, when, when her post went up)
        self.raro = {}           # person key -> latest time of something not on her lists

    def oir(self, claves, texto, cuando, mensaje, canal, usuario="", post=None, dm=False, ahora=None):
        """One message from somebody else, on any channel. Called for every message read, answered or not."""
        claves = [k for k in claves if k]
        cat = SG.clasificar(texto, usuario, dm=dm, ahora=ahora)[0]
        if cat == "escalate":
            self.nuevos.update(claves)
            self.avisos.setdefault(str(mensaje), (canal, cuando, post))
        elif cat == "skip" and cuando is not None:
            for k in claves:
                self.raro[k] = max(self.raro.get(k, cuando), cuando)

    def bloqueada(self, claves):
        return any(k and (k in self.nuevos or (self.codigo(k) or "") in self.guardados) for k in claves)

    def calla(self, claves, cuando, ahora):
        """True when she sends this person nothing: blocked, or something unrecognised under 24 h old or newer than the message."""
        if self.bloqueada(claves):
            return True
        t = max((self.raro[k] for k in claves if k in self.raro), default=None)
        return t is not None and (ahora - t <= ESPERA or t >= cuando)

    def cargar(self, pedir):
        """Reads every note to N: the blocks, the messages already reported and the key's fingerprint."""
        textos, pagina = [], 1
        try:
            while True:
                lote = pedir("GET", f"issues?labels={ETIQUETA}&state=all&per_page=100&page={pagina}")
                textos += [i.get("body") or "" for i in lote]
                if len(lote) < 100:
                    break
                pagina += 1
        except Exception as e:  # noqa: BLE001  (only the class: an API error message may quote anything)
            raise ListaError(f"no se pudo leer ({type(e).__name__})") from None
        self.viejo = " ".join(textos)
        marcas = MARCA.findall(self.viejo)
        huella = self.codigo("huella-de-la-llave")
        if not huella:
            raise ListaError("no tiene llave para sus códigos")
        llaves = {c for tipo, c in marcas if tipo == "clave"}
        if llaves and huella not in llaves:
            raise ListaError("se hizo con otra llave (cambió SARA_LISTA_SAL o el token): ver LEEME.md")
        self.guardados = {c for tipo, c in marcas if tipo == "no"}
        self.avisados = {c for tipo, c in marcas if tipo == "esc"}

    def guardar(self, pedir):
        """One issue with what is new: where to look, never who or what was said. Returns how many messages it reports."""
        personas = sorted({self.codigo(k) for k in self.nuevos} - self.guardados)
        avisos = [(self.codigo(m), v) for m, v in self.avisos.items()
                  if self.codigo(m) not in self.avisados and f"sara-esc:{m}" not in self.viejo]
        if not personas and not avisos:
            return 0
        for n in range(0, max(len(personas), len(avisos)), POR_NOTA):
            self._nota(pedir, personas[n:n + POR_NOTA], avisos[n:n + POR_NOTA])
        return len(avisos)

    def _nota(self, pedir, personas, avisos):
        lineas = []
        for _, (canal, cuando, post) in avisos:
            privado = "message" in canal
            fecha = cuando.astimezone(dt.timezone.utc).strftime("%Y-%m-%d %H:%M" if privado else "%Y-%m-%d") if cuando else "?"
            lineas.append(f"- {canal}, received {fecha} UTC" + (f", under her post of {post:%Y-%m-%d}" if post else ""))
        marcas = [f"<!-- sara-clave:{self.codigo('huella-de-la-llave')} -->"]
        marcas += [f"<!-- sara-no:{c} -->" for c in personas] + [f"<!-- sara-esc:{c} -->" for c, _ in avisos]
        cuerpo = ("Sara did not answer these and will not answer these people again (possible minor, self-harm, abuse, a threat, "
                  "a sexual disclosure, money or legal). Please read them and decide what to do. This repository is public, so "
                  "nothing about them is written here.\n\n" + "\n".join(lineas) + "\n\n" + "\n".join(marcas))
        nota = {"title": f"Sara: {len(avisos)} message(s) for N", "body": cuerpo, "labels": [ETIQUETA]}
        dueno = os.environ.get("GITHUB_REPOSITORY", "").split("/")[0]
        if dueno:   # assigned to the repository's owner, as Cella's notes are, so that GitHub tells him
            nota["assignees"] = [dueno]
        try:
            with contextlib.suppress(Exception):   # it is there already after the first time (422)
                pedir("POST", "labels", {"name": ETIQUETA, "color": "b60205"})
            hecho = pedir("POST", "issues", nota)
        except Exception as e:  # noqa: BLE001
            raise ListaError(f"no se pudo escribir ({type(e).__name__})") from None
        # GitHub drops labels silently when the token may not set them, and without the label the block would never be read again
        if isinstance(hecho, dict) and "labels" in hecho and ETIQUETA not in [x.get("name") for x in hecho["labels"]]:
            raise ListaError("se escribió sin su etiqueta y no se volvería a leer")
        self.guardados.update(personas)
        self.avisados.update(c for c, _ in avisos)
