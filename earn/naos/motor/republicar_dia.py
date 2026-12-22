#!/usr/bin/env python3
"""republicar_dia.py: one day of the NAOS republishing queue, through the single line, idempotent.

N's go (4-dic-2026, history/n-words/naos.md in n-system): on the decisions page `repub`, then in chat "So decision number 1,
yes, go all of it. Perfect. ... Everything that's built. Don't build anything new, okay?"; then "Dale" to the plan that named
this step; and on the veto question, 13:05:56Z, "Que entren también". The queue is Lauren's plan,
`content-production-enterprise/channels/naos/republish-plan.csv` in n-system, rows with in_option_all=yes.

  python3 earn/naos/motor/republicar_dia.py --csv <republish-plan.csv> --dia YYYY-MM-DD --valvula-run <run id> [--seco]
  python3 earn/naos/motor/republicar_dia.py --csv <republish-plan.csv> --privados --valvula-run <run id>   (mover dry, the 14)

Which rows: draft_upload_day == --dia, plus the Instagram-only rows whose slot falls on --dia or the next --ig-dias days and
before --ig-hasta (the NAOS Instagram token window: by default the end of the token issued last in
instagram/token_estado.json; the CLI value overrides it). For each piece, in order:
  1. skip with the reason: file changed since approval, stale or Ekadashi, private on YouTube with no date (mover-or-studio),
     Dee Dee, already live or scheduled, slot passed, Instagram slot outside the token window (YouTube still goes)
  2. quota: the YouTube upload must fit in today's quota (cuota_yt.puede "shorts"); if not, the day stops before touching it
  3. media: copy into cola/aprobar/<slug>/ when missing; an LFS pointer only through bytes whose sha256 is its oid
     (naos-site Pages assets/reels/<slug>.mp4, or an object already fetched into n-system's LFS store)
  4. pieza.json sale_utc = the slot; aprobar.py preparar --reabrir [--retirado] (dry first; a vetada piece with N's
     "Que entren también" in --cita); the content hash must stay the approved one
  5. aprobar.py mesa with the row's mesa_cita plus N's words above (dry first; it commits and pushes to main itself)
  6. publicar.py --modo programar --cuando now --cron, dry, then live (YouTube private with publishAt; the Reel by one-off cron)
  7. commit and push main: the ledgers, quota, the one-off cron file
Idempotent: a piece already reopened and approved goes on from where it stopped; a platform already claimed, live,
scheduled or with its cron file is skipped. The first live failure or refusal stops the day; the summary says where.
--seco writes nothing: it runs every dry step it can (preparar --seco, publicar dry) and prints the rest.
"""
import argparse, csv, datetime as dt, hashlib, json, os, re, shutil, subprocess, sys

AQUI = os.path.dirname(os.path.abspath(__file__))
for _p in (AQUI, os.path.join(AQUI, "aprobar")):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import registro  # noqa: E402
import cuota_yt  # noqa: E402
import armar_reels  # noqa: E402  (token_hasta: the Instagram token window)

RAIZ = os.path.normpath(os.path.join(AQUI, ".."))  # earn/naos
REPO = os.path.normpath(os.path.join(RAIZ, "..", ".."))
COLA = os.path.join(RAIZ, "cola", "aprobar")
APROBAR = os.path.join(AQUI, "aprobar", "aprobar.py")
PUBLICAR = os.path.join(AQUI, "publicar.py")
WORKFLOWS = os.path.join(REPO, ".github", "workflows")
PY = sys.executable or "python3"

# N's words and their times (n-words, 4-dic-2026). The repub row of the decisions page DB is 12:34:59Z; the veto answer 13:05:56Z.
REPUB_UTC = "2026-12-04T12:34:59Z"
VETO_UTC = "2026-12-04T13:05:56Z"
PRIV_UTC = "2026-12-04T13:26:27Z"  # N on the 14 private pieces: "Súbelos de nuevo"
CITA_REPUB = ("N, 4-dic-2026, chat, repub: \"So decision number 1, yes, go all of it. Perfect. ... Everything that's built. "
              "Don't build anything new, okay?\" · N, 4-dic-2026, chat: \"Dale\"")
CITA_VETO = "N, 4-dic-2026 13:05Z, decisions page, veto: \"Que entren también\""  # aprobar.VETADA_ENTRA opens vetada
SITIO = "/home/user/naos-site"  # naos-site checkout: Pages copies of the Reels (assets/reels/<slug>.mp4)
LFS_OBJETOS = "/home/user/n-system/.git/lfs/objects"  # objects already fetched from n-system's LFS server (git lfs fetch)
# Left out for N to see: the file changed since his approval (REPUBLISH-PLAN-2026-12-04.md section 0)
CAMBIADAS = {"manifesting-or-avoiding", "quick-check-47", "closer-or-space-both-sides", "lokah-samastah-16-minutes-for-study"}
IG_HASTA_VIEJO = "2026-12-15T00:00:00Z"  # the first token's end: used only when token_estado.json cannot be read
IG_HASTA = armar_reels.token_hasta() or IG_HASTA_VIEJO  # the end of the token issued last (token_estado.json)
COSTO_SHORT = 103  # channels.list 1 + videos.insert 1 + playlistItems 50 + thumbnails 50 + videos.list 1 (Debs, 4-dic)
MARGEN = dt.timedelta(minutes=20)
FORMATO_IG = ("reel", "historia", "carrusel", "imagen")
LEDGERS = ["earn/naos/motor/instagram/publicados.csv", "earn/naos/medicion/publicar.csv", "earn/naos/medicion/cuota-yt.csv",
           "earn/naos/motor/investigacion/datos/cuota.json"]
TRAILER = ("Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>\n"
           "Claude-Session: https://claude.ai/code/session_01P7tx1dPJ4P2Y5VFtJ8rBN7")


class Alto(Exception):
    """Stops the whole day (a refusal, a live failure, no quota)."""


def utc(s):
    return registro.de_utc(s) if s else None


def leer_csv(ruta):
    with open(ruta, newline="", encoding="utf-8") as f:
        return [r for r in csv.DictReader(f) if r.get("in_option_all") == "yes"]


def es_ig_sola(r):
    return r.get("needs_youtube") != "yes" and r.get("needs_instagram") == "yes"


def elegir(filas, dia, ig_dias=1, ig_hasta=IG_HASTA):
    """The rows of the day: draft_upload_day == dia, plus Instagram-only rows whose slot falls on dia .. dia+ig_dias and before
    ig_hasta. Pure: no disk, no network."""
    d0 = dt.date.fromisoformat(dia)
    tope = utc(ig_hasta)
    out = []
    for r in filas:
        if r.get("draft_upload_day") == dia:
            out.append(r)
        elif es_ig_sola(r) and r.get("draft_instagram_at"):
            t = utc(r["draft_instagram_at"])
            if t and d0 <= t.date() <= d0 + dt.timedelta(days=ig_dias) and (not tope or t < tope):
                out.append(r)
    return out


def salto(r):
    """Why the whole row is skipped ('' when it goes on). Pure."""
    n = r["name"]
    if n in CAMBIADAS or r.get("hash_recomputed_matches") == "no":
        return "file changed since N's approval: N sees it first"
    if r.get("stale_class") in ("drop", "reedit") or "ekadashi" in n or n.startswith("gossip-"):
        return f"stale or Ekadashi ({r.get('stale_class')}): re-edit or hold, not in this queue"
    if r.get("youtube_route") == "mover-or-studio":
        return "private on YouTube with no date: try --privados (modo mover, dry); else N re-dates it in Studio"
    if n.startswith("dd-") or "deedee" in (r.get("canales") or ""):
        return "Dee Dee: out of this plan"
    return ""


def sin_copia_viva(r):
    """No live copy on YouTube: never uploaded, gone, or left private (a private copy is not seen, so the piece goes up again)."""
    return r.get("youtube_live") in ("", "none", "private")


def plataformas(r, ig_hasta=IG_HASTA):
    """[(slug, plataformas, slot, aviso)] for the row. YouTube and Instagram of one piece share a slug when the CSV says so;
    else each goes as its own piece. An Instagram slot after ig_hasta is dropped with a warning (YouTube still goes)."""
    tope = utc(ig_hasta)
    yt = r.get("needs_youtube") == "yes" and r.get("youtube_route") == "upload" and sin_copia_viva(r)
    ig = r.get("needs_instagram") == "yes"
    avisos = []
    if r.get("needs_youtube") == "yes" and not yt:
        avisos.append(f"YouTube: {r.get('youtube_live') or r.get('youtube_route')} already, not uploaded again")
    t_ig = utc(r.get("draft_instagram_at"))
    if ig and tope and t_ig and t_ig >= tope:
        ig = False
        avisos.append(f"Instagram slot {r['draft_instagram_at']} is outside the token window (before {ig_hasta}): waits for N's renewal")
    ys, isl = r.get("youtube_slug") or r["name"], r.get("instagram_slug") or r["name"]
    out = []
    if yt and ig and ys == isl:
        out.append((ys, ["youtube", "instagram"], r["draft_youtube_publish_at"]))
    else:
        if yt:
            out.append((ys, ["youtube"], r["draft_youtube_publish_at"]))
        if ig:
            out.append((isl, ["instagram"], r["draft_instagram_at"]))
    return out, avisos


def leer_json(ruta):
    try:
        with open(ruta, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def filas_de(slug, publicados=None):
    return [f for f in registro.leer(publicados) if f["slug"] == slug]


def hecho(slug, plataforma, e, publicados=None, refs=frozenset(), workflows=WORKFLOWS):
    """'' when the platform still has to go for the current version; else what is already there. Reads disk and the remote
    refs the caller listed once (git ls-remote)."""
    v = str((e or {}).get("version", ""))
    filas = [f for f in filas_de(slug, publicados) if f["version"] == v]
    if plataforma == "youtube":
        url = next((f["url_short"] for f in filas if f.get("url_short")), "")
        if url:
            return f"live or scheduled: {url}"
        nombre = f"{slug}-youtube-v{v}"
    else:
        url = next((f["url_reel"] for f in filas if f.get("url_reel")), "")
        if url:
            return f"live: {url}"
        if os.path.exists(os.path.join(workflows, f"publicar-una-vez-{slug}.yml")):
            return f"one-off cron already armed (publicar-una-vez-{slug}.yml)"
        nombre = f"{slug}-v{v}"
    if f"refs/tags/reel-claim/{nombre}" in refs or f"refs/heads/claims/{nombre}" in refs:
        return f"claimed ({nombre})"
    return ""


def decidido_de(r, vetada):
    """N's time for the mesa row: the veto words, the private pieces' words, or the republish words."""
    if vetada:
        return VETO_UTC
    return PRIV_UTC if r.get("youtube_live") == "private" else REPUB_UTC


def retirado(slug, r, publicados=None):
    """--retirado when an old Short of the piece was uploaded and is gone (the CSV's live check says none)."""
    return sin_copia_viva(r) and any(f.get("url_short") for f in filas_de(slug, publicados))


def cita_de(r, vetada):
    partes = [(r.get("mesa_cita") or "").strip(), CITA_REPUB] + ([CITA_VETO] if vetada else [])
    return " · ".join(p for p in partes if p)


# ---------- side effects ----------

def correr(argv, eco=True):
    p = subprocess.run(argv, capture_output=True, text=True, cwd=REPO, stdin=subprocess.DEVNULL)
    salida = (p.stdout or "") + (p.stderr or "")
    if eco and salida.strip():
        print("    " + salida.strip().replace("\n", "\n    "))
    return p.returncode, salida


def git(*args, check=True):
    p = subprocess.run(["git", "-C", REPO, *args], capture_output=True, text=True)
    if check and p.returncode:
        raise Alto(f"git {' '.join(args[:2])} failed: {(p.stderr or p.stdout).strip()[:300]}")
    return p


def refs_remotas():
    p = git("ls-remote", "origin", "refs/tags/reel-claim/*", "refs/heads/claims/*", check=False)
    return frozenset(line.split("\t")[1] for line in p.stdout.splitlines() if "\t" in line)


def mapear(ruta):
    """CSV paths were written on another checkout (/home/user/cpe-engine): the queue part maps to this repo's queue."""
    m = re.search(r"/earn/naos/cola/aprobar/(.+)$", ruta or "")
    return os.path.join(COLA, m.group(1)) if m else ruta


def copiar_medios(slug, r, seco):
    """'' when cola/aprobar/<slug>/ has pieza.json and every file it names (real bytes); copies what is missing from the CSV's
    source folder. Else the reason it cannot."""
    import aprobar
    destino = os.path.join(COLA, slug)

    def faltan():
        p = leer_json(os.path.join(destino, "pieza.json"))
        if not p:
            return ["pieza.json"]
        try:
            fs = aprobar.archivos_de(aprobar.cargar(slug), None)
        except SystemExit as x:
            return [str(x.code)]
        return [f for f in fs if not os.path.exists(f) or registro.es_puntero_lfs(f)]

    falta = faltan()
    if not falta:
        return ""
    fuente = fuente_de(r, slug)
    if not fuente:
        return f"media missing in the queue ({', '.join(os.path.basename(f) for f in falta[:3])}) and no source folder to copy from"
    nuevos = [n for n in os.listdir(fuente) if os.path.isfile(os.path.join(fuente, n)) and not os.path.exists(os.path.join(destino, n))]
    origen = {}
    for n in nuevos:
        f = os.path.join(fuente, n)
        if registro.es_puntero_lfs(f):
            real = bytes_de_puntero(f, slug, n)
            if not real:
                return (f"the source {fuente} holds an LFS pointer ({n}) and no copy with that sha256 was found on naos-site Pages "
                        f"({SITIO}/assets/reels/{slug}.mp4) or among the fetched LFS objects ({LFS_OBJETOS})")
            origen[n] = real
        else:
            origen[n] = f
    if seco:
        COPIADOS.append(None)  # marks "would copy": the dry preparar cannot see files that are not there yet
        print(f"    would copy {len(nuevos)} file(s) from {fuente}" + "".join(f"; {n} from {o} (sha256 = oid)" for n, o in origen.items()
                                                                          if not o.startswith(fuente)))
        return ""
    nuevo_dir = not os.path.isdir(destino)
    os.makedirs(destino, exist_ok=True)
    for n in nuevos:
        shutil.copy2(origen[n], os.path.join(destino, n))
        COPIADOS.append(os.path.join(destino, n))
    if nuevo_dir:
        COPIADOS.append(destino)
    falta = faltan()
    return f"still missing after the copy: {', '.join(falta[:3])}" if falta else ""


def oid_de(puntero):
    with open(puntero, encoding="utf-8", errors="replace") as f:
        m = re.search(r"^oid sha256:([0-9a-f]{64})$", f.read(), re.M)
    return m.group(1) if m else ""


def sha256(ruta):
    h = hashlib.sha256()
    with open(ruta, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def bytes_de_puntero(puntero, slug, nombre):
    """The real file behind an LFS pointer, only when its sha256 equals the pointer's oid: first naos-site Pages
    (assets/reels/<slug>.mp4, the bad-hider route), then an object already fetched into n-system's LFS store. '' if none."""
    oid = oid_de(puntero)
    if not oid:
        return ""
    candidatos = ([os.path.join(SITIO, "assets", "reels", f"{slug}.mp4")] if nombre.endswith(".mp4") else []) + \
                 [os.path.join(LFS_OBJETOS, oid[:2], oid[2:4], oid)]
    return next((c for c in candidatos if os.path.isfile(c) and sha256(c) == oid), "")


COPIADOS = []  # what copiar_medios wrote for the piece in hand, so a refusal leaves the queue as it was


def deshacer_copia():
    for f in reversed(COPIADOS):
        if f is None:
            continue
        if os.path.isdir(f):
            try:
                os.rmdir(f)
            except OSError:
                pass
        elif os.path.exists(f):
            os.remove(f)
    COPIADOS.clear()


def fuente_de(r, slug):
    """The CSV's source folder of the piece when it is outside this queue folder ('' if none)."""
    destino = os.path.join(COLA, slug)
    fuentes = [mapear(r.get(k, "")) for k in ("youtube_file_path", "instagram_file_path")]
    return next((f for f in fuentes if f and os.path.isdir(f) and os.path.realpath(f) != os.path.realpath(destino)), "")


def mesa_en_vigor(slug, e, publicados=None):
    """True when a mesa row of the piece's current version is still in force (the engine's own reading, motivo_no_reabrir)."""
    ahora = registro.a_utc(registro.ahora())
    return any(f["version"] == str(e.get("version")) and f["vence_utc"] > ahora and registro.es_mesa(f) for f in filas_de(slug, publicados))


def fijar_sale(slug, slot):
    ruta = os.path.join(COLA, slug, "pieza.json")
    with open(ruta, encoding="utf-8") as f:
        texto = f.read()
    p = json.loads(texto)
    if p.get("sale_utc") == slot:
        return texto
    p["sale_utc"] = slot
    with open(ruta, "w", encoding="utf-8") as f:
        json.dump(p, f, ensure_ascii=False, indent=2)
        f.write("\n")
    return texto


def restaurar_pieza(slug, texto):
    with open(os.path.join(COLA, slug, "pieza.json"), "w", encoding="utf-8") as f:
        f.write(texto)


def preparar_en_slot(slug, slot, ret, seco):
    """The dry preparar --reabrir, with pieza.json already on the new slot: preparar checks the release time in pieza.json,
    so a piece whose old sale_utc has passed (the 14 private ones) was refused before the slot was ever set.
    Returns (rc, output, the pieza.json text before). pieza.json goes back to that text on a refusal, and always in seco."""
    previo = fijar_sale(slug, slot)
    rc, sal = correr([PY, APROBAR, "preparar", slug, "--reabrir", *ret, "--seco"])
    if rc or seco:
        restaurar_pieza(slug, previo)
    return rc, sal, previo


def guardar_main(mensaje, slug):
    rama = git("rev-parse", "--abbrev-ref", "HEAD").stdout.strip()
    if rama != "main":
        raise Alto(f"live runs commit to main; this checkout is on {rama}")
    rutas = [p for p in LEDGERS + [f".github/workflows/publicar-una-vez-{slug}.yml", f"earn/naos/cola/aprobar/{slug}"]
             if os.path.exists(os.path.join(REPO, p))]
    git("add", "--", *rutas)
    if git("diff", "--cached", "--quiet", check=False).returncode == 0:
        return "nothing to commit"
    git("commit", "-q", "-m", f"{mensaje}\n\n{TRAILER}")
    for i in range(3):
        if git("pull", "-q", "--rebase", "--autostash", "origin", "main", check=False).returncode == 0 and \
                git("push", "-q", "origin", "HEAD:main", check=False).returncode == 0:
            return git("rev-parse", "--short", "HEAD").stdout.strip()
    raise Alto("could not push to main after 3 tries: the cron and the Short's link are not on main yet; push by hand first")


# ---------- one piece ----------

def una(slug, donde, slot, r, a, refs, informe):
    """Takes one piece through the line. Returns a report line; raises Alto to stop the day."""
    ahora = registro.ahora()
    t = utc(slot)
    if not t or t < ahora + MARGEN:
        return f"skip {slug}: slot {slot} passed or less than 20 min ahead; N gives a new date"
    vetada = r.get("queue_estado") == "vetada"
    ruta_e = os.path.join(COLA, slug, "estado.json")
    e = leer_json(ruta_e)
    p = leer_json(os.path.join(COLA, slug, "pieza.json"))
    if p and str(p.get("marca") or "naos").lower() != "naos":
        return f"skip {slug}: marca {p.get('marca')} (Dee Dee or other), not NAOS"
    if "youtube" in donde:  # a Reel-only piece has nothing to upload: publicar refuses it, and that stopped the whole queue (12-dic)
        fuente = fuente_de(r, slug)
        canales = (p or (leer_json(os.path.join(fuente, "pieza.json")) if fuente else None) or {}).get("canales")
        if canales is not None and "short" not in canales:
            donde = [d for d in donde if d != "youtube"]
            if not donde:
                return f"skip {slug}: no 'short' in pieza.json canales {canales}, nothing to upload; the day goes on"
            print(f"  [{slug}] no 'short' in pieza.json canales {canales}: YouTube left out, {'+'.join(donde)} goes on")
    nuestra = bool(e and e.get("reabierto") and str(e.get("reabierto", {}).get("utc", "")) >= "2026-12-04")
    pendientes = [d for d in donde if not hecho(slug, d, e, refs=refs)] if nuestra else list(donde)
    if nuestra and not pendientes:
        return f"done {slug}: " + "; ".join(f"{d} {hecho(slug, d, e, refs=refs)}" for d in donde)
    if e and e.get("estado") == "aprobado" and not nuestra and mesa_en_vigor(slug, e):
        return (f"skip {slug}: N's mesa approval of v{e.get('version')} is in force outside this queue (sale {e.get('sale_utc')}); "
                "not touched")
    fuente_e = e or leer_json(os.path.join(fuente_de(r, slug) or "", "estado.json"))
    if not nuestra and (fuente_e or {}).get("estado") not in ("aprobado", "vetada"):
        return (f"refused {slug} (preparar --reabrir takes aprobado, or vetada with N's words): estado is "
                f"{(fuente_e or {}).get('estado') or 'missing'}; nothing copied or written")
    vetada = vetada or (fuente_e or {}).get("estado") == "vetada"
    if "youtube" in pendientes and not cuota_yt.puede("shorts", COSTO_SHORT):
        raise Alto(f"YouTube quota: {COSTO_SHORT} u. do not fit today (project left {cuota_yt.saldo()} u., Pacific day); "
                   f"{slug} and the rest wait for the next Pacific day")

    print(f"  [{slug}] {'+'.join(pendientes)} at {slot}{' (vetada: N, 13:05Z, \"Que entren también\")' if vetada else ''}")
    if not (nuestra and e.get("estado") in ("por-aprobar", "aprobado")):
        COPIADOS.clear()
        falta = copiar_medios(slug, r, a.seco)
        if falta:
            deshacer_copia()
            return f"skip {slug}: {falta}"
        ret = ["--retirado"] if retirado(slug, r) else []
        if a.seco and (None in COPIADOS or not os.path.exists(os.path.join(COLA, slug, "pieza.json"))):
            COPIADOS.clear()
            return f"seco {slug}: would copy the media, then preparar --reabrir{' --retirado' if '--retirado' in ret else ''} on the copy"
        ret += ["--cita", CITA_VETO] if vetada else []
        rc, sal, previo = preparar_en_slot(slug, slot, ret, a.seco)
        if rc:  # nothing of the engine was written (pieza.json is back as it was): this piece stops here, the day goes on
            deshacer_copia()
            return f"refused {slug} (preparar --reabrir): {sal.strip().splitlines()[-1] if sal.strip() else rc}"
        nueva = (re.findall(r"hash_contenido ([0-9a-f]{64})", sal) or [""])[0]
        vieja = (leer_json(ruta_e) or {}).get("hash_contenido", "")
        if nueva and vieja and nueva != vieja:  # what goes out has to be what N approved
            restaurar_pieza(slug, previo)
            deshacer_copia()
            return f"skip {slug}: its content hash today ({nueva[:12]}) is not the approved one ({vieja[:12]}): N sees it first"
        if a.seco:
            print(f"    would set pieza.json sale_utc {slot}; preparar --reabrir{' --retirado' if '--retirado' in ret else ''}"
                  f"{' --cita <veto words>' if vetada else ''}; mesa --decidido-utc "
                  f"{decidido_de(r, vetada)} --cita <mesa_cita + N's repub words + Dale{' + veto' if vetada else ''}>")
            rc, sal = correr([PY, PUBLICAR, *publicar_args(slug, pendientes, a)], eco=False)
            checks = [x.strip() for x in sal.splitlines() if x.strip().startswith("NO ")]
            return (f"seco {slug}: {'+'.join(pendientes)} {slot}{' --retirado' if '--retirado' in ret else ''}; publicar dry before the mesa row: "
                    + ("; ".join(checks) if checks else "all checks ok"))
        rc, sal = correr([PY, APROBAR, "preparar", slug, "--reabrir", *ret])
        if rc:
            restaurar_pieza(slug, previo)
            deshacer_copia()
            raise Alto(f"preparar --reabrir refused {slug}: {sal.strip().splitlines()[-1] if sal.strip() else rc}")
        e = leer_json(ruta_e)
    if e.get("estado") == "por-aprobar":
        if e.get("sale_utc") != slot:
            raise Alto(f"{slug} is por-aprobar for {e.get('sale_utc')}, not the slot {slot}: fix by hand")
        mesa = [PY, APROBAR, "mesa", slug, "--decision", "aprobar", "--version", str(e["version"]), "--hash", e["hash_contenido"],
                "--decidido-utc", decidido_de(r, vetada), "--cita", cita_de(r, vetada)]
        for extra in (["--seco"], []):
            rc, sal = correr(mesa + extra)
            if rc:
                raise Alto(f"mesa refused {slug}: {sal.strip().splitlines()[-1] if sal.strip() else rc}")
        e = leer_json(ruta_e)
        pendientes = [d for d in donde if not hecho(slug, d, e, refs=refs)]
    args = publicar_args(slug, pendientes, a)
    rc, sal = correr([PY, PUBLICAR, *args], eco=False)
    if rc:
        checks = [x.strip() for x in sal.splitlines() if x.strip().startswith("NO ")] or sal.strip().splitlines()[-3:]
        raise Alto(f"publicar dry stops {slug}: {'; '.join(checks)}")
    rc, sal = correr([PY, PUBLICAR, *args, "--de-verdad"])
    if rc:
        motivo = next((x for x in sal.splitlines() if re.search(r"uploadLimitExceeded|quota|cuota|STOPPED|NOT PUBLISHED|DISPATCH", x)), "")
        raise Alto(f"publicar live stopped {slug} (exit {rc}): {motivo.strip() or sal.strip().splitlines()[-1]}")
    e = leer_json(ruta_e)
    yt = next((f["url_short"] for f in filas_de(slug) if f["version"] == str(e["version"]) and f.get("url_short")), "")
    cron = os.path.exists(os.path.join(WORKFLOWS, f"publicar-una-vez-{slug}.yml"))
    vid = (re.findall(r"(?:shorts/|v=|youtu\.be/)([\w-]{11})", yt) or [""])[0]
    msg = (f"publicar: naos republish {a.dia} {slug}" + (f" (YouTube {vid} at {slot})" if vid else "")
           + (" (Instagram one-off cron)" if cron else "")
           + f"\n\nN: \"So decision number 1, yes, go all of it\" and \"Dale\" (chat, 4-dic)."
           + (" Veto: \"Que entren también\" (decisions page, 13:05Z)." if vetada else ""))
    sha = guardar_main(msg, slug)
    informe.append({"slug": slug, "youtube": vid, "slot": slot, "cron": cron, "commit": sha})
    return f"out {slug}: YouTube {vid or '-'} publishAt {slot}; Instagram cron {'yes' if cron else 'no'}; commit {sha}"


def publicar_args(slug, donde, a):
    args = ["--slug", slug, "--canal", "naos", "--donde", ",".join(donde), "--modo", "programar", "--cuando", "now"]
    if "instagram" in donde:
        args.append("--cron")
    if a.valvula_run:
        args += ["--valvula-run", a.valvula_run]
    return args


def privados(filas, a):
    """The 14 private uploads with no date: publicar.py --modo mover, dry only. Says whether the line can move them."""
    for r in filas:
        if r.get("youtube_route") != "mover-or-studio":
            continue
        slug, slot = r.get("youtube_slug") or r["name"], r.get("draft_youtube_publish_at")
        args = ["--slug", slug, "--canal", "naos", "--donde", "youtube", "--modo", "mover", "--cuando", slot,
                "--cita", CITA_REPUB] + (["--valvula-run", a.valvula_run] if a.valvula_run else [])
        rc, sal = correr([PY, PUBLICAR, *args], eco=False)
        checks = [x.strip() for x in sal.splitlines() if x.strip().startswith("NO ")]
        print(f"{slug} -> {slot}: dry exit {rc}; " + ("; ".join(checks) if checks else "all checks ok"))
    return 0


def argumentos(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__)
    ap.add_argument("--csv", required=True, help="republish-plan.csv (n-system, channels/naos)")
    ap.add_argument("--dia", help="YYYY-MM-DD: the upload day of the plan")
    ap.add_argument("--seco", action="store_true", help="dry: writes nothing")
    ap.add_argument("--valvula-run", default="", help="a dry publicar.yml run of today (at most 3 h old) that printed the valve")
    ap.add_argument("--ig-hasta", default=IG_HASTA, help=f"Instagram slots only before this time (token window; default {IG_HASTA})")
    ap.add_argument("--ig-dias", type=int, default=1, help="Instagram-only rows: slots on --dia and this many days after")
    ap.add_argument("--solo", nargs="*", default=[], help="only these slugs (tests)")
    ap.add_argument("--privados", action="store_true", help="dry modo mover for the private uploads with no date, then exit")
    a = ap.parse_args(argv)
    if not a.privados and (not a.dia or not re.match(r"^\d{4}-\d{2}-\d{2}$", a.dia)):
        ap.error("--dia YYYY-MM-DD")
    return a


def main(argv=None):
    a = argumentos(argv)
    filas = leer_csv(a.csv)
    if a.privados:
        return privados(filas, a)
    if not a.seco:
        if git("rev-parse", "--abbrev-ref", "HEAD").stdout.strip() != "main":
            sys.exit("live: run it from a checkout of main")
        git("pull", "-q", "--rebase", "--autostash", "origin", "main")
    refs = refs_remotas()
    dia = [r for r in elegir(filas, a.dia, a.ig_dias, a.ig_hasta) if not a.solo or r["name"] in a.solo]
    print(f"republicar_dia {a.dia}: {len(dia)} row(s){' (SECO: nothing is written)' if a.seco else ''}; "
          f"YouTube quota left today {cuota_yt.saldo()} u. (project; shorts {cuota_yt.saldo('shorts')})")
    lineas, informe, alto = [], [], ""
    for r in dia:
        por_que = salto(r)
        if por_que:
            lineas.append(f"skip {r['name']}: {por_que}")
            continue
        piezas, avisos = plataformas(r, a.ig_hasta)
        lineas += [f"note {r['name']}: {x}" for x in avisos]
        if not piezas:
            lineas.append(f"skip {r['name']}: nothing to send")
            continue
        try:
            for slug, donde, slot in piezas:
                lineas.append(una(slug, donde, slot, r, a, refs, informe))
        except Alto as x:
            alto = str(x)
            lineas.append(f"STOP at {r['name']}: {alto}")
            break
    print("\n".join(lineas))
    print(f"YouTube quota left today: {cuota_yt.saldo()} u. (project; shorts budget {cuota_yt.saldo('shorts')})")
    return 1 if alto else 0


if __name__ == "__main__":
    sys.exit(main())
