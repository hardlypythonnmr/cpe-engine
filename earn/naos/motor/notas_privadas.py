"""notas_privadas.py: the private repository for notes that must not be public (secrets SARA_NOTAS_REPO and SARA_NOTAS_TOKEN).

Sara (responder_sara/memoria.py) writes there what she flags, and Cella (comentarios/cella.py) her notes for N. Neither secret set:
there is none. Anything else that is not a working private repository raises NotasError, and whoever called sends nothing.
"""
import json
import os
import re
import urllib.error
import urllib.request

# One line for every failure, a failed read and a failed write alike: the public log must not show that there was something to write.
FALLA = "no se pudo usar con las notas privadas (SARA_NOTAS_REPO / SARA_NOTAS_TOKEN)"


class NotasError(Exception):
    """The private repository is configured and cannot be used."""


class Cliente:
    """The private repository with kanban_sync.GitHub's shape (.repo, .pedir), and silent: it prints nothing and retries nothing.
    Every failure is the same NotasError."""

    def __init__(self, token, repo):
        self.token, self.repo = token, repo

    def pedir(self, metodo, ruta, datos=None, url=None):
        req = urllib.request.Request(url or f"https://api.github.com{ruta}", method=metodo,
                                     data=json.dumps(datos).encode() if datos is not None else None,
                                     headers={"Authorization": f"Bearer {self.token}", "Accept": "application/vnd.github+json",
                                              "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                cuerpo = r.read()
                return json.loads(cuerpo) if cuerpo else None
        except Exception:  # noqa: BLE001
            raise NotasError(FALLA) from None


def privado():
    """(token, "owner/name") of the private notes repository, or None when neither secret is set."""
    repo = os.environ.get("SARA_NOTAS_REPO", "").strip()
    token = os.environ.get("SARA_NOTAS_TOKEN", "").strip()
    if not repo and not token:
        return None
    if not token or not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repo) \
            or repo.lower() == os.environ.get("GITHUB_REPOSITORY", "").strip().lower():
        raise NotasError(FALLA)
    cab = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json", "Content-Type": "application/json"}
    base = f"https://api.github.com/repos/{repo}"
    try:
        with urllib.request.urlopen(urllib.request.Request(base, headers=cab), timeout=30) as r:
            es_privado = json.load(r).get("private") is True
    except Exception:  # noqa: BLE001  (an API error message may quote anything)
        raise NotasError(FALLA) from None
    if not es_privado:
        raise NotasError(FALLA)
    # Writing must work too, and is tried on every run: a token that only reads would otherwise turn a run red only when there
    # is something to write, which would show it. Adding a label that is there already changes nothing (422).
    alta = urllib.request.Request(f"{base}/labels", method="POST", headers=cab,
                                  data=json.dumps({"name": "sara-responder", "color": "b60205"}).encode())
    try:
        with urllib.request.urlopen(alta, timeout=30):
            pass
    except urllib.error.HTTPError as e:
        if e.code != 422:
            raise NotasError(FALLA) from None
    except Exception:  # noqa: BLE001
        raise NotasError(FALLA) from None
    return token, repo
