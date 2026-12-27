#!/usr/bin/env python3
"""despachar_una_vez: dispatch the one-off posting workflows whose GitHub cron never fired (the scheduler stopped for this repo
on 2026-12-15 after 14:26Z). Stdlib only, dry by default; --de-verdad dispatches. A workflow is DUE when its cron time is
<= now (no early start) and now < hasta (hasta from the file, else cron time + 3 h) and it has no run yet. At most 12 per run.
Dispatching a one-off workflow only starts its own steps (wait, refuse after hasta, dispatch publicar.yml, disable itself);
publicar.yml keeps its valve, approval, keys and claim."""
import argparse, datetime as dt, json, os, re, subprocess, sys, time

UTC = dt.timezone.utc
VENTANA = dt.timedelta(0)  # NAOS one-offs have no wait step: never fire before the cron time
MAX_POR_VUELTA = 12
PATRON = re.compile(r"\.github/workflows/(publicar|mover)-una-vez-[^/]+\.ya?ml$")
RE_CRON = re.compile(r'^\s*-?\s*cron:\s*["\']?\s*(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s+\*\s*["\']?\s*$', re.M)
RE_HASTA = re.compile(r"hasta=\$\(date -u -d (\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ) ")


def _iso(s):
    return dt.datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)


def leer(texto, ahora):
    """(cron_time or None, hasta or None) from a workflow file's text."""
    m = RE_CRON.search(texto)
    hora = None
    if m:
        mi, h, d, mes = (int(x) for x in m.groups())
        try:
            hora = dt.datetime(ahora.year, mes, d, h, mi, tzinfo=UTC)
            if hora - ahora > dt.timedelta(days=300):
                hora = hora.replace(year=ahora.year - 1)
            elif ahora - hora > dt.timedelta(days=300):  # a January cron read in December belongs to next year
                hora = hora.replace(year=ahora.year + 1)
        except ValueError:
            hora = None
    h = RE_HASTA.search(texto)
    return hora, (_iso(h.group(1)) if h else None)


def veredicto(hora, hasta, ahora, corrio):
    """(DUE|NO, reason)"""
    if hora is None:
        return False, "sin cron"
    if hasta is None:
        hasta = hora + dt.timedelta(hours=3)
    if corrio:
        return False, "ya tiene un run"
    if ahora >= hasta:
        return False, "vencido (hasta %s)" % hasta.strftime("%Y-%m-%dT%H:%MZ")
    if hora > ahora + VENTANA:
        return False, "aun no (cron %s)" % hora.strftime("%Y-%m-%dT%H:%MZ")
    return True, "DEBIDO (cron %s, hasta %s)" % (hora.strftime("%Y-%m-%dT%H:%MZ"), hasta.strftime("%Y-%m-%dT%H:%MZ"))


def gh(args, metodo="GET"):
    cmd = ["gh", "api"] + (["-X", metodo] if metodo != "GET" else []) + args
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    if r.returncode:
        raise RuntimeError("gh api failed: " + (r.stderr or "")[:200].strip())
    return json.loads(r.stdout) if r.stdout.strip() else {}


def activos(repo, api=gh):
    out, pag = [], 1
    while True:
        r = api(["repos/%s/actions/workflows?per_page=100&page=%d" % (repo, pag)])
        lote = r.get("workflows", [])
        out += [w for w in lote if w.get("state") == "active" and PATRON.search(w.get("path", ""))]
        if len(lote) < 100:
            return out
        pag += 1


def correr(repo, raiz, ahora, de_verdad, api=gh, maximo=MAX_POR_VUELTA, leer_archivo=None):
    leer_archivo = leer_archivo or (lambda p: open(os.path.join(raiz, p), encoding="utf-8").read())
    n = 0
    for w in sorted(activos(repo, api), key=lambda w: w["path"]):
        nombre = os.path.basename(w["path"])
        try:
            hora, hasta = leer(leer_archivo(w["path"]), ahora)
            corrio = api(["repos/%s/actions/workflows/%s/runs?per_page=1" % (repo, w["id"])]).get("total_count", 0) > 0
        except (OSError, RuntimeError) as e:
            print("%s: error, se salta (%s)" % (nombre, e))
            continue
        debido, motivo = veredicto(hora, hasta, ahora, corrio)
        if debido and n >= maximo:
            print("%s: %s -> tope de %d por vuelta, queda para la siguiente" % (nombre, motivo, maximo))
        elif debido and not de_verdad:
            n += 1
            print("%s: %s -> seco, no se despacha" % (nombre, motivo))
        elif debido:
            n += 1
            try:
                api(["repos/%s/actions/workflows/%s/dispatches" % (repo, w["id"]), "-f", "ref=main"], "POST")
                print("%s: %s -> DESPACHADO" % (nombre, motivo))
            except RuntimeError as e:
                print("%s: %s -> fallo al despachar (%s)" % (nombre, motivo, e))
        else:
            print("%s: %s" % (nombre, motivo))
    print("debidos %s: %d (tope %d)" % ("despachados" if de_verdad else "(seco)", n, maximo))
    return n


def puntuales(repo, raiz, fin, de_verdad, api=gh, leer_archivo=None, reloj=None, dormir=time.sleep):
    """Sleep until `fin`, dispatching each one-off whose cron time falls before it at its own minute, so that a post does not
    wait for the next beat. Never early. A time at or after `fin` belongs to the next beat."""
    leer_archivo = leer_archivo or (lambda p: open(os.path.join(raiz, p), encoding="utf-8").read())
    reloj = reloj or (lambda: dt.datetime.now(UTC))
    pendientes = []
    for w in activos(repo, api):
        try:
            hora, hasta = leer(leer_archivo(w["path"]), reloj())
        except OSError:
            continue
        # also the ones that came due while the beat's earlier steps ran (27-dec: a 16:40 slot fell in that gap)
        if hora and hora < fin and reloj() < (hasta or hora + dt.timedelta(hours=3)):
            pendientes.append((hora, w["path"], w["id"]))
    n = 0
    for hora, ruta, ident in sorted(pendientes):
        falta = (hora - reloj()).total_seconds()
        if falta > 0:
            dormir(falta)
        nombre = os.path.basename(ruta)
        try:
            if api(["repos/%s/actions/workflows/%s/runs?per_page=1" % (repo, ident)]).get("total_count", 0) > 0:
                print("%s: ya tiene un run" % nombre)
                continue
            if de_verdad:
                api(["repos/%s/actions/workflows/%s/dispatches" % (repo, ident), "-f", "ref=main"], "POST")
            n += 1
            print("%s: a su hora -> %s" % (nombre, "DESPACHADO" if de_verdad else "seco, no se despacha"))
        except RuntimeError as e:  # the next beat's correr() picks it up
            print("%s: fallo (%s)" % (nombre, e))
    resto = (fin - reloj()).total_seconds()
    if resto > 0:
        dormir(resto)
    return n


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--de-verdad", action="store_true", help="dispatch for real (default: dry)")
    p.add_argument("--puntual", type=int, metavar="EPOCH", help="sleep until EPOCH, dispatching each one-off at its minute")
    a = p.parse_args(argv)
    repo = os.environ.get("GITHUB_REPOSITORY", "hardlypythonnmr/cpe-engine")
    raiz = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True).stdout.strip() or "."
    if a.puntual:
        puntuales(repo, raiz, dt.datetime.fromtimestamp(a.puntual, UTC), a.de_verdad)
    else:
        correr(repo, raiz, dt.datetime.now(UTC), a.de_verdad)


if __name__ == "__main__":
    main()
