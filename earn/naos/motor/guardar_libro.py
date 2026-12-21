#!/usr/bin/env python3
"""guardar_libro: put this run's ledger commit on top of origin/main when another run pushed first.

publicar.yml calls it after a rejected push. It replays HEAD's own changes (HEAD~1..HEAD) onto origin/main record by record,
so two posts that finish together cannot lose each other's rows (21 Dec 2026: ha-story-school-6 was posted and not recorded).
CSV ledgers by row (rows with slug, canal and version are updated in place), JSON objects by key. Stdlib only."""
import collections, csv, io, json, subprocess, sys
from pathlib import Path

CLAVE = ("slug", "canal", "version")


def git(*a):
    p = subprocess.run(["git", *a], capture_output=True, text=True)
    if p.returncode:
        raise SystemExit(f"guardar_libro: git {a[0]}: {p.stderr.strip()[:300]}")
    return p.stdout


def en(rev, ruta):
    p = subprocess.run(["git", "show", f"{rev}:{ruta}"], capture_output=True)
    return p.stdout.decode("utf-8") if p.returncode == 0 else None


def registros(texto):
    """Raw CSV records, each with its own line ending; a quoted field may span lines."""
    out, buf = [], ""
    for linea in io.StringIO(texto, newline=""):
        buf += linea
        if buf.count('"') % 2 == 0:
            out.append(buf)
            buf = ""
    return out + ([buf] if buf else [])


def unir_csv(base, ours, theirs):
    b, o, t = registros(base or ""), registros(ours), registros(theirs or "")
    if not t:
        return ours
    fin = "\r\n" if t[0].endswith("\r\n") else "\n"
    pelado = lambda r: r.rstrip("\r\n")
    campos = lambda r: next(csv.reader([pelado(r)] if "\n" not in pelado(r) else io.StringIO(pelado(r), newline="")), [])
    cab = campos(o[0]) if o else []
    cols = [cab.index(c) for c in CLAVE] if all(c in cab for c in CLAVE) else None

    def clave(r):
        f = campos(r)
        return tuple(f[i] for i in cols) if cols and len(f) > max(cols) else None

    antes, despues = collections.Counter(map(pelado, b)), collections.Counter(map(pelado, o))
    quitadas = antes - despues
    viejas = collections.defaultdict(list)
    for r in b:
        if quitadas[pelado(r)] and clave(r) is not None:
            viejas[clave(r)].append(pelado(r))
    res = [pelado(r) for r in t]
    faltan = despues - antes
    for r in o:
        fila = pelado(r)
        if not faltan[fila]:
            continue
        faltan[fila] -= 1
        k = clave(r)
        if k is not None and viejas[k]:                      # this run changed that row: change it where it is
            vieja = viejas[k].pop(0)
            quitadas[vieja] -= 1
            i = res.index(vieja) if vieja in res else next((i for i, x in enumerate(res) if clave(x) == k), None)
            if i is not None:
                res[i] = fila
                continue
        res.append(fila)
    for fila, n in (+quitadas).items():                      # rows this run deleted
        for _ in range(n):
            if fila in res:
                res.remove(fila)
    return "".join(r + fin for r in res)


def unir_json(base, ours, theirs):
    b, o, t = json.loads(base or "{}"), json.loads(ours), json.loads(theirs or "{}")
    if not all(isinstance(x, dict) for x in (b, o, t)):
        return ours
    for k, v in o.items():
        if k not in b or b[k] != v:
            t[k] = v
    for k in b:
        if k not in o:
            t.pop(k, None)
    lineas = ours.split("\n")
    sangria = len(lineas[1]) - len(lineas[1].lstrip(" ")) if len(lineas) > 1 else 0
    return json.dumps(t, ensure_ascii=False, indent=sangria or None) + ("\n" if ours.endswith("\n") else "")


def unir(ruta, base, ours, theirs):
    if theirs is None or theirs == base:
        return ours
    if ruta.endswith(".csv"):
        return unir_csv(base, ours, theirs)
    if ruta.endswith(".json"):
        return unir_json(base, ours, theirs)
    raise SystemExit(f"guardar_libro: {ruta} changed on both sides and is not a ledger")


def main():
    rutas = [r for r in git("diff", "--name-only", "HEAD~1", "HEAD").split("\n") if r]
    mensaje = git("log", "-1", "--format=%B").strip()
    antes = {r: en("HEAD~1", r) for r in rutas}
    mio = {r: en("HEAD", r) for r in rutas}
    git("fetch", "-q", "origin", "main")
    punta = git("rev-parse", "FETCH_HEAD").strip()           # a depth-1 checkout may not move origin/main
    nuevo = {r: unir(r, antes[r], mio[r], en(punta, r)) for r in rutas if mio[r] is not None}
    git("reset", "-q", punta)                                # HEAD and index move to theirs; files on disk stay
    for ruta, texto in nuevo.items():
        p = Path(ruta)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(texto.encode("utf-8"))
        git("add", "--sparse", "--", ruta)
    if not git("diff", "--cached", "--name-only").strip():
        print("guardar_libro: theirs already holds these rows")
        return 0
    git("commit", "-q", "-m", mensaje)
    return 0


if __name__ == "__main__":
    sys.exit(main())
