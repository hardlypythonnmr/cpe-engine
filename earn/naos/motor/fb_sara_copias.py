#!/usr/bin/env python3
"""fb_sara_copias.py: copy Sara's feed pieces to her Facebook Page after they are on Instagram.

N, 22-dec-2026: "Same posts as Instagram, from Tue 22". The line does not schedule Facebook posts (publicar.py), so this pass fires
publicar.yml with donde=facebook, one run at a time, for each Sara carousel, image or Reel with an Instagram link in publicados.csv,
posted from DESDE on, with no row in fb-publicados.csv. Stories stay on Instagram. A carousel with video slides (still pictures with
music) goes to the Page as a carousel of photos (fb_pagina.py); if its copy fails, the pass warns and goes on. sara-facebook.yml runs it.

  python3 earn/naos/motor/fb_sara_copias.py            # dry: what it would fire and what it leaves (reads GitHub, writes nothing)
  python3 earn/naos/motor/fb_sara_copias.py --apply    # fires, at most 6

A piece is LEFT (listed, not fired) when:
  - N's approval of it closed (vence_utc, 3 h after its slot): publicar.py refuses it
  - a publicar.yml run of it is queued or running
  - a run of it started after its Instagram post and failed (a person looks)
  - it has a claim (reel-claim/<slug>-facebook-v<N>): a run got as far as posting it, so firing again could post it twice
Except for a video carousel, the pass stops at the first run that does not end in success with the piece's row in fb-publicados.csv on main. What cannot be read
stops the pass too. publicar.py checks everything again (valve, approval, keys, claim).
"""
import argparse, csv, datetime as dt, io, json, os, subprocess, sys, time

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
sys.path.insert(0, os.path.join(AQUI, "aprobar"))
import publicar  # noqa: E402  (FB_TIPOS: what her Page takes from the line)
import registro  # noqa: E402

DESDE = "2026-12-22T05:00:00Z"  # Tue 22 Dec, 00:00 in Medellín: nothing posted before it is copied
TIPOS = publicar.FB_TIPOS["sara"]
MARGEN = dt.timedelta(minutes=5)  # a run fired this close to the end of N's approval can reach the gate too late
TOPE = 6
PASO_S, PASOS = 15, 60  # one run is waited for up to 15 minutes
PUBLICADOS = os.path.join(AQUI, "instagram", "publicados.csv")
FB_RUTA = "earn/naos/motor/instagram/fb-publicados.csv"


def gh(*args, entrada=None):
    p = subprocess.run(["gh", "api", *args], capture_output=True, text=True, input=entrada)
    return p.returncode, p.stdout, p.stderr


def leer(gh, ruta, *extra):
    rc, out, err = gh(ruta, *extra)
    if rc:
        sys.exit(f"could not read {ruta}, nothing more is sent: {(err or out).strip()[:200]}")
    return out


def copiados(gh, repo):
    """Slugs already on her Page, read from main as it is now (not from this checkout)."""
    texto = leer(gh, f"repos/{repo}/contents/{FB_RUTA}?ref=main", "-H", "Accept: application/vnd.github.raw+json")
    return {r["slug"] for r in csv.DictReader(io.StringIO(texto))}


def con_video(gh, repo, slug):
    """A carousel with video slides. Read from GitHub: the job's checkout has no queue folder. What cannot be read counts as no."""
    rc, out, _ = gh(f"repos/{repo}/contents/earn/naos/cola/aprobar/{slug}/pieza.json?ref=main", "-H", "Accept: application/vnd.github.raw+json")
    try:
        return not rc and any(str(n).lower().endswith(".mp4") for n in json.loads(out).get("laminas") or [])
    except (ValueError, AttributeError):
        return False


def piezas(filas):
    """The approval row of each of her feed pieces posted on Instagram from DESDE on, oldest post first."""
    out = []
    for slug, tipo in {(r["slug"], r["canal"]) for r in filas if r["slug"].startswith("sara-") and r["canal"] in TIPOS}:
        v = registro.vigente(slug, tipo, filas)
        salio = v and registro.de_utc(v.get("publicado_utc"))
        if salio and salio >= registro.de_utc(DESDE) and "instagram.com" in (v.get("url_reel") or ""):
            out.append(v)
    return sorted(out, key=lambda v: (v["publicado_utc"], v["slug"]))


def cerrada(v, ahora):
    vence = registro.de_utc(v.get("vence_utc"))
    return not vence or ahora > vence - MARGEN


def corridas(gh, repo, slug):
    """The live (not dry) publicar.yml runs of one Sara piece."""
    runs = json.loads(leer(gh, f"repos/{repo}/actions/workflows/publicar.yml/runs?per_page=100"))["workflow_runs"]
    return [r for r in runs if (r.get("display_title") or "").strip() == f"publicar sara publicar {slug}"]


def reclamada(gh, repo, slug, version):
    for ref in (f"tags/reel-claim/{slug}-facebook-v{version}", f"heads/claims/{slug}-facebook-v{version}"):
        if any(h["ref"] == f"refs/{ref}" for h in json.loads(leer(gh, f"repos/{repo}/git/matching-refs/{ref}"))):
            return True
    return False


def motivo(gh, repo, v):
    """'' when the piece may be fired now; else why it is left."""
    suyas = corridas(gh, repo, v["slug"])
    if any(r["status"] != "completed" for r in suyas):
        return "a publicar.yml run of it is queued or running"
    salio = registro.de_utc(v["publicado_utc"])
    for r in suyas:
        if r["conclusion"] not in ("success", "cancelled", "skipped") and registro.de_utc(r["created_at"]) > salio:
            return f"a run after its Instagram post ended {r['conclusion']} ({r.get('html_url', '')}): look before firing it by hand"
    if reclamada(gh, repo, v["slug"], v["version"]):
        return "it has a Facebook claim, so a run got as far as posting it: look at the Page before anything"
    return ""


def disparar(gh, repo, slug, dormir):
    """Fire publicar.yml for one piece and wait for that run. '' when it posted it; else what happened."""
    viejas = {r["id"] for r in corridas(gh, repo, slug)}
    campos = {"slug": slug, "canal": "sara", "donde": "facebook", "cuando": "now", "modo": "publicar", "seco": "false"}
    rc, out, err = gh("-X", "POST", f"repos/{repo}/actions/workflows/publicar.yml/dispatches", "--input", "-",
                      entrada=json.dumps({"ref": "main", "inputs": campos}))
    if rc:
        return f"the dispatch failed: {(err or out).strip()[:200]}"
    for _ in range(PASOS):
        dormir(PASO_S)
        for r in corridas(gh, repo, slug):
            if r["status"] == "completed" and r["id"] not in viejas:
                if r["conclusion"] != "success":
                    return f"the run ended {r['conclusion']} ({r.get('html_url', '')})"
                if slug in copiados(gh, repo):
                    return ""
                return f"the run ended in success but fb-publicados.csv on main has no row for it ({r.get('html_url', '')})"
    return f"no finished run after {PASO_S * PASOS // 60} minutes"


def main(argv=None, gh=gh, ahora=registro.ahora, dormir=time.sleep):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--repo", default=publicar.REPO_LINEA)
    ap.add_argument("--publicados", default=PUBLICADOS)
    ap.add_argument("--apply", action="store_true", help="fire the runs; without it nothing is sent")
    ap.add_argument("--max", type=int, default=TOPE, help=f"runs in one pass, never more than {TOPE}")
    a = ap.parse_args(argv)
    ya = copiados(gh, a.repo)
    pendientes = [v for v in piezas(registro.leer(a.publicados)) if v["slug"] not in ya]
    perdidas = [v["slug"] for v in pendientes if cerrada(v, ahora())]
    if perdidas:
        print(f"::warning::{len(perdidas)} not copied and N's approval has closed, so the line refuses them: {', '.join(perdidas)}")
    tope, n = min(a.max, TOPE), 0
    for v in pendientes:
        slug = v["slug"]
        if n >= tope:
            break
        if cerrada(v, ahora()) or slug in copiados(gh, a.repo):  # both can change while an earlier run is waited for
            continue
        por_que = motivo(gh, a.repo, v)
        if por_que:
            print(f"::warning::{slug} left: {por_que}")
            continue
        n += 1
        if not a.apply:
            print(f"dry: would fire {slug} (on Instagram {v['publicado_utc']}, approval until {v['vence_utc']})")
            continue
        falla = disparar(gh, a.repo, slug, dormir)
        if falla and con_video(gh, a.repo, slug):
            print(f"::warning::{slug}: {falla}. A video carousel: the pass goes on.")
            continue
        if falla:
            print(f"::error::{slug}: {falla}. Stopped: nothing else fires in this pass.")
            return 1
        print(f"{slug}: on her Facebook Page", flush=True)
    print(f"{'fired' if a.apply else 'dry: would fire'} {n}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
