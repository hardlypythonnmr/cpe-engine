#!/usr/bin/env python3
"""Covers of Reels (N, 29-dec-2026: "make the Reel covers match"; "The reels stay as they are. The cover can change, I like that").

The approved fingerprint of a Reel (publicados.csv) covers its video and its caption, never a cover; that is why ig.py refused --portada-url
(F3, C-05). A cover now has a fingerprint of its own: portadas.json, one line per slug with the sha256 of the approved picture and N's words.
Only that exact picture can travel, and only as cover_url of its own Reel:

  aprobada(slug)            the row of portadas.json, or None
  para(slug, carpeta)       the public address of the cover if the file in the piece's folder is the approved one AND the address serves
                            exactly those bytes; "" in any other case (the Reel then goes out as always, with its first frame)
  exigir(slug, url)         ig.py's gate: what the address serves has to be the approved picture; if not, it stops

  python3 portadas.py aprobar <slug> [<slug> ...] --cita "<N's words>"     writes the rows from cola/aprobar/<slug>/portada-ig.jpg
  python3 portadas.py revisar                                              every row against its file
"""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.normpath(os.path.join(AQUI, "..", "..", "..", ".."))  # the repo
COLA = os.path.normpath(os.path.join(AQUI, "..", "..", "cola", "aprobar"))
RUTA = os.path.join(AQUI, "portadas.json")
ARCHIVO = "portada-ig.jpg"
TOPE = 8 * 1024 * 1024  # Meta: JPEG, 8 MB


def leer(ruta=None):
    try:
        with open(ruta or RUTA, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return {}


def aprobada(slug, ruta=None):
    r = leer(ruta).get(slug)
    return r if r and re.fullmatch(r"[0-9a-f]{64}", r.get("sha256", "")) and (r.get("cita") or "").strip() else None


def sha_de(datos):
    return hashlib.sha256(datos).hexdigest()


def bajar(url, abrir=None):
    """The bytes the address serves, or None."""
    try:
        with (abrir or (lambda u: urllib.request.urlopen(u, timeout=60)))(url) as r:
            b = r.read(TOPE + 1)
    except (urllib.error.URLError, OSError, ValueError):
        return None
    return b if len(b) <= TOPE else None


def direccion(slug, repo=None, commit=None):
    """The file in this public repo at the commit that is checked out (the Action's checkout of main)."""
    repo = repo or os.environ.get("GITHUB_REPOSITORY", "")
    if not commit:
        p = subprocess.run(["git", "-C", AQUI, "rev-parse", "HEAD"], capture_output=True, text=True)
        commit = p.stdout.strip()
    if not re.fullmatch(r"[A-Za-z0-9-]+/[A-Za-z0-9._-]+", repo) or not re.fullmatch(r"[0-9a-f]{40}", commit):
        return ""
    return f"https://raw.githubusercontent.com/{repo}/{commit}/earn/naos/cola/aprobar/{slug}/{ARCHIVO}"


def para(slug, carpeta=None, ruta=None, url=None, abrir=None):
    fila = aprobada(slug, ruta)
    if not fila:
        return ""
    f = os.path.join(carpeta or os.path.join(COLA, slug), ARCHIVO)
    try:
        with open(f, "rb") as g:
            datos = g.read()
    except OSError:
        print("PORTADA-NO the approved cover is not in the folder; the Reel goes out without one")
        return ""
    if sha_de(datos) != fila["sha256"]:
        print("PORTADA-NO the picture in the folder is not the approved one; the Reel goes out without a cover")
        return ""
    url = url if url is not None else direccion(slug)
    if not url or bajar(url, abrir) != datos:
        print("PORTADA-NO the public address does not serve the approved picture; the Reel goes out without a cover")
        return ""
    return url


def exigir(slug, url, ruta=None, abrir=None):
    fila = aprobada(slug, ruta)
    if not fila:
        sys.exit("NO SE PREPARA: esta pieza no tiene una portada aprobada en portadas.json (F3, C-05)")
    datos = bajar(url, abrir)
    if datos is None or sha_de(datos) != fila["sha256"]:
        sys.exit("NO SE PREPARA: lo que sirve --portada-url no es la portada aprobada (sha256 distinto o no responde) (F3, C-05)")
    return fila


def fallas(datos):
    """JPEG, 1080 x 1920, under 8 MB."""
    if len(datos) > TOPE:
        return "over 8 MB"
    if datos[:3] != b"\xff\xd8\xff":
        return "not a JPEG"
    i = 2
    while i + 9 < len(datos):
        if datos[i] != 0xFF:
            return "broken JPEG"
        m, n = datos[i + 1], int.from_bytes(datos[i + 2:i + 4], "big")
        if m in (0xC0, 0xC1, 0xC2):
            alto, ancho = int.from_bytes(datos[i + 5:i + 7], "big"), int.from_bytes(datos[i + 7:i + 9], "big")
            return "" if (ancho, alto) == (1080, 1920) else f"{ancho} x {alto}, not 1080 x 1920"
        i += 2 + n
    return "no size in the JPEG"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="orden", required=True)
    a = sub.add_parser("aprobar")
    a.add_argument("slugs", nargs="+")
    a.add_argument("--cita", required=True)
    sub.add_parser("revisar")
    o = ap.parse_args()
    filas, mal = leer(), []
    if o.orden == "aprobar":
        if len(o.cita.strip()) < 12:
            sys.exit("--cita lleva las palabras de N")
        for s in o.slugs:
            f = os.path.join(COLA, s, ARCHIVO)
            datos = open(f, "rb").read() if os.path.exists(f) else b""
            por = fallas(datos) if datos else "no file"
            if por:
                mal.append(f"{s}: {por}")
                continue
            filas[s] = {"sha256": sha_de(datos), "cita": o.cita.strip()}
        with open(RUTA, "w", encoding="utf-8") as g:
            json.dump(dict(sorted(filas.items())), g, indent=1, ensure_ascii=False)
            g.write("\n")
    else:
        for s, r in filas.items():
            f = os.path.join(COLA, s, ARCHIVO)
            if not os.path.exists(f) or sha_de(open(f, "rb").read()) != r["sha256"]:
                mal.append(f"{s}: the file is not the approved one")
    print(f"{len(filas)} covers in the list" + ("; " + "; ".join(mal) if mal else ", all right"))
    sys.exit(1 if mal else 0)


if __name__ == "__main__":
    main()
