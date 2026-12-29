"""freno.py: the brake (N, 29 Dec 2026: if Instagram warns or limits Sara's account, stop "everything she does").

A send that Meta refuses for a limit, a policy, a block or a permission stops every round of that run and opens one issue labelled
sara-freno, with Meta's class and numbers only. While an issue with that label is open (or the issues cannot be read) nothing goes out
in any run: the rounds read and plan, as in simulacro. To let her answer again: look at the account, then close the issue.
"""
import contextlib
import os

ETIQUETA = "sara-freno"
# Meta's numbers for "too much", "not allowed" and "blocked": 4, 17, 32, 613 and 80000 to 80014 rate limits, 9 too many actions, 368 blocked for policy
LIMITES = {4, 9, 17, 32, 368, 613} | set(range(80000, 80015))
PERMISOS = {10} | set(range(200, 300))      # in a private message: not allowed to send
CUENTA_BLOQUEADA = {2534029}                # subcode: the business may not send messages
# about that one person, not about her account: they cannot get messages now
SOLO_ESA_PERSONA, SOLO_ESA_PERSONA_SUB = {551}, {1545041, 2018108, 2018001, 2534014, 2534022, 2018278, 2018065}
CLASES = {"LIMITE", "CHECKPOINT"}
FALLOS_SEGUIDOS = 3                         # as many failed sends in one round also stop it


def _n(e, campo):
    try:
        return int(getattr(e, campo, None) or 0)
    except (TypeError, ValueError):
        return 0


def es_freno(e, privado=True):
    """True when the refusal is about her account. privado=False: a public comment, where 10 and 200 can be about that comment alone."""
    code, sub = _n(e, "code"), _n(e, "subcode")
    if code in LIMITES or sub in CUENTA_BLOQUEADA or getattr(e, "clase", "") in CLASES:
        return True
    if code in SOLO_ESA_PERSONA or sub in SOLO_ESA_PERSONA_SUB:
        return False
    return privado and (code in PERMISOS or getattr(e, "clase", "") == "PERMISO")


class Freno:
    def __init__(self, pedir=None):
        self.pedir = pedir      # pedir(method, route, body) of memoria.pedir_github(), or None (then it holds for this run only)
        self.puesto = False
        self.sin_nota = False   # it is on and could not be written down: the run ends red

    def cargar(self):
        """Reads the open brakes. A list that cannot be read counts as a brake."""
        if self.pedir is None:
            return
        try:
            self.puesto = bool(self.pedir("GET", f"issues?labels={ETIQUETA}&state=open&per_page=5"))
        except Exception as e:  # noqa: BLE001
            print(f"freno: no se pudo leer ({type(e).__name__}); cuenta como puesto")
            self.puesto = True

    def poner(self, detalle):
        """detalle: Meta's class and numbers (responder_sara.linea_segura), never her words nor anybody's."""
        if self.puesto:
            return
        self.puesto = True
        print(f"freno puesto: {detalle}. No sale nada más hasta que alguien cierre la nota {ETIQUETA}.")
        if self.pedir is None:
            return
        nota = {"title": "Sara: stopped by Meta", "labels": [ETIQUETA],
                "body": f"Meta refused something Sara was sending: {detalle}.\n\nNothing of hers goes out from this program while this issue is open. "
                        "Look at the account's status in Instagram first (Settings, Account Status). Close this issue to let her answer again."}
        dueno = os.environ.get("GITHUB_REPOSITORY", "").split("/")[0]
        if dueno:
            nota["assignees"] = [dueno]
        try:
            with contextlib.suppress(Exception):   # it is there already after the first time (422)
                self.pedir("POST", "labels", {"name": ETIQUETA, "color": "b60205"})
            hecho = self.pedir("POST", "issues", nota)
            if isinstance(hecho, dict) and "labels" in hecho and ETIQUETA not in [x.get("name") for x in hecho["labels"]]:
                raise LookupError("sin etiqueta")
        except Exception as e:  # noqa: BLE001
            self.sin_nota = True
            print(f"freno: no se pudo escribir la nota ({type(e).__name__}). Sin ella la próxima corrida vuelve a enviar: poner modo.txt en apagado.")
