#!/usr/bin/env python3
"""sonidos_naos.py: popular sounds on NAOS Reels, half and half against our own music (N, 23-dec-2026).

    python3 sonidos_naos.py tendencia                               what trends now for the account (reads only)
    python3 sonidos_naos.py repartir --desde D --hasta D            dry: groups by chance and a sound for the popular half
    python3 sonidos_naos.py repartir --desde D --hasta D --escribir     writes them into each pieza.json
    ... --renovar                                                   keeps the groups, picks the sounds again from the present list
    python3 sonidos_naos.py ver                                     what each piece got, and what really played (estado.json)

Groups: pieces of the same format and the same band of hours are taken in pairs by date and a coin decides which one gets the
popular sound; an odd one out gets its own coin. The seed is fixed, nobody looks at results first, and a group once written never
changes. In pieza.json: audio_prueba {ensayo, grupo popular|propio, estrato}; the popular half also gets audio_id, audio_vol 100
and video_vol 1 (our own track practically silent); the other half gets audio_tendencia false. None of this is in the approved hash.
What really played is audio_ab in estado.json: "tendencia" = popular, "propio..." = our own sound."""
import argparse, collections, datetime as dt, glob, hashlib, json, os, random, re, subprocess, sys

AQUI = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(AQUI, "..", "..", "..", ".."))
COLA = os.path.join(REPO, "earn", "naos", "cola", "aprobar")
LISTA = os.path.join(REPO, "earn", "naos", "medicion", "sonidos-naos.json")
CUENTA, ENSAYO, HORAS = "17841452348710663", "mitad-y-mitad-2026-12", 48
# out of the test, with the reason: a popular song would break what the piece is
FUERA = [(r"^explore-topo-", "its pictures and its title follow its own music"), (r"mantra", "the mantra is the piece"),
         (r"^dtt-the-music-down", "the joke is about turning the music down"), (r"^dj-", "a voice or essay film with its own sound")]
SIN_BROMA = r"^(day-|almanac|volvelle|world-|see-the-moon)"  # sky, astrology and customs: no party song


def leer(ruta):
    try:
        with open(ruta, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def hora(t):
    return dt.datetime.strptime(t, "%Y-%m-%dT%H:%M:%SZ")


def reservados():
    """[(time, slug)] of the NAOS Reels with a one-off dispatch still to fire."""
    out = []
    for f in glob.glob(os.path.join(REPO, ".github", "workflows", "publicar-una-vez-*.yml")):
        with open(f, encoding="utf-8") as g:
            m = re.search(r"-f slug=(\S+) -f canal=naos -f donde=\S*instagram\S* -f cuando=(\S+)", g.read())
        if m and "reel" in (leer(os.path.join(COLA, m[1], "pieza.json")).get("canales") or []):
            out.append((m[2], m[1]))
    return sorted(out)


def formato(slug, p):
    if p.get("tipo") in ("CM", "NW"):
        return "meme"
    for r, n in ((r"^almanac-clip", "clip"), (r"^almanac", "almanac"), (r"^volvelle", "dial"), (r"^(day|culture)-", "custom")):
        if re.search(r, slug):
            return n
    return "other"


def banda(t):
    h = hora(t).hour
    return "morning" if 9 <= h < 16 else ("midday" if h < 19 and h >= 16 else "evening")


def grupos(filas):
    """{slug: (estrato, grupo)} by chance inside each format and band; filas = [(time, slug, piece)]."""
    est = collections.defaultdict(list)
    for t, s, p in sorted(filas, key=lambda x: x[:2]):
        est[f"{formato(s, p)}/{banda(t)}"].append(s)
    r = {}
    for e, ss in sorted(est.items()):
        moneda = random.Random(int(hashlib.sha256(f"{ENSAYO}|{e}".encode()).hexdigest(), 16))
        for i in range(0, len(ss), 2):
            par = ["popular", "propio"]
            moneda.shuffle(par)
            r.update({s: (e, g) for s, g in zip(ss[i:i + 2], par)})
    return r


def segundos(p):
    for r in p.get("revisiones") or []:
        m = re.match(r"([\d.]+) s\b", r.get("nota") or "")
        if m and (r.get("que") or "").lower().startswith("dur"):
            return float(m[1])
    return 0.0


def elegir(t, slug, dur, lista, usados):
    """The sound that fits the piece and was heard longest ago; None if everything that fits was used within 48 hours."""
    d, serio = t[:10], re.search(SIN_BROMA, slug)
    if d <= "2026-12-25" and not serio:
        gustos = ["navidad", "risa"]
    elif "2026-12-30" <= d <= "2027-01-01":
        gustos = ["cielo", "anio"] if serio else ["anio", "risa"]
    else:
        gustos = ["cielo"] if serio else ["risa"]
    aptos = []
    for i, x in enumerate(lista):
        if dur <= 0 or x["s"] < dur + 1 or d > x.get("hasta", "9999") or not set(gustos) & set(x["ambiente"]):
            continue
        cerca = [abs((hora(t) - hora(u)).total_seconds()) / 3600 for u in usados[x["audio_id"]]]
        if cerca and min(cerca) < HORAS:
            continue
        if serio and "anio" in x["ambiente"] and "cielo" not in x["ambiente"] and "risa" in x["ambiente"]:
            continue
        aptos.append((len(usados[x["audio_id"]]), min(gustos.index(a) for a in x["ambiente"] if a in gustos), i, x))
    return min(aptos, key=lambda a: a[:3])[3] if aptos else None


def repartir(a):
    lista = leer(LISTA)["sonidos"]
    dentro, fuera = [], []
    for t, s in reservados():
        if not a.desde <= t <= a.hasta:
            continue
        p = leer(os.path.join(COLA, s, "pieza.json"))
        razon = next((r for q, r in FUERA if re.search(q, s)), "")
        (fuera if razon else dentro).append((t, s, razon) if razon else (t, s, p))
    g = {s: (p["audio_prueba"]["estrato"], p["audio_prueba"]["grupo"]) for _, s, p in dentro if p.get("audio_prueba")}
    g.update(grupos([x for x in dentro if x[1] not in g]))
    usados = collections.defaultdict(list)
    for t, s in reservados():
        p = leer(os.path.join(COLA, s, "pieza.json"))
        if p.get("audio_id") and not (a.renovar and a.desde <= t <= a.hasta):
            usados[str(p["audio_id"])].append(t)
    for f in glob.glob(os.path.join(COLA, "*-px", "estado.json")) + glob.glob(os.path.join(COLA, "*-ig", "estado.json")):  # already out
        e = leer(f)
        if (e.get("audio_ig") or {}).get("audio_id") and e.get("publicado_utc"):
            usados[str(e["audio_ig"]["audio_id"])].append(e["publicado_utc"])
    sin = []
    for t, s, p in dentro:
        e, grupo = g[s]
        x = None
        if grupo == "popular":
            if p.get("audio_id") and not a.renovar:
                x = {"audio_id": str(p["audio_id"]), "de": "", "titulo": p.get("audio_titulo", "")}
            else:
                x = elegir(t, s, segundos(p), lista, usados)
                if x:
                    usados[x["audio_id"]].append(t)
                else:
                    sin.append(s)
        print(t[5:16], f"{e:16}", f"{grupo:8}", s, "|", f"{x['de']}: {x['titulo']}" if x else ("NO SOUND FREE" if grupo == "popular" else ""))
        if a.escribir:
            p["audio_prueba"] = {"ensayo": ENSAYO, "grupo": grupo, "estrato": e}
            for k in ("audio_id", "audio_titulo", "audio_vol", "video_vol", "audio_tendencia"):
                p.pop(k, None) if not (grupo == "popular" and x and x["de"] == "") else None
            if grupo == "propio":
                p["audio_tendencia"] = False
            elif x and x["de"]:
                p.update(audio_id=x["audio_id"], audio_titulo=f"{x['de']}: {x['titulo']}", audio_vol=100, video_vol=1)
            with open(os.path.join(COLA, s, "pieza.json"), "w", encoding="utf-8") as f:
                json.dump(p, f, ensure_ascii=False, indent=2)
                f.write("\n")
    for t, s, r in fuera:
        print(t[5:16], "outside the test", s, "|", r)
    print(collections.Counter(v for v in g.values()), "| without a sound:", sin, "|", "WRITTEN" if a.escribir else "dry")


def tendencia(_):
    for tipo in ("music", "original_sound"):
        out = subprocess.run(["curl", "-sS", "-m", "60", "-G", "https://graph.facebook.com/v23.0/ig_audio", "--data-urlencode", f"user_id={CUENTA}",
                              "--data-urlencode", f"audio_type={tipo}"], capture_output=True, text=True).stdout
        for x in json.loads(out).get("audio") or []:
            print(tipo, x["audio_id"], "|", x.get("display_artist") or x.get("ig_username"), "|", x.get("title"), "|", (x.get("duration_in_ms") or 0) // 1000, "s |",
                  x.get("on_platform_audio_preview_link") or "")


def ver(_):
    for f in sorted(glob.glob(os.path.join(COLA, "*", "pieza.json"))):
        p = leer(f)
        if p.get("audio_prueba"):
            e = leer(os.path.join(os.path.dirname(f), "estado.json"))
            print(p.get("sale_utc", ""), p["slug"], p["audio_prueba"]["grupo"], p["audio_prueba"]["estrato"], p.get("audio_titulo", ""), "| played:", e.get("audio_ab", "-"))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="orden", required=True)
    sub.add_parser("tendencia"), sub.add_parser("ver")
    r = sub.add_parser("repartir")
    r.add_argument("--desde", required=True), r.add_argument("--hasta", required=True)
    r.add_argument("--renovar", action="store_true"), r.add_argument("--escribir", action="store_true")
    a = ap.parse_args()
    {"tendencia": tendencia, "ver": ver, "repartir": repartir}[a.orden](a)
