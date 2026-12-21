#!/usr/bin/env python3
"""Two posting runs finish together. Each changes a neighbouring row of the ledger; both must survive. python3 prueba_guardar_libro.py"""
import csv, io, json, subprocess, sys, tempfile
from pathlib import Path

AQUI = Path(__file__).resolve().parent
COLS = "slug,canal,issue,version,cita,url_reel,publicado_utc"


def sh(cwd, *a, ok=True):
    p = subprocess.run(list(a), cwd=cwd, capture_output=True, text=True)
    assert p.returncode == 0 or not ok, (a, p.stderr)
    return p


def escribe(d, ruta, texto):
    p = d / ruta
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(texto.encode("utf-8"))


def ledger(filas, fin):
    return fin.join([COLS] + filas) + fin


def caso(fin):
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        sh(tmp, "git", "init", "-q", "--bare", "-b", "main", "origin.git")
        sh(tmp, "git", "clone", "-q", "origin.git", "a")
        a = tmp / "a"
        cita = '"dos líneas,\ncon coma y ""comillas"""'
        base = ["x,reel,,1,,,", "uno,historia,,1," + cita + ",,", "dos,imagen,,1,,,", "tres,historia,,1,,,"]
        escribe(a, "m/publicados.csv", ledger(base, fin))
        escribe(a, "m/errores.csv", "cuando,que\n1,viejo\n")
        escribe(a, "m/contenedores.json", json.dumps({"1": "h1"}, indent=2) + "\n")
        for c in (a,):
            sh(c, "git", "config", "user.email", "t@t"), sh(c, "git", "config", "user.name", "t")
        sh(a, "git", "add", "-A"), sh(a, "git", "commit", "-qm", "base"), sh(a, "git", "push", "-q", "origin", "HEAD:main")
        sh(tmp, "git", "clone", "-q", "--depth", "1", (tmp / "origin.git").as_uri(), "b")   # the runner checks out depth 1
        b = tmp / "b"
        sh(b, "git", "config", "user.email", "t@t"), sh(b, "git", "config", "user.name", "t")
        # run A publishes "uno", run B publishes "dos": neighbouring rows, same files
        for d, i, url, clave, err in ((a, 1, "https://a", "2", "2,de A"), (b, 2, "https://b", "3", "3,de B")):
            filas = list(base)
            filas[i] = filas[i][:-2] + f",{url},2026-12-21T22:41:31Z"
            escribe(d, "m/publicados.csv", ledger(filas, fin))
            escribe(d, "m/errores.csv", "cuando,que\n1,viejo\n" + err + "\n")
            escribe(d, "m/contenedores.json", json.dumps({"1": "h1", clave: "h" + clave}, indent=2) + "\n")
            sh(d, "git", "add", "-A"), sh(d, "git", "commit", "-qm", f"publicar {clave}")
        sh(a, "git", "push", "-q", "origin", "HEAD:main")
        assert sh(b, "git", "push", "-q", "origin", "HEAD:main", ok=False).returncode != 0
        sh(b, "git", "fetch", "-q")
        assert sh(b, "git", "merge-tree", "--write-tree", "HEAD", "origin/main", ok=False).returncode != 0, "git alone should clash"
        escribe(b, "suelto.txt", "left outside the commit\n")
        sh(b, sys.executable, str(AQUI / "guardar_libro.py"))
        sh(b, "git", "push", "-q", "origin", "HEAD:main")
        sh(tmp, "git", "clone", "-q", "origin.git", "fin")
        f = tmp / "fin"
        texto = (f / "m/publicados.csv").read_bytes().decode("utf-8")
        filas = list(csv.DictReader(io.StringIO(texto, newline="")))
        assert [r["slug"] for r in filas] == ["x", "uno", "dos", "tres"], filas
        assert [r["url_reel"] for r in filas] == ["", "https://a", "https://b", ""], filas
        assert filas[1]["cita"] == 'dos líneas,\ncon coma y "comillas"', repr(filas[1]["cita"])
        assert texto.count(fin) >= 5 and texto.endswith(fin)
        assert (f / "m/errores.csv").read_text() == "cuando,que\n1,viejo\n2,de A\n3,de B\n"
        assert json.loads((f / "m/contenedores.json").read_text()) == {"1": "h1", "2": "h2", "3": "h3"}
        assert not (f / "suelto.txt").exists()


for fin in ("\r\n", "\n"):
    caso(fin)
print("ok: both runs' rows survive (CRLF and LF)")
