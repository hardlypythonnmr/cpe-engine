"""memoria.py: who gets nothing from Sara, and how N hears of it.

  Blocked for good: whoever sent a risk signal (seguro.py "escalate"). Kept in the GitHub issues for N as keyed codes
                    (close_friends.codigo). The repository is public: never an id, a handle or a word anyone wrote.
                    A flag from a comment writes NOTHING in it (a note would point at the comment). It goes to the private
                    repository (notas_privadas.py) or, without one, nowhere: the comment is read again on every run.
  Held:             whoever wrote about something heavy (a death, illness, violence, a breakup: amplio.duro) in the last
                    HORAS_DELICADO hours, on any channel. Nothing is stored: it is read again on every run.
                    A message that is merely not on her lists silences only itself (N, 29 Dec 2026).
  Helped:           whoever got the fixed message with help lines (private messages only). Once per person, ever: a keyed code too.

If the block list cannot be read or written, or the key behind the codes changed, nothing is sent.
"""
import contextlib
import datetime as dt
import json
import os
import re
import sys
import urllib.request

import amplio as A
import close_friends as CF

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))   # at the end: motor/ has generic names
import notas_privadas as NP  # noqa: E402

ETIQUETA = "sara-responder"
POR_NOTA = 100   # people and messages per issue (an issue body holds 65,536 characters)
MARCA = re.compile(r"sara-(no|clave|esc|ayuda):([0-9a-f]{16})")
HORAS_DELICADO = 72


class ListaError(Exception):
    """The block list is not usable: nothing may be sent."""


def _api(tok, repo):
    cab = {"Authorization": f"Bearer {tok}", "Accept": "application/vnd.github+json", "Content-Type": "application/json"}

    def pedir(metodo, ruta, cuerpo=None):
        req = urllib.request.Request(f"https://api.github.com/repos/{repo}/{ruta}", method=metodo, headers=cab,
                                     data=json.dumps(cuerpo).encode() if cuerpo is not None else None)
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.load(r)

    return pedir


def pedir_github():
    """pedir(method, route, body) against this repository's API, or None outside the workflow."""
    tok, repo = os.environ.get("GITHUB_TOKEN", ""), os.environ.get("GITHUB_REPOSITORY", "")
    return _api(tok, repo) if tok and repo else None


def pedir_privado():
    """pedir() against the private notes repository; None when it is not configured, ListaError when it is and cannot be used."""
    try:
        p = NP.privado()
    except NP.NotasError as e:
        raise ListaError(str(e)) from None
    return _api(*p) if p else None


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
        self.nuevos = set()      # keys of people flagged in a private message in this run (in memory only)
        self.de_comentarios = set()   # keys of people flagged in a comment: written to the private repository or nowhere
        self.avisos = {}         # message key -> (channel, when, link of the post)
        self.delicado = set()    # keys of people who wrote about something heavy these days
        self.ayudados = set()    # codes of people who got the help lines, in this run or before
        self.ayudas = set()      # the ones of this run, still to be written down

    def oir(self, claves, texto, cuando, mensaje, canal, ahora=None, enlace=""):
        """One message from somebody else, on any channel. Called for every message read, answered or not."""
        claves = [k for k in claves if k]
        if A.riesgo(texto):
            (self.nuevos if canal.endswith("message") else self.de_comentarios).update(claves)
            self.avisos.setdefault(str(mensaje), (canal, cuando, enlace))
        elif cuando is not None and ahora is not None and ahora - cuando <= dt.timedelta(hours=HORAS_DELICADO) and A.duro(texto):
            self.delicado.update(claves)

    def bloqueada(self, claves):
        return any(k and (k in self.nuevos or k in self.de_comentarios or (self.codigo(k) or "") in self.guardados) for k in claves)

    def calla(self, claves):
        """True when she sends this person nothing light: blocked, or something heavy from them in the last days."""
        return self.bloqueada(claves) or any(k in self.delicado for k in claves)

    def ayudada(self, claves):
        return any(k and (self.codigo(k) or k) in self.ayudados for k in claves)

    def anotar_ayuda(self, claves):
        nuevas = {self.codigo(k) or k for k in claves if k} - self.ayudados
        self.ayudas |= nuevas
        self.ayudados |= nuevas

    def cargar(self, pedir, privado=None):
        """Reads every note to N, private ones too: the blocks, the messages already reported and the key's fingerprint."""
        def leer(de):
            textos, pagina = [], 1
            while True:
                lote = de("GET", f"issues?labels={ETIQUETA}&state=all&per_page=100&page={pagina}")
                textos += [i.get("body") or "" for i in lote]
                if len(lote) < 100:
                    return textos
                pagina += 1

        try:
            textos = leer(pedir)
        except Exception as e:  # noqa: BLE001  (only the class: an API error message may quote anything)
            raise ListaError(f"no se pudo leer ({type(e).__name__})") from None
        if privado is not None:
            try:
                textos += leer(privado)
            except Exception:  # noqa: BLE001
                raise ListaError(NP.FALLA) from None
        self.viejo = " ".join(textos)
        marcas = MARCA.findall(self.viejo)
        huella = self.codigo("huella-de-la-llave")
        if not huella:
            raise ListaError("no tiene llave para sus códigos")
        llaves = {c for tipo, c in marcas if tipo == "clave"}
        if llaves and huella not in llaves:
            raise ListaError("se hizo con otra llave (cambió SARA_LISTA_SAL): vuelve a poner la anterior. No borres las líneas sara-clave "
                             "sin preguntarle al dueño: desbloquea a todos (LEEME.md)")
        self.guardados = {c for tipo, c in marcas if tipo == "no"}
        self.avisados = {c for tipo, c in marcas if tipo == "esc"}
        self.ayudados = {c for tipo, c in marcas if tipo == "ayuda"}

    def guardar(self, pedir, privado=None):
        """With a private repository, everything new goes there. Without one, only what came from private messages is written, in the
        public repository as keyed codes; a flag from a comment is written nowhere. Returns how many messages it reports."""
        claves = self.nuevos | self.de_comentarios if privado is not None else self.nuevos
        personas = sorted({self.codigo(k) for k in claves} - self.guardados)
        avisos = [(self.codigo(m), v) for m, v in self.avisos.items()
                  if (privado is not None or v[0].endswith("message"))
                  and self.codigo(m) not in self.avisados and f"sara-esc:{m}" not in self.viejo]
        ayudas = sorted(self.ayudas)
        if not personas and not avisos and not ayudas:
            return 0
        for n in range(0, max(len(personas), len(avisos), len(ayudas)), POR_NOTA):
            self._nota(privado or pedir, personas[n:n + POR_NOTA], avisos[n:n + POR_NOTA], privado is not None, ayudas[n:n + POR_NOTA])
        self.ayudas = set()
        return len(avisos)

    def _nota(self, pedir, personas, avisos, en_privado, ayudas=()):
        lineas = []
        for _, (canal, cuando, enlace) in avisos:
            linea = f"- {canal}"
            if cuando is not None:
                linea += f", received {cuando.astimezone(dt.timezone.utc):%Y-%m-%d %H:%M} UTC"
            lineas.append(linea + (f", post: {enlace}" if en_privado and enlace else ""))
        marcas = [f"<!-- sara-clave:{self.codigo('huella-de-la-llave')} -->"]
        marcas += [f"<!-- sara-no:{c} -->" for c in personas] + [f"<!-- sara-esc:{c} -->" for c, _ in avisos]
        marcas += [f"<!-- sara-ayuda:{c} -->" for c in ayudas]
        cuerpo = ("Sara's program keeps its codes here. Nothing to do.\n\n" + "\n".join(marcas) if not avisos and not personas else
                  "Sara does not chat with these people any more (possible minor, self-harm, abuse, a threat, a sexual disclosure, money or legal). "
                  "Please read their messages and decide what to do. "
                  + ("Nothing they wrote is copied here.\n\n" if en_privado else
                     "This repository is public, so nothing about them is written here.\n\n")
                  + "\n".join(lineas) + "\n\n" + "\n".join(marcas))
        nota = {"title": f"Sara: {len(avisos)} message(s) for N" if avisos or personas else "Sara: codes", "body": cuerpo, "labels": [ETIQUETA]}
        dueno = os.environ.get("GITHUB_REPOSITORY", "").split("/")[0]
        if dueno:   # assigned to the repository's owner, as Cella's notes are, so that GitHub tells him
            nota["assignees"] = [dueno]
        try:
            with contextlib.suppress(Exception):   # it is there already after the first time (422)
                pedir("POST", "labels", {"name": ETIQUETA, "color": "b60205"})
            hecho = pedir("POST", "issues", nota)
        except Exception as e:  # noqa: BLE001
            raise ListaError(NP.FALLA if en_privado else f"no se pudo escribir ({type(e).__name__})") from None
        # GitHub drops labels silently when the token may not set them, and without the label the block would never be read again
        if isinstance(hecho, dict) and "labels" in hecho and ETIQUETA not in [x.get("name") for x in hecho["labels"]]:
            raise ListaError(NP.FALLA if en_privado else "se escribió sin su etiqueta y no se volvería a leer")
        self.guardados.update(personas)
        self.avisados.update(c for c, _ in avisos)
