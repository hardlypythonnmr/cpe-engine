#!/usr/bin/env python3
"""atc_trailer.py: tonight's ATC trailer (Hallucinated Alpha, canal deedee) from the Arcade fork's final file to the line.
One night only (14-15 Dec 2026). It stages and checks; it never posts, schedules, dispatches or pushes.

Two pieces, as the 7-dic almanac precedent (one per platform, so the Reel never waits for the Short):
  atc-trailer-yt   YouTube Short, canales ["short"], sale_utc 2026-12-15T02:30:00Z (9:30 PM ET)
  atc-trailer-ig   Instagram Reel, canales ["reel"], sale_utc 2026-12-15T02:35:00Z (9:35 PM ET)
Their pieza.json (titles, description, caption, AI flags) are already in earn/naos/cola/aprobar/<slug>/.

1. stage (when the final file lands, about 01:45Z; a few minutes):
     python3 earn/naos/motor/atc_trailer.py stage --mp4 <final.mp4> --sha256 <the sha256 the Arcade fork gave> \
         --fuente <its n-system path> --commit <its n-system commit> [--portada-s 50.8] [--datos-utc <ISO>] [--seco]
   Refuses a file whose sha256 differs. Checks codec, 9:16, length, size, faststart and loudness; copies the file as
   video.mp4 into both pieces, grabs portada.jpg (the Short's thumbnail; it enters the Short's hash), fills fuente and
   revisiones, then runs `aprobar.py preparar` for both (estado.json por-aprobar, version, hash_contenido). Prints what
   N is shown: the file, its sha256 and both hash_contenido.
2. gate (after N's word on that file; Lauren, on main, with both pieces on main):
     python3 earn/naos/motor/atc_trailer.py gate --cita "<N's literal words>" --decidido-utc <ISO UTC of his words>
   Prints the two `aprobar.py mesa` rows (D-301: his words, the version, the hash) dry; with --de-verdad it records them
   (mesa pulls and pushes main itself and refuses any other branch).
3. dispatch (main session, push-triggered; N, 14 Dec ~22:55Z: the line runs from Claude, "Tonight and the season"):
   after the gate rows are on main, the main session pushes two one-off files to main, each made by the session's
   disparo.py: publicar-una-vez-atc-trailer-yt.yml (runs at once, until 02:14Z: youtube, modo publicar, cuando
   2026-12-15T02:30:00Z, private with publishAt; the line refuses a publishAt less than 15 minutes ahead) and
   publicar-una-vez-atc-trailer-ig.yml (waits for 02:26Z: instagram, modo publicar, cuando 2026-12-15T02:35:00Z;
   the line starts it at most 10 minutes early). A push starts its run in seconds (tested 22:58Z with the key check).
   If N's word comes after 9:05 PM ET, the times move 15 minutes (N: "Slip 15 minutes"): 02:45Z and 02:50Z.
   `specs` still prints the inputs for a by-hand Run workflow, the fallback.
"""
import argparse, datetime as dt, hashlib, json, os, re, shutil, subprocess, sys

AQUI = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(AQUI, "..", "..", ".."))
COLA = os.path.join(REPO, "earn", "naos", "cola", "aprobar")
APROBAR = os.path.join(AQUI, "aprobar", "aprobar.py")
PIEZAS = ("atc-trailer-yt", "atc-trailer-ig")
SALE = {"atc-trailer-yt": "2026-12-15T02:30:00Z", "atc-trailer-ig": "2026-12-15T02:35:00Z"}
DESPACHO = {"atc-trailer-yt": ("youtube", "programar", "2026-12-15T02:30:00Z"),
            "atc-trailer-ig": ("instagram", "publicar", "2026-12-15T02:35:00Z")}


def sha256(ruta):
    h = hashlib.sha256()
    with open(ruta, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def correr(argv, **kw):
    return subprocess.run(argv, capture_output=True, text=True, stdin=subprocess.DEVNULL, **kw)


def moov_al_final(ruta):
    sys.path.insert(0, os.path.join(AQUI, "aprobar"))
    import aprobar  # the line's own reader (preparar refuses a moov after mdat)
    return aprobar.moov_al_final(ruta)


def medir(mp4):
    """(numbers, failures): the checks both platforms need, read with ffprobe and ffmpeg."""
    p = correr(["ffprobe", "-v", "error", "-show_entries", "format=duration,size:stream=codec_type,codec_name,width,height,"
                "r_frame_rate,sample_rate", "-of", "json", mp4])
    if p.returncode:
        return {}, [f"ffprobe could not read {mp4}: {p.stderr.strip()[:200]}"]
    j = json.loads(p.stdout)
    v = next((s for s in j["streams"] if s["codec_type"] == "video"), {})
    a = next((s for s in j["streams"] if s["codec_type"] == "audio"), {})
    dur, tam = float(j["format"]["duration"]), int(j["format"]["size"])
    n = {"dur_s": round(dur, 3), "mb": round(tam / 1e6, 1), "video": v.get("codec_name"), "w": v.get("width"),
         "h": v.get("height"), "fps": v.get("r_frame_rate"), "audio": a.get("codec_name"), "hz": a.get("sample_rate")}
    l = correr(["ffmpeg", "-hide_banner", "-nostats", "-i", mp4, "-map", "0:a:0", "-af", "ebur128=peak=true", "-f", "null", "-"])
    m = re.findall(r"I:\s+(-?[\d.]+) LUFS", l.stderr)
    t = re.findall(r"Peak:\s+(-?[\d.]+) dBFS", l.stderr)
    n["lufs"], n["dbtp"] = (float(m[-1]) if m else None), (float(t[-1]) if t else None)
    fallas = []
    if n["video"] != "h264" or n["audio"] != "aac":
        fallas.append(f"codecs {n['video']}/{n['audio']}, not h264/aac")
    if (n["w"], n["h"]) != (1080, 1920):
        fallas.append(f"{n['w']}x{n['h']}, not 1080x1920 (9:16)")
    if not 3 <= dur <= 90:
        fallas.append(f"{dur:.1f} s: a Short and a Reel here are 3 to 90 s")
    if tam > 95e6:
        fallas.append(f"{tam / 1e6:.0f} MB: GitHub refuses files over 100 MB in the queue")
    if n["lufs"] is None or not -16.5 <= n["lufs"] <= -12.5:
        fallas.append(f"integrated loudness {n['lufs']} LUFS, not about -14 (the season's target)")
    return n, fallas


def stage(a):
    if not re.fullmatch(r"[0-9a-f]{64}", a.sha256 or ""):
        sys.exit("--sha256 is the 64-hex sha256 the Arcade fork gave for the final file")
    real = sha256(a.mp4)
    if real != a.sha256:
        sys.exit(f"NOT STAGED: {a.mp4} has sha256 {real}, not {a.sha256}. It is not the file the Arcade fork named.")
    n, fallas = medir(a.mp4)
    if fallas:
        sys.exit("NOT STAGED:\n  " + "\n  ".join(fallas))
    remux = moov_al_final(a.mp4)
    datos = a.datos_utc or dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    print(f"file ok: {a.mp4}\n  sha256 {real}\n  {n}")
    if a.seco:
        print(f"[--seco] would copy it{' (remuxed +faststart, same packets)' if remux else ''} into {', '.join(PIEZAS)}, "
              f"grab portada.jpg at {a.portada_s} s, then run aprobar.py preparar on both")
        return 0
    for slug in PIEZAS:
        d = os.path.join(COLA, slug)
        dst = os.path.join(d, "video.mp4")
        if remux:  # the line's own fix (accion_reel and preparar refuse a moov at the end); picture and sound unchanged
            r = correr(["ffmpeg", "-v", "error", "-y", "-i", a.mp4, "-map", "0", "-c", "copy", "-movflags", "+faststart", dst])
            if r.returncode:
                sys.exit(f"faststart remux failed: {r.stderr[:200]}")
        else:
            shutil.copyfile(a.mp4, dst)
        r = correr(["ffmpeg", "-v", "error", "-y", "-ss", str(a.portada_s), "-i", dst, "-frames:v", "1", "-q:v", "3",
                    os.path.join(d, "portada.jpg")])
        if r.returncode or os.path.getsize(os.path.join(d, "portada.jpg")) > 2e6:
            sys.exit(f"portada.jpg failed or is over 2 MB (YouTube's thumbnail limit): {r.stderr[:200]}")
        ruta = os.path.join(d, "pieza.json")
        p = json.load(open(ruta, encoding="utf-8"))
        if p.get("sale_utc") != SALE[slug]:
            sys.exit(f"{slug}: sale_utc {p.get('sale_utc')} is not {SALE[slug]}")
        p["datos_utc"] = datos
        p["fuente"] = {"archivo": a.fuente, "rama": "claude/modest-thompson-hos9xv", "commit": a.commit, "sha256": real,
                       "version": a.version_texto,
                       "nota": ("video.mp4 is this file remuxed with +faststart (ffmpeg -c copy), the line's own fix; picture "
                                "and sound unchanged" if remux else "video.mp4 is this file, byte for byte")}
        p["revisiones"] = [
            {"que": "Source file", "estado": "OK", "nota": f"sha256 {real} equals the Arcade fork's; {a.fuente} @ {a.commit}"},
            {"que": "Format", "estado": "OK", "nota": f"{n['dur_s']} s, {n['w']}x{n['h']}, {n['fps']} fps, {n['video']} + "
                                                      f"{n['audio']} {n['hz']} Hz, {n['mb']} MB"},
            {"que": "Loudness", "estado": "OK", "nota": f"{n['lufs']} LUFS integrated, {n['dbtp']} dBFS true peak (ebur128)"},
            {"que": "Facts", "estado": a.hechos_estado, "nota": a.hechos},
            {"que": "AI label", "estado": "OK", "nota": "sintetico true: YouTube containsSyntheticMedia, Instagram "
             "is_ai_generated (Meta changelog 22-jun-2026); synthetic voices (ElevenLabs), pixel art drawn in code with AI"},
        ]
        with open(ruta, "w", encoding="utf-8") as f:
            json.dump(p, f, indent=1, ensure_ascii=False)
            f.write("\n")
        for extra in (["--seco"], []):
            r = correr([sys.executable, APROBAR, "preparar", slug, *extra], env=dict(os.environ, NAOS_SIN_GIT="1"))
            print((r.stdout + r.stderr).strip())
            if r.returncode:
                sys.exit(f"preparar stopped on {slug}")
    print("\nShow N: the file, its sha256 and these:")
    for slug in PIEZAS:
        e = json.load(open(os.path.join(COLA, slug, "estado.json"), encoding="utf-8"))
        print(f"  {slug} v{e['version']} hash_contenido {e['hash_contenido']} sale {e['sale_utc']}")
    print("Then commit both folders and push them with the branch; on N's word: gate, then the dispatches.")
    return 0


def gate(a):
    if not (a.cita or "").strip():
        sys.exit("--cita carries N's literal words")
    for slug in PIEZAS:
        e = json.load(open(os.path.join(COLA, slug, "estado.json"), encoding="utf-8"))
        argv = [sys.executable, APROBAR, "mesa", slug, "--decision", "aprobar", "--version", str(e["version"]),
                "--hash", e["hash_contenido"], "--decidido-utc", a.decidido_utc, "--cita", a.cita.strip()]
        r = correr(argv + ([] if a.de_verdad else ["--seco"]), env=dict(os.environ) if a.de_verdad else
                   dict(os.environ, NAOS_SIN_GIT="1"))
        print((r.stdout + r.stderr).strip())
        if r.returncode:
            sys.exit(f"mesa stopped on {slug}; nothing more was recorded")
    return 0


def specs(_a):
    for slug, (donde, modo, cuando) in DESPACHO.items():
        for seco in ("true", "false"):
            print(json.dumps({"method": "run_workflow", "owner": "hardlypythonnmr", "repo": "cpe-engine",
                              "workflow_id": "publicar.yml", "ref": "main",
                              "inputs": {"slug": slug, "canal": "deedee", "donde": donde, "cuando": cuando, "modo": modo,
                                         "seco": seco}}))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0], epilog=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="orden", required=True)
    s = sub.add_parser("stage")
    s.add_argument("--mp4", required=True)
    s.add_argument("--sha256", required=True)
    s.add_argument("--fuente", default="", help="the final file's n-system path")
    s.add_argument("--commit", default="", help="the n-system commit that carries it")
    s.add_argument("--portada-s", type=float, default=50.8, help="the Short's thumbnail frame (cut 24, Pilot and Allocator)")
    s.add_argument("--datos-utc", default="", help="the time the figures were last read (default: now)")
    s.add_argument("--version-texto", default="trailer v7.1, final", help="fuente.version in both pieces")
    s.add_argument("--hechos-estado", default="Pending", help="the Facts check's state")
    s.add_argument("--hechos", default="the checkpoint's re-read of the final against the journal "
                   "(cortes/trailer-v7-verificacion.md, items 1 and 41 were open at 22:20Z); N sees this before his word",
                   help="the Facts check's note")
    s.add_argument("--seco", action="store_true")
    g = sub.add_parser("gate")
    g.add_argument("--cita", required=True)
    g.add_argument("--decidido-utc", required=True)
    g.add_argument("--de-verdad", action="store_true")
    sub.add_parser("specs")
    a = ap.parse_args(argv)
    return {"stage": stage, "gate": gate, "specs": specs}[a.orden](a)


if __name__ == "__main__":
    sys.exit(main())
