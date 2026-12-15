#!/usr/bin/env python3
"""Dry tests of the v2 sender (remitente.py) and of the standing-yes gate it relies on (registro.falla_fila_permanente,
publicar.compuerta_real). No network, no git, no n-system: the 1v1 files are a fixture built here, and the renderer is a
fake that declares the 1v1 contract (CONTRATO_1V1) and copies media made here."""
import datetime as dt, json, os, shutil, subprocess, sys, tempfile, types, unittest

TMP = tempfile.mkdtemp(prefix="prueba-remitente-")
COLA_T = os.path.join(TMP, "cola")
os.makedirs(COLA_T)
os.environ["NAOS_COLA"] = COLA_T
os.environ["NAOS_PUBLICADOS"] = os.path.join(TMP, "publicados.csv")
AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
sys.path.insert(0, os.path.dirname(AQUI))
import remitente as R  # noqa: E402
import registro  # noqa: E402
import publicar  # noqa: E402

UTC, NY = dt.timezone.utc, R.NY
CFG = R.cargar(R.MARCAS)
SI = dict(R.cargar(R.SI), _ruta=R.SI)
BORRADOR = os.path.join(AQUI, "si_permanente_borrador.json")
FLUJO = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(AQUI)))), ".github", "workflows", "marcas.yml")
FFMPEG = shutil.which("ffmpeg") and shutil.which("ffprobe")
AVISO_OK = "Demo account, simulated dollars. Not financial advice. DYOR."


def ny(s):
    return dt.datetime.fromisoformat(s).replace(tzinfo=NY)


def utc(s):
    return dt.datetime.fromisoformat(s).replace(tzinfo=UTC)


def z(t):
    return t.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def escribir(ruta, obj):
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    with open(ruta, "w", encoding="utf-8") as f:
        if isinstance(obj, list):
            f.write("".join(json.dumps(x) + "\n" for x in obj))
        else:
            json.dump(obj, f)


def contienda(d, dia=dt.date(2026, 12, 20), tablero_min=12, llamadas=True, wake_1305=True, inicio=True, veredicto="A"):
    """A contest folder with the 1v1 layout for the New York date `dia` (Day 6 for 20 Dec): Pilot takes BTC long at 58% at
    the 3:05 AM wake and skips ETH short at 41% at 11:05 AM; the board is made `tablero_min` minutes after the day's end;
    two of Pilot's calls closed in week 1 (postmortems.jsonl)."""
    fin = dt.datetime.combine(dia + dt.timedelta(days=1), dt.time(0, 0), UTC)
    hoy = fin - dt.timedelta(days=1)
    if inicio:
        escribir(os.path.join(d, "1v1", "inicio.json"), {"hora": "2026-12-15T00:00:00Z", "capital": 1000.0,
                                                         "temporada": {"k": 1, "inicio": "2026-12-15T00:00:00Z", "fin": "2027-01-14T00:00:00Z"}})
    fila = lambda eq, usd, ret, cm, rpc, g1eq, menos, n, ag=None: {
        "libro": "P", "base": 1000.0, "equity": eq, "usd": usd, "ret": ret, "caida_max": cm, "ret_por_caida": rpc,
        "g1": {"base": 1000.0, "equity": g1eq, "usd": g1eq - 1000.0}, "desk_menos_g1_usd": menos, "vueltas": {"n": n},
        "aprendizaje": {"agentes": ag or {}}}
    duelo = {"n": 130, "veredicto": veredicto, "A": "piloto", "B": "asignador", "inclina": "A"}
    escribir(os.path.join(d, "1v1", "marcador_1v1.json"), {
        "hora": z(fin + dt.timedelta(minutes=tablero_min)), "temporada": 1, "inicio": "2026-12-15T00:00:00Z",
        "fin": "2027-01-14T00:00:00Z", "ganador": {"regla": None, "ganador": None, "texto": "pending N's rule (both candidates below)"},
        "candidatos": {"desk": duelo, "desk_minus_g1": dict(duelo, veredicto="too early")}, "duelo": duelo,
        "mesas": {"piloto": fila(1012.34, 12.34, 0.01234, 0.0123, 1.0033, 1005.0, 7.34, 3,
                                 {"pm": {"n": 2, "brier": 0.2134, "bss": 0.0712, "lam": 0.8}}),
                  "asignador": fila(995.5, -4.5, -0.0045, 0.13, -0.5625, 998.0, -2.5, 1)}})
    escribir(os.path.join(d, "piloto", "estado.json"), {"equity": 1012.34, "envolvente": {"caida_temporada": 0.0021}})
    escribir(os.path.join(d, "asignador", "estado.json"), {"equity": 995.5, "envolvente": {"caida_temporada": 0.13}})
    wakes = [(hoy + dt.timedelta(minutes=m)).strftime("%Y-%m-%dT%H:%MZ") for m in (5, 485, 785, 875, 965, 1235)]
    if not wake_1305:
        wakes = [w for w in wakes if not w.endswith("T13:05Z")]
    escribir(os.path.join(d, "piloto", "nucleo.json"), {"slots_hechos": wakes, "insts": {
        "BTC-USDT-SWAP": {"signal_id": "s-btc", "stop_nominal": 95012.5, "px_entrada": 98000.25}}})
    escribir(os.path.join(d, "asignador", "cio_estado.json"), {"vigente": {"rulebook": 1.1, "twin": 0.9, "quick": 1.0}})
    escribir(os.path.join(d, "asignador", "decisiones.jsonl"), [
        {"hora": z(hoy + dt.timedelta(minutes=10)), "tipo": "cio", "ok": True, "pesos": {"rulebook": 1.2, "twin": 0.8, "quick": 1.0}}])
    filas = [{"hora": z(hoy + dt.timedelta(minutes=8)), "slot": wakes[0], "tipo": "default", "accion": "take", "inst": "SOL-USDT-SWAP",
              "lado": 1, "p": None, "signal_id": "s-sol"}]
    if llamadas:
        filas += [{"hora": z(hoy + dt.timedelta(hours=8, minutes=8)), "slot": wakes[1], "tipo": "agent", "accion": "take",
                   "inst": "BTC-USDT-SWAP", "lado": 1, "p": 0.58, "tilt": 1.05, "manga": "rulebook", "signal_id": "s-btc"},
                  {"hora": z(hoy + dt.timedelta(hours=16, minutes=8)), "slot": wakes[4], "tipo": "agent", "accion": "skip",
                   "inst": "ETH-USDT-SWAP", "lado": -1, "p": 0.41, "signal_id": "s-eth"}]
    escribir(os.path.join(d, "piloto", "decisiones.jsonl"), filas)
    for k, e0, e1, e2 in (("piloto", 1004.0, 1006.0, 1012.34), ("asignador", 1003.0, 1001.0, 995.5)):
        escribir(os.path.join(d, k, "equidad.jsonl"), [{"hora": z(hoy - dt.timedelta(minutes=30)), "equity": e0},
                                                      {"hora": z(hoy + dt.timedelta(minutes=7)), "equity": e1},
                                                      {"hora": z(fin + dt.timedelta(minutes=8)), "equity": e2}])
    for k, n in (("piloto", 3), ("asignador", 2)):
        escribir(os.path.join(d, k, "envios.jsonl"), [{"hora": z(hoy + dt.timedelta(hours=1 + i)), "accion": "enviar"} for i in range(n)]
                 + [{"hora": z(hoy + dt.timedelta(hours=9)), "accion": "saltar"}])
    escribir(os.path.join(d, "piloto", "postmortems.jsonl"), [
        {"signal_id": "s-sol", "trade_id": "s-sol", "inst": "SOL-USDT-SWAP", "side": "long", "opened": "2026-12-16T08:08:00Z",
         "closed": "2026-12-17T10:00:00Z", "stated": {"p_win": 0.62, "by": "pm", "base_rate": 0.37}, "y": False},
        {"signal_id": "s-btc", "trade_id": "s-btc", "inst": "BTC-USDT-SWAP", "side": "long", "opened": z(hoy + dt.timedelta(hours=8)),
         "closed": z(hoy + dt.timedelta(hours=18)), "stated": {"p_win": 0.58, "by": "pm", "base_rate": 0.37}, "y": True}])
    return d


RENDERER = """import argparse, json, os, shutil, sys
CONTRATO_1V1 = {"formato": "%s", "contrato": 1, "carpetas": ["earn/content-production-enterprise/atc/lanzamiento/hacer"]}
AQUI = os.path.dirname(os.path.abspath(__file__))
ap = argparse.ArgumentParser()
for x in ("--datos", "--ahora", "--salida"):
    ap.add_argument(x)
ap.add_argument("--sin-video", action="store_true")
a = ap.parse_args()
p = json.load(open(os.path.join(AQUI, "plan.json"))).get(CONTRATO_1V1["formato"] + "|" + a.ahora)
if not p or p.get("rechazo"):
    print("REFUSED: " + ((p or {}).get("rechazo") or "nothing to show"))
    sys.exit(3)
os.makedirs(a.salida, exist_ok=True)
with open(os.path.join(a.salida, "entorno.json"), "w") as f:
    json.dump(sorted(os.environ), f)
i = p["id"]
if not a.sin_video:
    shutil.copy(os.path.join(AQUI, "medios", "v.mp4"), os.path.join(a.salida, i + ".mp4"))
shutil.copy(os.path.join(AQUI, "medios", "still.png"), os.path.join(a.salida, i + ".png"))
for k in range(1, p.get("feed", 0) + 1):
    shutil.copy(os.path.join(AQUI, "medios", "feed.png"), os.path.join(a.salida, "%%s-feed-%%d.png" %% (i, k)))
if p.get("srt"):
    open(os.path.join(a.salida, i + ".srt"), "w").write(p["srt"])
nj = {"id": i}
nj.update({k: v for k, v in p.items() if k in ("seco", "fixture", "aviso_en_cuadro", "aviso", "numeros", "captions", "texto_post",
                                             "caption_post", "fuentes", "reglas", "titulo")})
json.dump(nj, open(os.path.join(a.salida, i + ".numeros.json"), "w"), ensure_ascii=False)
print("ok")
"""

TODOS = ("primera_llamada", "cierre_1v1", "semana_1v1", "boleta")
V2 = sorted(TODOS)  # plan v2.1's keys (SY-3's draft); historia_punto is the Stories' checkpoint, under SY-4


def nombre_falso(f):
    return CFG["formatos"][f].get("renderer") or f"falso_{f}.py"


def renderers(d, formatos=("primera_llamada", "cierre_1v1", "semana_1v1")):
    """A renderers folder with one fake renderer per format (boleta.py under its own name), a shared module the close
    imports, words, and the media."""
    os.makedirs(os.path.join(d, "medios"), exist_ok=True)
    for f in formatos:
        with open(os.path.join(d, nombre_falso(f)), "w") as x:
            x.write(RENDERER % f + ("import td_1v1\n" if f == "cierre_1v1" else ""))
    with open(os.path.join(d, "td_1v1.py"), "w") as x:
        x.write("# the shared module\n")
    with open(os.path.join(d, "jugada.py"), "w") as x:  # a four-desk renderer: no contract
        x.write("print('four desks')\n")
    from PIL import Image
    Image.new("RGB", (1080, 1920), (90, 10, 20)).save(os.path.join(d, "medios", "still.png"))
    Image.new("RGB", (1080, 1350), (90, 10, 20)).save(os.path.join(d, "medios", "feed.png"))
    if FFMPEG:
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=black:s=360x640:d=4:r=10", "-f", "lavfi",
                        "-i", "anullsrc=r=48000:cl=stereo", "-t", "4", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
                        "-shortest", "-movflags", "+faststart", os.path.join(d, "medios", "v.mp4")], check=True)
    return d


def canonico(vals):
    return sorted(vals)[0]


EXTRA = {"primera_llamada": ("date", "wake", "sleeve", "signal price", "stop", "stop distance", "lean", "size"),
         "cierre_1v1": ("pilot orders sent today", "allocator orders sent today", "pilot skips today", "pilot's calls taken today",
                        "pilot's calls skipped today", "pilot's first call, odds", "each book at the start",
                        "allocator weight, rulebook", "allocator weight, twin engine", "allocator weight, quick",
                        "the record's fingerprint (sha256, first 12)"),
         "semana_1v1": ("pilot return per unit of fall", "allocator return per unit of fall"),
         "boleta": ("brier skill", "lambda", "days", "calls closed", "hits", "expected hits", "closed with no odds")}


def plan_de(formato, t, datos, **cambios):
    """What the fake renderer draws for the slot, in the renderers' own shapes: pairs [label, value] for the close and the
    scoreboard (td_1v1), {"que", "valor", "fuente"} for the first call (arcade_s1), postmortem rows ("fila") for the report
    card; a caption and a post text whose figures are drawn; the legal line."""
    H = R.esperado(formato, t, R.leer_1v1(datos))
    etqs = [alts[0][0] for alts in H.R if alts[0][0] != "odds@fila"] + [e for e in EXTRA[formato] if e in H.E]
    dib = {k: canonico(H.E[k][0]) for k in etqs}
    if formato in ("cierre_1v1", "semana_1v1"):
        numeros = [[k, v] for k, v in dib.items()]
    else:
        numeros = [{"que": k, "valor": v, "fuente": "piloto/decisiones.jsonl line 2", "dibujado": True} for k, v in dib.items()]
    p = {"id": f"ha-{formato}-{t.strftime('%Y%m%d%H%M')}", "numeros": numeros, "aviso_en_cuadro": True, "aviso": AVISO_OK,
         "feed": 6 if formato in ("semana_1v1", "boleta") else 0}
    if formato == "primera_llamada":
        p["aviso_en_cuadro"] = {"ok": True, "lineas": [{"t": "DEMO ACCOUNT, SIMULATED DOLLARS."}, {"t": "NOT FINANCIAL ADVICE. DYOR."}]}
        p.pop("aviso")
        p["numeros"].append({"que": "skips a day", "valor": "2", "fuente": "incentivos.py NIVELES[1].vetos_dia"})
        p["numeros"].append({"que": "sleeve base rate", "valor": "37%", "fuente": "x", "dibujado": False})
        linea = f"Pilot gives it *{dib['odds']}*." if "odds" in dib else "No call *yet*."
        p["srt"] = f"1\n00:00:00,100 --> 00:00:03,000\nDay {dib['day']}. {linea}\n\n"
        p["texto_post"] = (f"Day {dib['day']}, Pilot's first call: {dib['market']} at {dib['odds']} odds, taken. The stop sits at "
                           f"${dib['stop']}. Pilot v Allocator, Season 1. " + R.COLA_TEXTO) if "stop" in dib else \
            f"Day {dib['day']}: no call from Pilot yet. " + R.COLA_TEXTO
    elif formato == "cierre_1v1":
        p["captions"] = [[0.0, 3.0, f"Pilot leads by *{dib['lead in dollars']}*."], [3.0, 6.0, "Each desk against its no-agent *twin*."]]
    elif formato == "semana_1v1":
        p["captions"] = [[0.0, 3.0, f"Worst *falls*: Pilot {dib['pilot worst fall from its season high']}, Allocator "
                                    f"{dib['allocator worst fall from its season high']}."]]
        p["texto_post"] = f"Week 1. Pilot {dib['pilot season in dollars']}, Allocator {dib['allocator season in dollars']}."
    else:
        for fila in ("s-sol", "s-btc"):
            f = H.filas[fila]
            p["numeros"] += [{"que": "odds", "valor": canonico(f["odds"][0]), "fuente": "piloto/postmortems.jsonl", "fila": fila},
                             {"que": "outcome", "valor": canonico(f["outcome"][0]).upper(), "fuente": "piloto/postmortems.jsonl", "fila": fila},
                             {"que": "market", "valor": canonico(f["market"][0]), "fuente": "piloto/postmortems.jsonl", "fila": fila}]
        p["captions"] = [[0.0, 3.0, f"{dib['hits']} of {dib['calls closed']} calls hit."]]
        p["texto_post"] = f"Week 1: Pilot's Brier {dib['brier']} against the base rate."
    p.update(cambios)
    return p


def escribir_plan(rend, planes):
    escribir(os.path.join(rend, "plan.json"), {f"{f}|{z(t)}": p for (f, t), p in planes.items()})


def a_seco(datos, rend, sal, valvula="on"):
    return types.SimpleNamespace(datos=datos, renderers=rend, salida=sal, suponer_valvula=valvula, de_verdad=False)


def si_firmado(rend, formatos=("primera_llamada", "cierre_1v1", "semana_1v1"), version=None):
    """A test standing file with a signed-like row for the v2 formats and the template versions of these fake renderers.
    Test data only: N's si_permanente.json is never written."""
    pl = {}
    for f in formatos:
        ruta, dcl, _ = R.renderer_de(f, rend, CFG["formatos"][f].get("renderer"))
        pl[f] = {"renderer": os.path.basename(ruta), "version": version or R.version_plantilla(ruta, dcl, rend)}
    si = {"filas": [{"id": "SY-T", "tipo": "permanente", "formatos": list(formatos), "palabras": "test words, never N's",
                     "dicho_utc": "2026-12-16T23:00:00Z", "fuente": "prueba_remitente.py", "desde_utc": "2026-12-15T00:00:00Z",
                     "hasta_utc": "2027-01-15T04:59:00Z", "plantillas": pl, "retirada": None}]}
    ruta = os.path.join(tempfile.mkdtemp(dir=TMP), "si.json")
    escribir(ruta, si)
    return dict(si, _ruta=ruta)


class Franjas(unittest.TestCase):
    def test_las_cuatro_franjas_de_la_temporada(self):
        f = lambda s: R.slots(dt.date.fromisoformat(s), CFG)
        P = [("08:50", "historia_punto"), ("16:40", "historia_punto")]  # the Story checkpoints from Wed 16 (D-677)
        self.assertEqual(f("2026-12-14"), [])  # the switch-over: no v2 slot
        self.assertEqual(f("2026-12-15"), [("08:30", "primera_llamada"), ("19:30", "cierre_1v1")])
        self.assertEqual(f("2026-12-19"), sorted([("08:30", "primera_llamada"), ("19:30", "cierre_1v1")] + P))
        self.assertEqual(f("2026-12-20"), sorted([("08:30", "primera_llamada"), ("19:30", "cierre_1v1"), ("20:00", "semana_1v1"),
                                                  ("20:30", "boleta")] + P))
        self.assertEqual(CFG["formatos"]["boleta"]["salidas"], ["ig_carrusel", "yt_short"])  # plan v2.1 4.1
        self.assertEqual(CFG["formatos"]["boleta"]["renderer"], "boleta.py")
        self.assertEqual(f("2027-01-12"), sorted([("08:30", "primera_llamada"), ("19:30", "cierre_1v1")] + P))  # Day 29's close
        self.assertEqual(f("2027-01-13"), sorted([("08:30", "primera_llamada")] + P))  # Day 30's close is final.py's
        self.assertEqual(f("2027-01-14"), [])
        domingos = [d for d in (dt.date(2026, 12, 15) + dt.timedelta(days=i) for i in range(31)) if ("20:00", "semana_1v1") in R.slots(d, CFG)]
        self.assertEqual([d.isoformat() for d in domingos], ["2026-12-20", "2026-12-27", "2027-01-03", "2027-01-10"])
        boletas = [d for d in (dt.date(2026, 12, 15) + dt.timedelta(days=i) for i in range(31)) if ("20:30", "boleta") in R.slots(d, CFG)]
        self.assertEqual(boletas, domingos)

    def test_sin_cron_corre_por_disparos(self):
        import yaml
        with open(FLUJO, encoding="utf-8") as f:
            texto = f.read()
        flujo = yaml.safe_load(texto)
        on = flujo.get(True) or flujo.get("on")
        self.assertNotIn("schedule", on)  # timed crons ran 26 to 142 minutes late; the 11 Dec schedule stays off
        self.assertNotIn("cron:", texto)
        self.assertEqual(on["push"], {"branches": ["main"], "paths": ["earn/naos/cola/disparos/**"]})
        self.assertIn("marca", on["workflow_dispatch"]["inputs"])
        self.assertNotIn("concurrency", flujo)  # a waiting push run never blocks a slot's run
        j = flujo["jobs"]
        self.assertEqual(sorted(j), ["disparar", "leer", "marca"])
        self.assertIn("github.event_name == 'push'", j["disparar"]["if"])
        self.assertIn("github.event_name == 'workflow_dispatch'", j["marca"]["if"])
        self.assertEqual(j["disparar"]["concurrency"]["group"], "disparar-${{ matrix.tick.clave }}")
        self.assertEqual(j["marca"]["concurrency"]["group"], "marcas-${{ matrix.tick.clave }}")
        self.assertEqual(j["disparar"]["permissions"], {"actions": "write", "contents": "read"})
        self.assertEqual(j["marca"]["permissions"], {"contents": "write", "actions": "write"})
        self.assertNotIn("secrets.", yaml.safe_dump(j["disparar"]) + yaml.safe_dump(j["leer"]))  # the push path holds no key
        import re
        self.assertEqual(set(re.findall(r"secrets\.(\w+)", texto)), {"N_SYSTEM_LECTURA"})  # no channel key: publicar.yml holds them
        self.assertNotIn("publicar.py", yaml.safe_dump(j["marca"]))  # nothing posts from the slot's job itself
        self.assertGreaterEqual(j["disparar"]["timeout-minutes"], R.ESPERA_MAX_MIN + max(100, R.LIBRE_MAX_MIN + 45) + 10)
        self.assertIn("remitente.py despachar --tick", yaml.safe_dump(j["disparar"]))
        for nombre, job in j.items():  # tick values reach a shell line only through env
            for st in job["steps"]:
                self.assertNotIn("${{ matrix", st.get("run", ""), f"{nombre}: {st.get('name')}")
                self.assertNotIn("${{ inputs", st.get("run", ""), f"{nombre}: {st.get('name')}")
                self.assertNotIn("${{ steps", st.get("run", ""), f"{nombre}: {st.get('name')}")
        pasos = [st.get("name", "") for st in j["marca"]["steps"]]
        self.assertLess(pasos.index("Wait for the slot"), pasos.index("Main as of the slot (N's rows and the queue; fails closed)"))
        self.assertLess(pasos.index("Main as of the slot (N's rows and the queue; fails closed)"), pasos.index("The sender (try 1)"))
        guardar = [st for st in j["marca"]["steps"] if st.get("id") == "guardar"][0]
        linea = [st for st in j["marca"]["steps"] if st.get("id") == "linea"][0]
        self.assertLess(pasos.index(guardar["name"]), pasos.index(linea["name"]))  # on main before the line runs
        self.assertIn("steps.guardar.outcome == 'success'", linea["if"])
        self.assertIn("remitente.py linea --objetivo", linea["run"])
        self.assertIn('earn/naos/cola/aprobar/"$PREFIJO"*/', guardar["run"])
        herramientas = next(st for st in j["marca"]["steps"] if st.get("name", "").startswith("Render tools"))
        for x in ("ffmpeg", "python3-pil", "python3-numpy", "python3-scipy", "import PIL, numpy, scipy.signal"):
            self.assertIn(x, herramientas["run"])  # cama.py, the bed, imports scipy.signal

    def test_cada_corrida_encuentra_su_franja(self):
        f = lambda s, hechos=(): R.objetivo(utc(s), CFG, hechos)
        self.assertEqual(f("2026-12-17T13:15:00"), ny("2026-12-17T08:30"))  # on time, 15 minutes ahead
        self.assertEqual(f("2026-12-17T13:58:00"), ny("2026-12-17T08:30"))  # 28 minutes late: still its slot
        self.assertIsNone(f("2026-12-17T15:00:00"))  # nothing near
        self.assertEqual(f("2026-12-18T00:15:00"), ny("2026-12-17T19:30"))
        hecho = {("2026-12-20", "1930", "cierre_1v1")}
        self.assertEqual(f("2026-12-21T00:45:00", hecho), ny("2026-12-20T20:00"))  # Monday 00:45Z: the scoreboard
        self.assertEqual(f("2026-12-21T00:45:00"), ny("2026-12-20T19:30"))  # the close first when it never ran
        hecho |= {("2026-12-20", "2000", "semana_1v1")}
        self.assertEqual(f("2026-12-21T01:15:00", hecho), ny("2026-12-20T20:30"))  # Monday 01:15Z: the report card
        self.assertIsNone(f("2026-12-15T00:15:00"))  # the switch-over close is not a v2 slot

    def test_la_cola_es_la_memoria(self):
        c = os.path.join(tempfile.mkdtemp(dir=TMP), "cola")
        escribir(os.path.join(c, "2026-12-17", "0830-primera_llamada.json"), {})
        escribir(os.path.join(c, "2026-12-17", "1930-cierre_1v1.json"), {})
        self.assertEqual(R.hechos_de_cola(c, dt.date(2026, 12, 18)),
                         {("2026-12-17", "0830", "primera_llamada"), ("2026-12-17", "1930", "cierre_1v1")})


class Contrato(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(dir=TMP)

    def archivo(self, nombre, texto):
        with open(os.path.join(self.d, nombre), "w") as f:
            f.write(texto)

    def test_sin_contrato_es_renderer_faltante(self):
        self.archivo("cierre.py", "MESAS = ['equipo', 'escaner', 'mix', 'libro16']\n")
        self.archivo("td.py", "x = 1\n")
        ruta, dcl, falta = R.renderer_de("cierre_1v1", self.d)
        self.assertIsNone(ruta)
        self.assertIn("renderer missing", falta)
        self.assertIn("renderer missing", R.renderer_de("cierre_1v1", os.path.join(self.d, "no-such"))[2])

    def test_un_renderer_declara_su_formato(self):
        self.archivo("cierre.py", 'CONTRATO_1V1 = {"formato": "cierre_1v1", "carpetas": ["earn/content-production-enterprise/library/videos-2026-12-14"]}\n')
        self.archivo("semana.py", 'CONTRATO_1V1 = {"formatos": ["semana_1v1"]}\n')
        ruta, dcl, falta = R.renderer_de("cierre_1v1", self.d)
        self.assertEqual((os.path.basename(ruta), falta), ("cierre.py", ""))
        self.assertEqual(os.path.basename(R.renderer_de("semana_1v1", self.d)[0]), "semana.py")
        self.assertIn("renderer missing", R.renderer_de("primera_llamada", self.d)[2])

    def test_dos_renderers_del_mismo_formato_se_niegan(self):
        self.archivo("a.py", 'CONTRATO_1V1 = {"formato": "cierre_1v1"}\n')
        self.archivo("b.py", 'CONTRATO_1V1 = {"formato": "cierre_1v1"}\n')
        self.assertIn("two renderers", R.renderer_de("cierre_1v1", self.d)[2])

    def test_la_declaracion_se_lee_sin_correr_el_archivo(self):
        marca = os.path.join(self.d, "corrio")
        self.archivo("x.py", f"open({marca!r}, 'w').write('ran')\nCONTRATO_1V1 = {{'formato': 'cierre_1v1'}}\n")
        self.assertEqual(R.declaracion(os.path.join(self.d, "x.py")), {"formato": "cierre_1v1"})
        self.assertFalse(os.path.exists(marca))
        self.archivo("y.py", "CONTRATO_1V1 = dict(formato=input())\n")  # not a literal: no contract
        self.assertIsNone(R.declaracion(os.path.join(self.d, "y.py")))

    def test_carpetas_que_se_piden(self):
        self.archivo("cierre.py", 'CONTRATO_1V1 = {"formato": "cierre_1v1", "carpetas": ['
                     '"earn/content-production-enterprise/atc/lanzamiento/hacer", '
                     '"earn/trading-desk/regimen5/mesa/contienda/datos/full", "earn/trading-desk/regimen5/mesa/contienda/../x", '
                     '"earn/otra/cosa", "earn/trading-desk/regimen5/mesa/contienda/quick"]}\n')
        lista, malas = R.carpetas(CFG, self.d)
        self.assertEqual(lista[:len(CFG["n_system"]["carpetas"])], CFG["n_system"]["carpetas"])
        self.assertIn("earn/content-production-enterprise/atc/lanzamiento/hacer", lista)
        self.assertIn("earn/trading-desk/regimen5/mesa/contienda/quick", lista)
        self.assertEqual(len(malas), 3)
        self.assertFalse(any("datos/full" in c or "cache_sellado" in c or ".." in c for c in lista))

    def test_la_version_de_la_plantilla(self):
        raiz = tempfile.mkdtemp(dir=TMP)
        rend = os.path.join(raiz, R.RENDERERS_REL)
        os.makedirs(os.path.join(rend, "comun"))
        os.makedirs(os.path.join(rend, "fixtures"))
        os.makedirs(os.path.join(raiz, "earn/content-production-enterprise/atc/lanzamiento/hacer"))
        texto = ('import td_1v1\nCONTRATO_1V1 = {"formato": "cierre_1v1", "carpetas": '
                 '["earn/content-production-enterprise/atc/lanzamiento/hacer"]}\n')
        for ruta, t in ((os.path.join(rend, "cierre.py"), texto), (os.path.join(rend, "td_1v1.py"), "a = 1\n"),
                        (os.path.join(rend, "comun", "look.js"), "x\n"), (os.path.join(rend, "fixtures", "f.json"), "{}"),
                        (os.path.join(raiz, "earn/content-production-enterprise/atc/lanzamiento/hacer/sonido.py"), "s = 1\n")):
            with open(ruta, "w") as f:
                f.write(t)
        v = lambda: R.version_plantilla(*R.renderer_de("cierre_1v1", rend)[:2], rend)
        v0 = v()
        self.assertRegex(v0, r"^[0-9a-f]{12}$")
        with open(os.path.join(rend, "fixtures", "f.json"), "w") as f:
            f.write('{"otro": 1}')
        os.makedirs(os.path.join(rend, "comun", "__pycache__"))
        with open(os.path.join(rend, "comun", "__pycache__", "x.pyc"), "w") as f:
            f.write("bytes")
        self.assertEqual(v(), v0)  # data and caches are not the template
        for ruta in (os.path.join(rend, "td_1v1.py"), os.path.join(rend, "comun", "look.js"),
                     os.path.join(raiz, "earn/content-production-enterprise/atc/lanzamiento/hacer/sonido.py")):
            antes = v()
            with open(ruta, "a") as f:
                f.write("# changed\n")
            self.assertNotEqual(v(), antes, ruta)

    def test_el_renderer_con_nombre(self):
        """Plan v2.1 names boleta.py: until it lands the format is skipped; landed without the contract it is refused."""
        ruta, dcl, falta = R.renderer_de("boleta", self.d, "boleta.py")
        self.assertIn("has not landed", falta)
        self.archivo("otro.py", 'CONTRATO_1V1 = {"formato": "boleta"}\n')  # only the named file counts
        self.assertIn("has not landed", R.renderer_de("boleta", self.d, "boleta.py")[2])
        self.archivo("boleta.py", "x = 1\n")
        self.assertIn("does not declare", R.renderer_de("boleta", self.d, "boleta.py")[2])
        self.archivo("boleta.py", 'CONTRATO_1V1 = {"formato": "boleta"}\n')
        self.assertEqual(os.path.basename(R.renderer_de("boleta", self.d, "boleta.py")[0]), "boleta.py")

    def test_la_plantilla_sigue_los_imports(self):
        """cierre.py hands over to cierre_1v1.py, which imports td_1v1.py: all three are the template; activo.py is not."""
        self.archivo("cierre.py", 'CONTRATO_1V1 = {"formato": "cierre_1v1"}\ndef main():\n    import cierre_1v1\n')
        self.archivo("cierre_1v1.py", "import td_1v1 as U\nfrom td import usd\n")
        self.archivo("td_1v1.py", "import json\n")
        self.archivo("td.py", "x = 1\n")
        self.archivo("activo.py", "y = 1\n")
        os.makedirs(os.path.join(self.d, "s1", ".trabajo"))
        self.archivo("s1/ORIGEN.json", "{}")
        self.archivo("s1/.trabajo/tmp.json", "{}")
        ruta, dcl, _ = R.renderer_de("cierre_1v1", self.d)
        nombres = sorted(os.path.relpath(x, self.d) for x in R.archivos_plantilla(ruta, dcl, self.d))
        self.assertEqual(nombres, ["cierre.py", "cierre_1v1.py", os.path.join("s1", "ORIGEN.json"), "td.py", "td_1v1.py"])
        v0 = R.version_plantilla(ruta, dcl, self.d)
        self.archivo("activo.py", "y = 2\n")
        self.assertEqual(R.version_plantilla(ruta, dcl, self.d), v0)
        self.archivo("td_1v1.py", "import json  # changed\n")
        self.assertNotEqual(R.version_plantilla(ruta, dcl, self.d), v0)

    def test_el_renderer_corre_sin_credenciales(self):
        """Only names are compared, never values: a failure must not print the environment."""
        guardado = {k: os.environ.get(k) for k in ("DD_INSTAGRAM_TOKEN", "DD_OAUTH_CLIENT_ID", "N_SYSTEM_LECTURA", "GITHUB_TOKEN",
                                                   "OKX_PASSPHRASE", "GCP_SA_KEY_B64", "TD_API_KEY")}
        try:
            for k in guardado:
                os.environ[k] = "x"
            nombres = set(R.entorno_render())
            self.assertEqual(sorted(nombres & set(guardado)), [])
            self.assertEqual(sorted(k for k in nombres if R.SECRETO.search(k)), [])
            self.assertIn("PATH", nombres)
            self.assertEqual(R.entorno_render().get("PYTHONDONTWRITEBYTECODE"), "1")
        finally:
            for k, v in guardado.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v


class Frescura(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(dir=TMP)

    def f(self, formato, t, **kw):
        contienda(self.d, **kw)
        return R.frescura(formato, t, R.leer_1v1(self.d), CFG)

    def test_el_tablero_del_cierre(self):
        t = ny("2026-12-20T19:30")
        self.assertEqual(self.f("cierre_1v1", t), ("", False))
        m, puede = self.f("cierre_1v1", t, tablero_min=-52)  # the 23:08Z tick's board: before the day's end
        self.assertIn("stale", m)
        self.assertTrue(puede)
        m, puede = self.f("cierre_1v1", t, tablero_min=70)  # the next hour's board is not the close's
        self.assertIn("stale", m)
        self.assertFalse(puede)
        self.assertEqual(self.f("semana_1v1", ny("2026-12-20T20:00")), ("", False))
        self.assertEqual(self.f("boleta", ny("2026-12-20T20:30"), tablero_min=67), ("", False))  # the 01:07Z tick's board
        self.assertIn("stale", self.f("boleta", ny("2026-12-20T20:30"), tablero_min=130)[0])

    def test_sin_inicio_no_empezo(self):
        contienda(self.d, inicio=False)
        os.remove(os.path.join(self.d, "1v1", "marcador_1v1.json"))
        m, puede = R.frescura("cierre_1v1", ny("2026-12-20T19:30"), R.leer_1v1(self.d), CFG)
        self.assertIn("not started", m)
        self.assertTrue(puede)

    def test_la_primera_llamada(self):
        t = ny("2026-12-20T08:30")
        self.assertEqual(self.f("primera_llamada", t), ("", False))  # a real call at 3:08 AM: nothing later can come first
        self.assertEqual(self.f("primera_llamada", t, llamadas=False), ("", False))  # no call, the 8:05 wake on record
        m, puede = self.f("primera_llamada", t, llamadas=False, wake_1305=False)
        self.assertIn("13:05Z wake", m)
        self.assertTrue(puede)


class Chequeo(unittest.TestCase):
    T = {"primera_llamada": ny("2026-12-20T08:30"), "cierre_1v1": ny("2026-12-20T19:30"), "semana_1v1": ny("2026-12-20T20:00"),
         "boleta": ny("2026-12-20T20:30")}

    def setUp(self):
        self.d = contienda(tempfile.mkdtemp(dir=TMP))
        self.D = R.leer_1v1(self.d)

    def chequeo(self, formato, p, vivo=False, salida="ig_reel", notas=None, d=None):
        nj = {k: v for k, v in p.items() if k not in ("feed", "srt", "id")}
        caps = R.captions_de(nj)
        if not caps and p.get("srt"):
            ruta = os.path.join(tempfile.mkdtemp(dir=TMP), "x.srt")
            with open(ruta, "w") as f:
                f.write(p["srt"])
            caps = R.captions_de(nj, ruta)
        textos = [(f"post text ({salida})", R.texto_para(salida, nj, caps)), ("title", "Hallucinated Alpha · test")]
        return R.chequeo(formato, nj, self.T[formato], d or self.D, textos, vivo=vivo, caps=caps, notas=notas)

    def test_los_hechos_de_cada_formato(self):
        E = R.esperado("primera_llamada", self.T["primera_llamada"], self.D).E
        self.assertEqual(E["day"][0], {"6", "Day 6"})  # Sun 20 Dec, 8:30 AM: Day 6
        self.assertEqual(E["date"][0], {"SUN 20 DEC"})
        self.assertEqual(E["call"][0], {"take"})
        self.assertEqual(E["market"][0], {"BTC long"})
        self.assertEqual(E["odds"][0], {"58%"})
        self.assertIn("3:05 AM ET", E["wake"][0])
        self.assertEqual(E["sleeve"][0], {"Rulebook"})
        self.assertIn("98,000", E["signal price"][0])
        self.assertIn("95,012", E["stop"][0])
        self.assertIn("-3.0%", E["stop distance"][0])
        self.assertEqual((E["lean"][0], E["size"][0] >= {"1.05x"}), ({"+5%"}, True))
        E = R.esperado("cierre_1v1", self.T["cierre_1v1"], self.D).E
        self.assertEqual(E["day"][0], {"6", "Day 6"})
        self.assertEqual(E["pilot equity"][0], {"$1,012.34"})
        self.assertIn("+0.6%", E["pilot today"][0])  # against the previous close's tick (1,006.00)
        self.assertIn("−0.5%", E["allocator today"][0])
        self.assertIn("13.0%", E["allocator fall from its season high"][0])
        self.assertEqual(E["pilot minus its no-agent twin (g1)"][0], {"+$7.34"})
        self.assertEqual(E["the board's call (per unit of risk)"][0], {"Pilot ahead", "Pilot leads"})
        self.assertEqual(E["lead in dollars"][0], {"$16.84"})
        self.assertEqual((E["pilot orders sent today"][0], E["allocator orders sent today"][0]), ({"3"}, {"2"}))
        self.assertEqual((E["pilot skips today"][0], E["pilot's calls taken today"][0], E["pilot's calls skipped today"][0]),
                         ({"1"}, {"1"}, {"1"}))
        self.assertEqual(E["pilot's first call, odds"][0], {"58%"})
        self.assertIn("1.20", E["allocator weight, rulebook"][0])  # the day's first CIO row, not the weights in force
        self.assertIn("$1,000", E["each book at the start"][0])
        self.assertRegex(canonico(E["the record's fingerprint (sha256, first 12)"][0]), r"^[0-9a-f]{12}$")
        E = R.esperado("semana_1v1", self.T["semana_1v1"], self.D).E
        self.assertEqual(E["week"][0], {"1", "Week 1"})
        self.assertIn("13.0%", E["allocator worst fall from its season high"][0])
        self.assertIn("1.00", E["pilot return per unit of fall"][0])
        self.assertEqual(E["pilot season in dollars"][0], {"+$12.34"})
        H = R.esperado("boleta", self.T["boleta"], self.D)
        self.assertEqual((H.E["calls closed"][0], H.E["hits"][0]), ({"2"}, {"1"}))
        self.assertEqual((H.E["days"][0], H.E["closed with no odds"][0]), ({"1 to 6"}, {"0"}))  # Sun 20 Dec: Day 1 to 6
        self.assertIn("0.213", H.E["brier"][0])
        self.assertEqual(H.filas["s-sol"]["odds"][0], {"62%"})
        self.assertIn("miss", H.filas["s-sol"]["outcome"][0])

    def test_el_veredicto_sigue_la_regla(self):
        for v, palabras in (("B", {"Allocator ahead", "Allocator leads"}), ("too close to call", {"too close to call"}),
                            ("too early", {"too early", "too early to call"}), ("n/a", {"no call yet", "n/a"})):
            d = contienda(tempfile.mkdtemp(dir=TMP), veredicto=v)
            self.assertEqual(R.veredicto(R.leer_1v1(d))[0], palabras, v)
        m = R.cargar(os.path.join(self.d, "1v1", "marcador_1v1.json"))
        m["ganador"]["regla"] = "desk_minus_g1"  # the rule N picks decides which duel the frame shows
        escribir(os.path.join(self.d, "1v1", "marcador_1v1.json"), m)
        self.assertEqual(R.veredicto(R.leer_1v1(self.d))[0], {"too early", "too early to call"})

    def test_un_cuadro_que_cuadra_en_cada_forma(self):
        for formato, t in self.T.items():
            notas = []
            self.assertEqual(self.chequeo(formato, plan_de(formato, t, self.d), notas=notas), [], formato)
            if formato == "primera_llamada":
                self.assertEqual(notas, ["skips a day = 2 (the renderer's source: incentivos.py NIVELES[1].vetos_dia)"])

    def test_sin_llamada_todavia(self):
        d = contienda(tempfile.mkdtemp(dir=TMP), llamadas=False)
        t = self.T["primera_llamada"]
        p = plan_de("primera_llamada", t, d)
        p["numeros"] += [{"que": "wake 08:05Z", "valor": "3:05 AM ET", "fuente": "libro_vivo.py EVENT_CLOCK"},
                         {"que": "next wake", "valor": "9:41 AM ET", "fuente": "piloto/ronda_1v1.jsonl tick minute"}]
        self.assertEqual(self.chequeo("primera_llamada", p, d=R.leer_1v1(d)), [])
        p["numeros"].append({"que": "wake 13:05Z", "valor": "8:35 AM ET", "fuente": "x"})
        self.assertTrue(any("wake 13:05Z" in x for x in self.chequeo("primera_llamada", p, d=R.leer_1v1(d))))
        p = plan_de("primera_llamada", t, d)
        p["numeros"].append({"que": "odds", "valor": "58%", "fuente": "x"})  # a call the record does not have
        self.assertTrue(any(x.startswith("odds:") for x in self.chequeo("primera_llamada", p, d=R.leer_1v1(d))))

    def test_una_cifra_cambiada_y_una_sin_fuente(self):
        t = self.T["cierre_1v1"]
        p = plan_de("cierre_1v1", t, self.d)
        p["numeros"] = [[k, "$1,012.43" if k == "pilot equity" else v] for k, v in p["numeros"]] + [["Pilot Sharpe", "1.84"]]
        f = self.chequeo("cierre_1v1", p)
        self.assertTrue(any(x.startswith("pilot equity: frame '$1,012.43'") for x in f), f)
        self.assertTrue(any("Pilot Sharpe" in x and "names its source" in x for x in f), f)
        p = plan_de("primera_llamada", self.T["primera_llamada"], self.d)
        for x in p["numeros"]:
            if x["que"] == "skips a day":
                x.pop("fuente")
        self.assertTrue(any("skips a day" in x for x in self.chequeo("primera_llamada", p)))

    def test_una_cifra_del_texto_que_el_cuadro_no_dibuja(self):
        t = self.T["cierre_1v1"]
        f = self.chequeo("cierre_1v1", plan_de("cierre_1v1", t, self.d, texto_post="Day 6. Pilot up $99.00 today."))
        self.assertTrue(any("'$99.00'" in x for x in f), f)
        f = self.chequeo("cierre_1v1", plan_de("cierre_1v1", t, self.d, texto_post="Day 9 closes tomorrow."))
        self.assertTrue(any("'Day 9'" in x for x in f), f)
        self.assertEqual(self.chequeo("cierre_1v1", plan_de("cierre_1v1", t, self.d, texto_post="Day 7 closes tomorrow.")), [])
        f = self.chequeo("cierre_1v1", plan_de("cierre_1v1", t, self.d, captions=[[0, 3, "Pilot −$4.51 behind."]]))
        self.assertTrue(any("caption figure '−$4.51'" in x for x in f), f)
        # a figure ends on a digit or %: the comma or the period of the sentence is not part of it
        self.assertEqual(R.CIFRA.findall("Pilot ended at $3,665, up 4.2%, on Day 7; the stop sat at $95,012.50. Then $5."),
                         ["$3,665", "4.2%", "Day 7", "$95,012.50", "$5"])
        self.assertEqual(self.chequeo("cierre_1v1", plan_de("cierre_1v1", t, self.d,
                                                            texto_post="Each book started at $1,000, and Day 7 closes tomorrow.")), [])

    def test_falta_una_etiqueta_obligatoria(self):
        t = self.T["cierre_1v1"]
        p = plan_de("cierre_1v1", t, self.d)
        p["numeros"] = [x for x in p["numeros"] if x[0] != "allocator fall from its season high"]
        self.assertTrue(any(x.startswith("allocator fall from its season high or") and x.endswith("not drawn")
                            for x in self.chequeo("cierre_1v1", p)))

    def test_el_aviso_del_cuadro(self):
        t = self.T["cierre_1v1"]
        f = self.chequeo("cierre_1v1", plan_de("cierre_1v1", t, self.d, aviso="Demo account, simulated dollars. Not financial advice."))
        self.assertTrue(any("lacks" in x for x in f), f)  # td_1v1's old AVISO, without DYOR
        f = self.chequeo("cierre_1v1", plan_de("cierre_1v1", t, self.d, aviso_en_cuadro="yes"))
        self.assertTrue(any("aviso_en_cuadro" in x for x in f), f)
        f = self.chequeo("primera_llamada", plan_de("primera_llamada", self.T["primera_llamada"], self.d,
                                                    aviso_en_cuadro={"ok": False, "lineas": []}))
        self.assertTrue(any("aviso_en_cuadro" in x for x in f), f)

    def test_un_render_seco_nunca_en_vivo(self):
        for campo in ("seco", "fixture"):
            p = plan_de("cierre_1v1", self.T["cierre_1v1"], self.d, **{campo: "invented, labelled on every frame"})
            self.assertEqual(self.chequeo("cierre_1v1", p), [])
            self.assertTrue(any("dry render" in x for x in self.chequeo("cierre_1v1", p, vivo=True)))
        p = plan_de("cierre_1v1", self.T["cierre_1v1"], self.d, reglas={"pasa": False})
        self.assertTrue(any("reel rules" in x for x in self.chequeo("cierre_1v1", p)))

    def test_la_boleta_fila_por_fila(self):
        t = self.T["boleta"]
        p = plan_de("boleta", t, self.d)
        for x in p["numeros"]:
            if x.get("fila") == "s-sol" and x["que"] == "outcome":
                x["valor"] = "HIT"  # s-sol missed
        self.assertTrue(any("row s-sol" in x for x in self.chequeo("boleta", p)))
        p = plan_de("boleta", t, self.d)
        for x in p["numeros"]:
            x.pop("fila", None)
        f = self.chequeo("boleta", p)
        self.assertTrue(any("without its postmortem row" in x for x in f), f)
        self.assertTrue(any("odds@fila" in x for x in f), f)
        p = plan_de("boleta", t, self.d)
        p["numeros"] = [dict(x, valor="0.25") if x["que"] == "brier" else x for x in p["numeros"]]
        self.assertTrue(any(x.startswith("brier:") for x in self.chequeo("boleta", p)))

    def mas_filas(self, d, filas):
        with open(os.path.join(d, "piloto", "postmortems.jsonl"), "a", encoding="utf-8") as f:
            f.write("".join(json.dumps(x) + "\n" for x in filas))

    def test_la_boleta_cuenta_solo_las_llamadas_con_odds(self):
        """A row of the default has no odds (stated.p_win null): counted apart, never in the calls, the hits or the expected
        hits (boleta.py on its week-1 fixture: 5 rows closed, 4 calls drawn)."""
        self.mas_filas(self.d, [{"signal_id": "s-def", "trade_id": "s-def", "inst": "XRP-USDT-SWAP", "side": "short",
                                 "opened": "2026-12-18T00:08:00Z", "closed": "2026-12-19T02:00:00Z",
                                 "stated": {"p_win": None, "by": "default"}, "plan": {"accion": "default"}, "y": True}])
        D = R.leer_1v1(self.d)
        E = R.esperado("boleta", self.T["boleta"], D).E
        self.assertEqual((E["calls closed"][0], E["hits"][0], E["closed with no odds"][0]), ({"2"}, {"1"}, {"1"}))
        self.assertIn("1.20", E["expected hits"][0])
        p = plan_de("boleta", self.T["boleta"], self.d)
        self.assertEqual(self.chequeo("boleta", p, d=D), [])
        for etq, v in (("calls closed", "3"), ("hits", "2"), ("closed with no odds", "0")):  # the default row counted as a call
            q = dict(p, numeros=[dict(x, valor=v) if x["que"] == etq else x for x in p["numeros"]])
            self.assertTrue(any(x.startswith(f"{etq}: frame '{v}'") for x in self.chequeo("boleta", q, d=D)), etq)

    def test_la_boleta_de_la_semana_2_empieza_el_dia_7(self):
        """A card holds the rows closed from the later of Day 1's start and the close 7 days back: the first card ends at Day
        6's close (Sun 20 Dec, 7 PM New York), so the second starts at Day 7's, never Day 8's, and no close falls in no week."""
        d = contienda(tempfile.mkdtemp(dir=TMP), dia=dt.date(2026, 12, 27))
        self.mas_filas(d, [{"signal_id": "s-d7", "trade_id": "s-d7", "inst": "ETH-USDT-SWAP", "side": "short",
                            "opened": "2026-12-20T16:08:00Z", "closed": "2026-12-21T10:00:00Z",
                            "stated": {"p_win": 0.41, "by": "pm", "base_rate": 0.37}, "y": True}])
        D = R.leer_1v1(d)
        t = ny("2026-12-27T20:30")
        E = R.esperado("boleta", t, D).E
        self.assertEqual((E["week"][0], E["days"][0]), ({"2", "Week 2"}, {"7 to 13"}))
        self.assertEqual((E["calls closed"][0], E["hits"][0]), ({"2"}, {"2"}))  # s-d7 (closed Day 7) and s-btc (Day 13)
        self.assertIn("0.99", E["expected hits"][0])
        p = plan_de("boleta", t, d, texto_post="Week 2: 2 calls closed and 2 won; the odds expected 0.99.")
        self.assertEqual(R.chequeo("boleta", p, t, D, [("post text (ig_carrusel)", R.texto_para("ig_carrusel", p))]), [])

    def test_los_textos_por_plataforma(self):
        nj = {"texto_post": "Day 6. Pilot leads. " + R.COLA_TEXTO}
        ig, yt = R.texto_para("ig_reel", nj), R.texto_para("yt_short", nj)
        self.assertTrue(ig.endswith(R.COLA_TEXTO) and yt.endswith(R.COLA_TEXTO))
        self.assertEqual(ig.count(R.COLA_TEXTO), 1)
        self.assertIn(R.PIE_IG, ig)
        self.assertNotIn(R.PIE_IG, yt)
        self.assertEqual(R.texto_para("ig_carrusel", {"caption_post": "See the link in bio."}).count("link in bio"), 1)
        caps = R.captions_de({"captions": [[0, 1, "Pilot leads by *$16.84*."]]})
        self.assertEqual(R.texto_base({}, caps), "Pilot leads by $16.84.")  # no post text: the burned captions


class Puerta(unittest.TestCase):
    def test_ninguna_fila_deja_pasar_una_plantilla_sin_aprobar(self):
        """Today no row of N's file covers a v2 format; after he signs, a row still holds any template he has not approved."""
        d = dt.date(2026, 12, 15)
        while d <= dt.date(2027, 1, 13):
            for h, fm in R.slots(d, CFG):
                t = R.en_ny(d, h).astimezone(UTC)
                fila, razon = R.permiso(fm, [t, t + R.MARGEN_YT], SI)
                self.assertTrue(fila is None or R.pin_plantilla(fila, fm, "000000000000"), f"{d} {h} {fm}: {razon}")
            d += dt.timedelta(days=1)

    def test_las_filas_de_n_intactas(self):
        self.assertEqual([f["id"] for f in SI["filas"]][:3], ["SY-1", "SY-2", "PRE-1"])
        self.assertNotIn("borradores", SI)
        for f in SI["filas"]:
            if f["id"] in ("SY-1", "SY-2"):
                self.assertFalse(set(f["formatos"]) & set(CFG["formatos"]))

    def test_el_borrador_sy3_no_es_una_fila(self):
        b = R.cargar(BORRADOR)
        sy3 = b["borradores"][0]
        self.assertEqual(sy3["id"], "SY-3")
        self.assertEqual(sorted(sy3["formatos"]), V2)  # the v2 keys; the Story checkpoint is SY-4's (D-677)
        self.assertIsNone(sy3["palabras"])
        self.assertIsNone(sy3["dicho_utc"])
        self.assertNotIn("filas", b)
        self.assertIsNone(registro.fila_permanente("SY-3", "cierre_1v1", utc("2026-12-20T00:30:00"), ruta=BORRADOR)[0])
        self.assertIn("and Pilot's report card (Sunday 8:30 PM ET)", sy3["texto_propuesto"])  # plan v2.1 4.3
        self.assertEqual(sorted(sy3["plantillas"]), V2)
        self.assertTrue(all(x["version"] is None for x in sy3["plantillas"].values()))

    def test_la_plantilla_aprobada(self):
        fila = {"id": "SY-T", "plantillas": {"cierre_1v1": {"version": "abc123abc123"}}}
        self.assertEqual(R.pin_plantilla(fila, "cierre_1v1", "abc123abc123"), "")
        self.assertIn("template changed", R.pin_plantilla(fila, "cierre_1v1", "fff000fff000"))
        self.assertIn("names no approved template", R.pin_plantilla(fila, "semana_1v1", "abc123abc123"))
        self.assertIn("names no approved template", R.pin_plantilla({"id": "SY-1"}, "cierre_1v1", "abc123abc123"))

    def test_la_valvula(self):
        self.assertEqual(R.valvula({"PUBLICAR_DEEDEE": "ON"}), ("on", "environment"))
        self.assertEqual(R.valvula({}, "on")[0], "on")
        self.assertEqual(R.valvula({})[0], "unset")


@unittest.skipUnless(FFMPEG, "needs ffmpeg and ffprobe")
class Dia(unittest.TestCase):
    """Whole slots through the sender, dry, on the fixture and the fake renderers."""

    def setUp(self):
        self.datos = contienda(tempfile.mkdtemp(dir=TMP))
        self.rend = renderers(tempfile.mkdtemp(dir=TMP))
        self.sal = tempfile.mkdtemp(dir=TMP)
        self.t = dict(Chequeo.T)
        escribir_plan(self.rend, {(f, t): plan_de(f, t, self.datos) for f, t in self.t.items()})
        self.cola_antes = sorted(os.listdir(COLA_T))

    def correr_main(self, *args, si=None):
        orig_si, orig_enviar = R.SI, R.Remitente.enviar
        R.SI = si["_ruta"] if si else orig_si

        def nunca(*a, **k):
            raise AssertionError("a dry run reached the line")
        R.Remitente.enviar = nunca
        try:
            return R.main(list(args) + ["--salida", self.sal, "--datos", self.datos, "--renderers", self.rend])
        finally:
            R.SI, R.Remitente.enviar = orig_si, orig_enviar

    def entradas(self):
        out = {}
        for r, _, fs in os.walk(os.path.join(self.sal, "cola")):
            for f in fs:
                out[f] = R.cargar(os.path.join(r, f))
        return out

    def test_un_dia_seco_con_la_valvula_supuesta_no_publica_nada(self):
        leidos, orig = [], R.cargar
        R.cargar = lambda ruta: (leidos.append(os.path.abspath(ruta)), orig(ruta))[1]
        try:
            rc = self.correr_main("dia", "2026-12-20", "--suponer-valvula", "on")
        finally:
            R.cargar = orig
        self.assertEqual(rc, 0)
        e = self.entradas()
        self.assertEqual(sorted(e), ["0830-primera_llamada.json", "0850-historia_punto.json", "1640-historia_punto.json",
                                     "1930-cierre_1v1.json", "2000-semana_1v1.json", "2030-boleta.json"])
        b = e.pop("2030-boleta.json")  # boleta.py has not landed: skipped, as plan v2.1 says, not refused
        self.assertEqual((b["resultado"], b["decision"]), ("saltado", "no"))
        self.assertIn("boleta.py has not landed", b["razon"])
        for k in ("0850-historia_punto.json", "1640-historia_punto.json"):  # no historia_punto.py in these fake renderers
            b = e.pop(k)
            self.assertEqual((b["resultado"], b["decision"]), ("saltado", "no"))
            self.assertIn("historia_punto.py has not landed", b["razon"])
        for x in e.values():
            self.assertEqual(x["chequeo"], "ok", x.get("chequeo"))
            self.assertEqual((x["decision"], x["resultado"]), ("no", "retenido"))
            self.assertIn("no standing row", x["razon"])
            self.assertTrue(x["sintetico"])
            self.assertRegex(x["plantilla"]["version"], r"^[0-9a-f]{12}$")
        self.assertEqual(sorted(e["2000-semana_1v1.json"]["salidas"]), ["ig_carrusel", "yt_short"])
        self.assertEqual(len(e["2000-semana_1v1.json"]["salidas"]["ig_carrusel"]["archivos"]), 6)
        self.assertNotIn(os.path.abspath(BORRADOR), leidos)  # the SY-3 draft is never read
        self.assertFalse(any(os.path.basename(x) == "marcador.json" for x in leidos))
        self.assertEqual(sorted(os.listdir(COLA_T)), self.cola_antes)  # nothing staged for the line
        entorno = R.cargar(os.path.join(self.sal, "render", "20261220-1930", "cierre_1v1", "entorno.json"))
        self.assertFalse([k for k in entorno if "TOKEN" in k or k.startswith("DD_")])

    def test_con_una_fila_firmada_enviaria_y_sigue_sin_publicar(self):
        rc = self.correr_main("dia", "2026-12-20", "--suponer-valvula", "on", si=si_firmado(self.rend))
        self.assertEqual(rc, 0)
        for x in self.entradas().values():
            if x["formato"] in ("boleta", "historia_punto"):
                continue
            self.assertEqual(x["decision"], "enviaria", x.get("razon"))
            self.assertTrue(all(v.startswith("publicar.yml slug=ha-") and v.endswith("modo=publicar seco=false") for v in x["linea"].values()))
            self.assertTrue(x["sale"][-1].startswith("yt_"))  # Instagram first: the Short carries its own publishAt
        self.assertEqual(sorted(os.listdir(COLA_T)), self.cola_antes)

    def test_una_plantilla_cambiada_espera_a_n(self):
        rc = self.correr_main("dia", "2026-12-20", "--suponer-valvula", "on", si=si_firmado(self.rend, version="0123456789ab"))
        self.assertEqual(rc, 0)
        for x in self.entradas().values():
            if x["formato"] in ("boleta", "historia_punto"):
                continue
            self.assertEqual(x["resultado"], "retenido")
            self.assertIn("template changed", x["razon"])

    def test_la_valvula_cerrada_retiene(self):
        rc = self.correr_main("despertar", "--objetivo", z(self.t["cierre_1v1"]), "--suponer-valvula", "off", si=si_firmado(self.rend))
        self.assertEqual(rc, 0)
        self.assertIn("valve", self.entradas()["1930-cierre_1v1.json"]["razon"])

    def test_sin_renderer_con_contrato_sale_3(self):
        vacio = tempfile.mkdtemp(dir=TMP)
        with open(os.path.join(vacio, "cierre.py"), "w") as f:
            f.write("MESAS = ['equipo', 'escaner', 'mix', 'libro16']\n")
        self.rend = vacio
        rc = self.correr_main("despertar", "--objetivo", z(self.t["cierre_1v1"]), "--suponer-valvula", "on")
        self.assertEqual(rc, 3)
        x = self.entradas()["1930-cierre_1v1.json"]
        self.assertTrue(x["razon"].startswith("REFUSED: renderer missing"))
        self.assertNotIn("render", x)

    def test_un_tablero_viejo_sale_3(self):
        contienda(self.datos, tablero_min=-52)
        rc = self.correr_main("despertar", "--objetivo", z(self.t["cierre_1v1"]), "--suponer-valvula", "on")
        self.assertEqual(rc, 3)
        self.assertIn("stale", self.entradas()["1930-cierre_1v1.json"]["razon"])

    def test_el_rechazo_del_renderer_sale_3(self):
        escribir_plan(self.rend, {("cierre_1v1", self.t["cierre_1v1"]): {"rechazo": "frozen: piloto/estado.json says congelado"}})
        rc = self.correr_main("despertar", "--objetivo", z(self.t["cierre_1v1"]), "--suponer-valvula", "on")
        self.assertEqual(rc, 3)
        self.assertIn("REFUSED by the renderer: frozen", self.entradas()["1930-cierre_1v1.json"]["razon"])

    def test_un_numero_que_no_cuadra_sale_3(self):
        p = plan_de("cierre_1v1", self.t["cierre_1v1"], self.datos)
        p["numeros"] = [[k, "$995.05" if k == "allocator equity" else v] for k, v in p["numeros"]]
        escribir_plan(self.rend, {("cierre_1v1", self.t["cierre_1v1"]): p})
        rc = self.correr_main("despertar", "--objetivo", z(self.t["cierre_1v1"]), "--suponer-valvula", "on", si=si_firmado(self.rend))
        self.assertEqual(rc, 3)
        x = self.entradas()["1930-cierre_1v1.json"]
        self.assertIn("number check failed", x["razon"])
        self.assertIn("allocator equity", x["razon"])

    def test_la_boleta_cuando_llega(self):
        self.rend = renderers(self.rend, ("boleta",))
        escribir_plan(self.rend, {(f, t): plan_de(f, t, self.datos) for f, t in self.t.items()})
        rc = self.correr_main("despertar", "--objetivo", z(self.t["boleta"]), "--suponer-valvula", "on")
        self.assertEqual(rc, 0)
        x = self.entradas()["2030-boleta.json"]
        self.assertEqual((x["chequeo"], x["resultado"]), ("ok", "retenido"))
        self.assertEqual(sorted(x["salidas"]), ["ig_carrusel", "yt_short"])
        self.assertTrue(x["sintetico"])
        rc = self.correr_main("despertar", "--objetivo", z(self.t["boleta"] + dt.timedelta(days=7)), "--suponer-valvula", "on")
        self.assertEqual(rc, 3)  # no render planned for the 27th: the renderer refuses (no call closed), never back-filled

    def test_en_el_action_lo_viejo_espera_otra_vuelta(self):
        contienda(self.datos, tablero_min=-52)
        a = a_seco(self.datos, self.rend, self.sal)
        rem = R.Remitente(a, CFG, SI, {})
        self.assertEqual(rem.despertar(self.t["cierre_1v1"], ultimo=False), [])
        self.assertEqual(rem.reintentar, ["cierre_1v1"])
        self.assertEqual(self.entradas(), {})  # nothing recorded: the next checkout tries again
        e = rem.despertar(self.t["cierre_1v1"], ultimo=True)
        self.assertEqual(e[0]["resultado"], "rechazado")

    def test_tarde_nunca_se_rellena(self):
        rem = R.Remitente(a_seco(self.datos, self.rend, self.sal), CFG, SI, {})
        e = rem.tarde(self.t["primera_llamada"], 95)
        self.assertEqual(e[0]["resultado"], "rechazado")
        self.assertIn("never back-filled", e[0]["razon"])
        self.assertEqual(rem.tarde(self.t["primera_llamada"], 95), [])  # once


class Compuerta(unittest.TestCase):
    """The live hand-off up to the line, with a test standing file (never N's): one carousel staged with "sintetico", the
    standing row applied, then the line's own gate."""

    def setUp(self):
        from PIL import Image
        self.jpgs = []
        for k in (1, 2):
            j = os.path.join(TMP, f"l{k}.jpg")
            Image.new("RGB", (1080, 1350), (90, 10, 20 + k)).save(j, "JPEG", quality=90)
            self.jpgs.append(j)
        self.t = ny("2026-12-20T20:00").astimezone(UTC)
        self.cuando = self.t - dt.timedelta(minutes=1)
        self.si = {"filas": [{"id": "SY-T", "tipo": "permanente", "formatos": ["semana_1v1"], "palabras": "test words, never N's",
                              "dicho_utc": "2026-12-16T23:00:00Z", "fuente": "prueba_remitente.py",
                              "desde_utc": "2026-12-15T00:00:00Z", "hasta_utc": "2027-01-15T04:59:00Z",
                              "plantillas": {"semana_1v1": {"version": "abc123abc123"}}, "retirada": None}]}
        self.ruta = os.path.join(tempfile.mkdtemp(dir=TMP), "si.json")
        escribir(self.ruta, self.si)

    def armar(self, slug):
        p = R.escenificar(slug, "ig_carrusel", self.jpgs, "semana_1v1", "Week 1.\n\n" + R.PIE_IG + "\n\n" + R.COLA_TEXTO, self.t,
                          "Hallucinated Alpha · Scoreboard", R.iso(self.t - dt.timedelta(minutes=48)), cola=COLA_T)
        self.assertTrue(p["sintetico"])
        self.assertTrue(R.cargar(os.path.join(COLA_T, slug, "pieza.json"))["sintetico"])
        fila, _ = R.permiso("semana_1v1", [self.t], dict(self.si, _ruta=self.ruta))
        orig = registro.ahora
        registro.ahora = lambda: self.cuando
        try:
            e, cita = R.aprobar_permanente(slug, fila, cola=COLA_T, cuando=self.cuando, plantilla="semana.py abc123abc123")
        finally:
            registro.ahora = orig
        self.assertTrue(cita.startswith("permanente SY-T:"))
        self.assertIn("template semana.py abc123abc123", cita)
        return e

    def verificar(self, slug, e, ruta):
        orig = registro.SI_PERMANENTE
        registro.SI_PERMANENTE = ruta
        try:
            return registro.verificar(slug, "carrusel", e["hashes"]["carrusel"], cuando=self.cuando)
        finally:
            registro.SI_PERMANENTE = orig

    def test_la_linea_acepta_la_fila_permanente(self):
        e = self.armar("ha-prueba-semana")
        ok, r = self.verificar("ha-prueba-semana", e, self.ruta)
        self.assertTrue(ok, r)
        self.assertEqual((r["via"], r["aprobado_por"]), ("permanente", "permanente"))
        self.assertFalse(registro.es_mesa(r))
        orig_a, orig_si = registro.ahora, registro.SI_PERMANENTE
        registro.ahora, registro.SI_PERMANENTE = (lambda: self.cuando), self.ruta
        try:
            razon, _ = publicar.compuerta_real("ha-prueba-semana", "carrusel", COLA_T)
        finally:
            registro.ahora, registro.SI_PERMANENTE = orig_a, orig_si
        self.assertIsNone(razon)

    def test_con_las_filas_de_n_la_linea_se_niega(self):
        e = self.armar("ha-prueba-semana-n")
        ok, r = self.verificar("ha-prueba-semana-n", e, R.SI)
        self.assertFalse(ok)
        self.assertIn("SY-T", r)

    def test_fila_retirada_se_niega(self):
        e = self.armar("ha-prueba-retirada")
        si = json.loads(json.dumps(self.si))
        si["filas"][0]["retirada"] = "test: off"
        ruta = os.path.join(tempfile.mkdtemp(dir=TMP), "si.json")
        escribir(ruta, si)
        ok, r = self.verificar("ha-prueba-retirada", e, ruta)
        self.assertFalse(ok)
        self.assertIn("retiró", r)


class Disparos(unittest.TestCase):
    """The push trigger: the tick files Claude pushes to main, the check the Action runs on them, and the misses."""

    def raiz(self):
        return tempfile.mkdtemp(dir=TMP)

    def escribir_marca(self, raiz, t, formato, intento=1):
        return R.escribir_tick(R.ruta_tick(t, formato, os.path.join(raiz, R.TICKS_REL)), R.tick_marca(t, formato, CFG, intento))

    def escribir_pieza(self, raiz, slug, donde, cuando, hasta_min=60, intento=1):
        return R.escribir_tick(R.ruta_tick(cuando, R.nombre_pieza(slug, donde), os.path.join(raiz, R.TICKS_REL)),
                               R.tick_pieza(slug, donde, cuando, hasta_min, intento))

    def test_el_escritor_es_determinista(self):
        raiz = self.raiz()
        r1 = self.escribir_marca(raiz, ny("2026-12-17T08:30"), "primera_llamada")
        with open(r1, "rb") as f:
            b1 = f.read()
        r2 = self.escribir_marca(raiz, ny("2026-12-17T08:30"), "primera_llamada")
        with open(r2, "rb") as f:
            self.assertEqual(f.read(), b1)  # a second pusher has nothing to commit
        self.assertEqual(os.path.relpath(r1, raiz), "earn/naos/cola/disparos/2026-12-17/0830-primera_llamada.json")
        self.assertEqual(json.loads(b1), {"tipo": "marca", "formato": "primera_llamada", "marca_utc": "2026-12-17T13:30:00Z",
                                          "desde_utc": "2026-12-17T13:30:00Z", "hasta_utc": "2026-12-17T14:30:00Z"})
        r3 = self.escribir_pieza(raiz, "ha-cold-open", "instagram", utc("2026-12-15T17:00:00"))
        self.assertEqual(os.path.relpath(r3, raiz), "earn/naos/cola/disparos/2026-12-15/1200-ha-cold-open-instagram.json")

    def test_un_tick_de_franja_y_su_ventana(self):
        raiz = self.raiz()
        rutas = {}
        for h, fm in R.slots(dt.date(2026, 12, 20), CFG):
            rutas[fm] = self.escribir_marca(raiz, R.en_ny(dt.date(2026, 12, 20), h), fm)
        item, falla = R.leer_tick(rutas["primera_llamada"], CFG, utc("2026-12-20T12:40:00"), raiz)  # 07:40 New York
        self.assertEqual(falla, "")
        self.assertEqual(item, {"tipo": "marca", "formato": "primera_llamada", "marca_utc": "2026-12-20T13:30:00Z",
                                "clave": "2026-12-20-0830-primera_llamada", "disparo_utc": "2026-12-20T13:18:00Z",
                                "hasta_utc": "2026-12-20T14:30:00Z", "intento": 1,
                                "ruta": "earn/naos/cola/disparos/2026-12-20/0830-primera_llamada.json"})
        item, falla = R.leer_tick(rutas["primera_llamada"], CFG, utc("2026-12-20T14:10:00"), raiz)  # 40 minutes late: still
        self.assertEqual(falla, "")
        _, falla = R.leer_tick(rutas["primera_llamada"], CFG, utc("2026-12-20T14:31:00"), raiz)
        self.assertIn("too late", falla)
        _, falla = R.leer_tick(rutas["cierre_1v1"], CFG, utc("2026-12-20T12:40:00"), raiz)  # the close, pushed at 07:40
        self.assertIn("too early", falla)
        item, falla = R.leer_tick(rutas["boleta"], CFG, utc("2026-12-21T00:00:00"), raiz)  # Sunday 19:00 New York
        self.assertEqual((falla, item["clave"], item["disparo_utc"]), ("", "2026-12-20-2030-boleta", "2026-12-21T01:18:00Z"))

    def test_ticks_que_se_niegan(self):
        raiz = self.raiz()
        ahora = utc("2026-12-17T12:40:00")
        bueno = self.escribir_marca(raiz, ny("2026-12-17T08:30"), "primera_llamada")
        with open(bueno, encoding="utf-8") as f:
            x = json.load(f)
        carpeta = os.path.dirname(bueno)

        def niega(nombre, contenido, crudo=None, donde=carpeta):
            ruta = os.path.join(donde, nombre)
            os.makedirs(donde, exist_ok=True)
            with open(ruta, "w", encoding="utf-8") as f:
                f.write(crudo if crudo is not None else json.dumps(contenido, sort_keys=True, indent=1) + "\n")
            item, falla = R.leer_tick(ruta, CFG, ahora, raiz)
            self.assertIsNone(item, nombre)
            return falla

        self.assertIn("not the tick", niega("0830-primera_llamada.json", dict(x, hasta_utc="2026-12-17T18:30:00Z")))
        self.assertIn("not the tick", niega("0830-primera_llamada.json", x, crudo=json.dumps(x)))  # not the writer's bytes
        self.assertIn("not the tick", niega("0830-primera_llamada.json", dict(x, intento=1)))  # a first try has no key
        self.assertIn("intento", niega("0830-primera_llamada.json", dict(x, intento=True)))
        self.assertIn("intento", niega("0830-primera_llamada.json", dict(x, intento=10)))
        self.assertIn("misnamed", niega("0831-primera_llamada.json", x))
        self.assertIn("misnamed", niega("0830-primera_llamada.json", x, donde=os.path.join(raiz, R.TICKS_REL, "2026-12-18")))
        no_franja = R.tick_marca(ny("2026-12-17T09:00"), "primera_llamada", CFG)
        self.assertIn("no v2 slot", niega("0900-primera_llamada.json", no_franja))
        self.assertIn("no v2 slot", niega("1930-cierre_1v1.json", R.tick_marca(ny("2026-12-14T19:30"), "cierre_1v1", CFG),
                                          donde=os.path.join(raiz, R.TICKS_REL, "2026-12-14")))
        self.assertIn("tipo", niega("0830-otro.json", dict(x, tipo="otro")))
        self.assertIn("not under", niega("0830-primera_llamada.json", x, donde=os.path.join(raiz, "earn", "naos", "cola", "otros")))
        self.assertIn("unreadable", niega("0830-roto.json", None, crudo="{no"))
        pieza = R.tick_pieza("ha-cold-open", "instagram", utc("2026-12-17T17:00:00"))
        self.assertIn("a piece tick", niega("1200-HA-instagram.json", dict(pieza, slug="HA")))
        self.assertIn("a piece tick", niega("1200-ha-cold-open-instagram.json", dict(pieza, canal="naos")))
        self.assertIn("a piece tick", niega("1200-ha-cold-open-instagram.json", dict(pieza, extra=1)))
        self.assertIn("a piece tick", niega("1200-ha-cold-open-youtube-instagram.json", dict(pieza, donde="youtube,instagram")))
        self.assertIn("a piece tick", niega("1200-ha-cold-open-facebook-instagram.json", dict(pieza, donde="facebook,instagram")))
        self.assertIn("no later than", niega("1200-ha-cold-open-instagram.json", dict(pieza, hasta_utc="2026-12-17T21:01:00Z")))
        self.assertIn("not the tick", niega("1200-ha-cold-open-instagram.json", dict(pieza, desde_utc="2026-12-17T16:00:00Z")))

    def test_las_piezas_de_la_sala(self):
        self.assertEqual(R.donde_de("facebook, instagram"), "instagram,facebook")  # one run: Facebook after Instagram
        self.assertEqual(R.donde_de("youtube"), "youtube")
        for malo in ("youtube,instagram", "instagram,instagram", "tiktok", "", None):
            self.assertIsNone(R.donde_de(malo), malo)
        raiz = self.raiz()
        cuando = ny("2026-12-15T12:00")  # the cold open, in the 10 AM batch (plan v2.1)
        ig = self.escribir_pieza(raiz, "ha-cold-open", "instagram,facebook", cuando)
        yt = self.escribir_pieza(raiz, "ha-cold-open", "youtube", cuando)
        a_las_1030 = utc("2026-12-15T15:30:00")
        item, falla = R.leer_tick(ig, CFG, a_las_1030, raiz)
        self.assertEqual(falla, "")
        self.assertEqual((item["clave"], item["disparo_utc"], item["hasta_utc"], item["donde"]),
                         ("2026-12-15-1200-ha-cold-open-instagram-facebook", "2026-12-15T16:58:00Z", "2026-12-15T18:00:00Z",
                          "instagram,facebook"))
        item, falla = R.leer_tick(yt, CFG, a_las_1030, raiz)  # YouTube goes when it lands: the upload carries publishAt
        self.assertEqual(falla, "")
        self.assertLess(R.de_iso(item["disparo_utc"]), a_las_1030)
        self.assertEqual(item["hasta_utc"], "2026-12-15T16:40:00Z")  # 20 minutes before (the line needs 15)
        _, falla = R.leer_tick(yt, CFG, utc("2026-12-15T16:45:00"), raiz)
        self.assertIn("too late", falla)
        tarde = self.escribir_pieza(raiz, "ha-room-4pm", "instagram", ny("2026-12-15T16:00"))
        _, falla = R.leer_tick(tarde, CFG, a_las_1030, raiz)  # 5 h 28 min to wait: pushed later, nearer its time
        self.assertIn("too early", falla)
        item, falla = R.leer_tick(tarde, CFG, utc("2026-12-15T19:40:00"), raiz)
        self.assertEqual((falla, item["disparo_utc"]), ("", "2026-12-15T20:58:00Z"))

    def test_un_segundo_intento(self):
        raiz = self.raiz()
        uno = self.escribir_marca(raiz, ny("2026-12-17T19:30"), "cierre_1v1")
        with open(uno, encoding="utf-8") as f:
            antes = f.read()
        dos = self.escribir_marca(raiz, ny("2026-12-17T19:30"), "cierre_1v1", intento=2)
        self.assertEqual(uno, dos)  # the same file, modified: the push runs it again
        with open(dos, encoding="utf-8") as f:
            self.assertNotEqual(f.read(), antes)
        item, falla = R.leer_tick(dos, CFG, utc("2026-12-18T00:40:00"), raiz)
        self.assertEqual((falla, item["intento"], item["clave"]), ("", 2, "2026-12-17-1930-cierre_1v1"))

    def correr(self, *argv):
        import contextlib, io
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = R.main(list(argv))
        return rc, out.getvalue(), err.getvalue()

    def test_la_orden_ticks_del_action(self):
        raiz = self.raiz()
        ahora = dt.datetime.now(UTC).replace(second=0, microsecond=0)
        rc, out, _ = self.correr("pieza", "--slug", "ha-prueba", "--donde", "instagram", "--cuando", z(ahora + dt.timedelta(minutes=30)),
                                 "--raiz", raiz)
        self.assertEqual(rc, 0)
        bueno = os.path.relpath(out.strip(), raiz)
        malo = os.path.join(R.TICKS_REL, "2026-12-14", "1930-cierre_1v1.json")
        escribir(os.path.join(raiz, malo), R.tick_marca(ny("2026-12-14T19:30"), "cierre_1v1", CFG))
        lista = os.path.join(raiz, "lista.txt")
        with open(lista, "w", encoding="utf-8") as f:
            f.write(bueno + "\n" + malo + "\n")
        rc, out, err = self.correr("ticks", "--lista", lista, "--raiz", raiz)
        self.assertEqual(rc, 0)
        lineas = dict(l.split("=", 1) for l in out.strip().splitlines())
        self.assertEqual(sorted(lineas), ["malos", "marcas", "ticks"])  # GITHUB_OUTPUT lines, one value each
        ticks = json.loads(lineas["ticks"])
        self.assertEqual([(t["tipo"], t["slug"], t["donde"]) for t in ticks], [("pieza", "ha-prueba", "instagram")])
        self.assertEqual((lineas["marcas"], lineas["malos"]), ("[]", "1"))
        self.assertIn("::error::tick refused", err)
        rc, out, _ = self.correr("ticks", "--objetivo", "2026-12-17T13:30:00Z")
        lineas = dict(l.split("=", 1) for l in out.strip().splitlines())
        self.assertEqual([m["clave"] for m in json.loads(lineas["marcas"])], ["2026-12-17-0830-primera_llamada"])
        self.assertEqual((lineas["ticks"], lineas["malos"]), ("[]", "0"))
        rc, out, _ = self.correr("ticks", "--objetivo", "2026-12-17T14:00:00Z")
        self.assertEqual(dict(l.split("=", 1) for l in out.strip().splitlines())["malos"], "1")
        rc, out, _ = self.correr("pieza", "--slug", "ha-prueba", "--donde", "youtube,instagram", "--cuando", "12:00", "--raiz", raiz)
        self.assertEqual(rc, 2)

    def test_disparos_escribe_las_franjas_de_un_dia(self):
        raiz = self.raiz()
        rc, out, _ = self.correr("disparos", "2026-12-20", "--raiz", raiz, "--desde", "19:30")
        self.assertEqual(rc, 0)
        self.assertEqual([os.path.basename(l) for l in out.split()],
                         ["1930-cierre_1v1.json", "2000-semana_1v1.json", "2030-boleta.json"])
        rc, out, _ = self.correr("disparos", "2026-12-14", "--raiz", raiz)  # the switch-over: no v2 slot, no tick
        self.assertEqual((rc, out), (0, ""))

    def test_lo_que_falto(self):
        c = os.path.join(tempfile.mkdtemp(dir=TMP), "cola")
        escribir(os.path.join(c, "2026-12-17", "0830-primera_llamada.json"), {})
        for k in ("0850", "1640"):  # the Story checkpoints ran
            escribir(os.path.join(c, "2026-12-17", f"{k}-historia_punto.json"), {})
        self.assertEqual(R.faltan(dt.date(2026, 12, 17), CFG, c, utc("2026-12-18T01:00:00")), [])  # the close's window is open
        self.assertEqual(R.faltan(dt.date(2026, 12, 17), CFG, c, utc("2026-12-18T01:31:00")), [(ny("2026-12-17T19:30"), "cierre_1v1")])
        self.assertEqual(R.faltan(dt.date(2026, 12, 18), CFG, c, utc("2026-12-18T14:31:00")), [(ny("2026-12-18T08:30"), "primera_llamada")])

    def test_esperar_tiene_tope(self):
        ahora = dt.datetime.now(UTC)
        rc, out, _ = self.correr("esperar", "--objetivo", z(ahora + dt.timedelta(minutes=R.ESPERA_SLOT_MAX_MIN + 30)))
        self.assertEqual(rc, 1)
        self.assertIn("at most", out)
        rc, _, _ = self.correr("esperar", "--objetivo", z(ahora - dt.timedelta(minutes=5)))
        self.assertEqual(rc, 0)


class GhFalso:
    """A fake gh: dispatches become runs titled like publicar.yml's and marcas.yml's run-name; each run ends as planned."""

    def __init__(self, finales=None, ocupada=0, falla_despacho=0):
        self.finales = list(finales or [])  # per dispatched run: {"conclusion": ..., "jobs": [...]}
        self.ocupada, self.falla_despacho = ocupada, falla_despacho
        self.runs, self.despachos, self.llamadas = [], [], []
        self.reloj = utc("2026-12-21T00:37:00")

    def __call__(self, argv, **k):
        self.llamadas.append(argv)
        r = lambda out="", rc=0: types.SimpleNamespace(returncode=rc, stdout=out, stderr="" if rc == 0 else "HTTP 500")
        if argv[1:3] == ["workflow", "run"]:
            if self.falla_despacho:
                self.falla_despacho -= 1
                return r(rc=1)
            campos = dict(argv[i + 1].split("=", 1) for i, x in enumerate(argv) if x == "-f")
            self.despachos.append((argv[3], campos))
            n = 900 + len(self.runs)
            titulo = (f"publicar deedee publicar {campos['slug']} " if argv[3] == "publicar.yml" else f"marcas {campos['marca']}")
            self.runs.append({"databaseId": n, "createdAt": z(self.reloj), "displayTitle": titulo, "status": "completed"})
            return r()
        if argv[1:3] == ["run", "list"]:
            if "status" in argv[-1].split(",") and argv[-1] == "status":
                if self.ocupada:
                    self.ocupada -= 1
                    return r(json.dumps([{"status": "in_progress"}]))
                return r(json.dumps([{"status": "completed"}]))
            return r(json.dumps(list(reversed(self.runs)) + [{"databaseId": 1, "createdAt": "2026-12-20T00:00:00Z",
                                                              "displayTitle": "publicar deedee publicar ha-otra-pieza "}]))
        if argv[1:3] == ["run", "watch"]:
            return r()
        if argv[1:3] == ["run", "view"]:
            n = int(argv[3])
            fin = self.finales[n - 900] if n - 900 < len(self.finales) else {"conclusion": "success", "jobs": [{"steps": [1]}]}
            return r(json.dumps(dict(fin, url=f"https://github.com/o/r/actions/runs/{n}", status="completed")))
        raise AssertionError(argv)


class Linea(unittest.TestCase):
    """The slot's pieces are staged and committed by the Action, never posted from the sender's job: publicar.yml posts each,
    reading the valve, N's rows and main at its minute. One run at a time, Instagram first, again if replaced, never late."""

    def setUp(self):
        self.dormidas = []
        self.dormir = self.dormidas.append

    def test_en_vivo_se_escenifica_y_nada_sale_de_aqui(self):
        if not FFMPEG:
            self.skipTest("ffmpeg")
        datos = contienda(tempfile.mkdtemp(dir=TMP))
        rend = renderers(tempfile.mkdtemp(dir=TMP))
        sal = tempfile.mkdtemp(dir=TMP)
        t = Chequeo.T["cierre_1v1"]
        escribir_plan(rend, {("cierre_1v1", t): plan_de("cierre_1v1", t, datos)})
        cola, cola_marcas, libro = COLA_T, os.path.join(TMP, "marcas-vivo"), os.path.join(TMP, "libro-vivo.csv")  # the line's test cola
        orig = R.COLA, R.COLA_MARCAS, R.LIBRO
        R.COLA, R.COLA_MARCAS, R.LIBRO = cola, cola_marcas, libro
        corridas = []

        def correr(argv, **k):
            corridas.append(list(argv))
            return subprocess.run(argv, **k)
        try:
            a = types.SimpleNamespace(datos=datos, renderers=rend, salida=sal, suponer_valvula=None, de_verdad=True)
            rem = R.Remitente(a, CFG, si_firmado(rend), {"PUBLICAR_DEEDEE": "on"}, correr=correr, ahora=lambda: t.astimezone(UTC))
            e = rem.despertar(t, ultimo=True)[0]
        finally:
            R.COLA, R.COLA_MARCAS, R.LIBRO = orig
        self.assertEqual((e["decision"], e["resultado"]), ("enviar", "enviar"), e.get("razon") or e.get("envios"))
        self.assertFalse([x for x in corridas if any("publicar" in str(p) for p in x)])  # the line never runs from here
        self.assertEqual([(d["salida"], d["donde"]) for d in e["despacho"]], [("ig_reel", "instagram"), ("yt_short", "youtube")])
        self.assertEqual([d["cuando"] for d in e["despacho"]], [z(t + dt.timedelta(minutes=2)), z(t + R.MARGEN_YT)])
        for d in e["despacho"]:
            self.assertTrue(R.cargar(os.path.join(cola, d["slug"], "pieza.json"))["sintetico"])
            self.assertEqual(R.cargar(os.path.join(cola, d["slug"], "estado.json"))["aprobacion"], "permanente")
            self.assertTrue(os.path.isfile(os.path.join(cola, d["slug"], "video.mp4")))
        filas = [f for f in registro.leer() if f["slug"] in {d["slug"] for d in e["despacho"]}]
        self.assertEqual(sorted(f["canal"] for f in filas), ["reel", "short"])
        self.assertTrue(all(f["via"] == "permanente" and f["cita"].startswith("permanente SY-T:") for f in filas))
        guardada = R.cargar(os.path.join(cola_marcas, "2026-12-20", "1930-cierre_1v1.json"))
        self.assertEqual(guardada["despacho"], e["despacho"])
        reel = R.cargar(os.path.join(cola, e["despacho"][0]["slug"], "pieza.json"))
        self.assertTrue(reel["caption"].startswith(reel["titulo"]))  # aprobar: a Reel's caption carries its Short's title
        orig_a, orig_si = registro.ahora, registro.SI_PERMANENTE  # what publicar.yml will check on main at its minute
        registro.ahora, registro.SI_PERMANENTE = (lambda: t.astimezone(UTC) + dt.timedelta(minutes=2)), rem.si["_ruta"]
        try:
            for d, canal in zip(e["despacho"], ("reel", "short")):
                est = R.cargar(os.path.join(cola, d["slug"], "estado.json"))
                ok, r = registro.verificar(d["slug"], canal, est["hashes"][canal], cuando=t.astimezone(UTC) + dt.timedelta(minutes=2))
                self.assertTrue(ok, r)
                self.assertIsNone(publicar.compuerta_real(d["slug"], canal, cola)[0])
            si = json.loads(json.dumps({k: v for k, v in rem.si.items() if k != "_ruta"}))
            si["filas"][0]["retirada"] = "test: N withdrew it after the staging"
            escribir(rem.si["_ruta"], si)
            ok, r = registro.verificar(e["despacho"][0]["slug"], "reel", R.cargar(os.path.join(cola, e["despacho"][0]["slug"],
                                       "estado.json"))["hashes"]["reel"], cuando=t.astimezone(UTC) + dt.timedelta(minutes=2))
            self.assertFalse(ok)  # the line reads N's rows when it runs: a row withdrawn after the staging stops the post
        finally:
            registro.ahora, registro.SI_PERMANENTE = orig_a, orig_si

    def entrada(self, despacho, t=None):
        t = t or ny("2026-12-20T19:30")
        cola_marcas = tempfile.mkdtemp(dir=TMP)
        ruta = os.path.join(cola_marcas, "2026-12-20", "1930-cierre_1v1.json")
        escribir(ruta, {"formato": "cierre_1v1", "decision": "enviar", "resultado": "enviar", "despacho": despacho})
        return t, cola_marcas, ruta

    def despacho(self, t, yt_min=30):
        return [{"slug": "ha-20261220-1930-cierre-1v1-ig-reel", "salida": "ig_reel", "donde": "instagram", "cuando": z(t + dt.timedelta(minutes=8))},
                {"slug": "ha-20261220-1930-cierre-1v1-yt-short", "salida": "yt_short", "donde": "youtube", "cuando": z(t + dt.timedelta(minutes=6 + yt_min))}]

    def test_la_linea_de_a_una_e_instagram_primero(self):
        t = ny("2026-12-20T19:30")
        _, cola_marcas, ruta = self.entrada(self.despacho(t), t)
        gh = GhFalso()
        rc = R.linea(t, cola_marcas, CFG, gh=gh, dormir=self.dormir, reloj=lambda: gh.reloj, repo="o/r")
        self.assertEqual(rc, 0)
        self.assertEqual([c["slug"] for _, c in gh.despachos], ["ha-20261220-1930-cierre-1v1-ig-reel", "ha-20261220-1930-cierre-1v1-yt-short"])
        ig = gh.despachos[0][1]
        self.assertEqual((gh.despachos[0][0], ig["canal"], ig["donde"], ig["modo"], ig["seco"], ig["cuando"]),
                         ("publicar.yml", "deedee", "instagram", "publicar", "false", z(t + dt.timedelta(minutes=8))))
        self.assertEqual(gh.despachos[1][1]["donde"], "youtube")
        e = R.cargar(ruta)
        self.assertEqual({k: v["conclusion"] for k, v in e["linea_resultado"].items()},
                         {"ha-20261220-1930-cierre-1v1-ig-reel": "success", "ha-20261220-1930-cierre-1v1-yt-short": "success"})
        self.assertEqual(e["resultado"], "enviar")
        self.assertEqual(R.linea(t, cola_marcas, CFG, gh=gh, dormir=self.dormir, reloj=lambda: gh.reloj, repo="o/r"), 0)
        self.assertEqual(len(gh.despachos), 2)  # a second call dispatches nothing again

    def test_un_run_reemplazado_se_despacha_otra_vez(self):
        gh = GhFalso(finales=[{"conclusion": "cancelled", "jobs": []}])
        r = R.despachar("publicar.yml", [("slug", "ha-x")], "ha-x", utc("2026-12-21T01:30:00"), gh=gh, dormir=self.dormir,
                        reloj=lambda: gh.reloj, repo="o/r", esperar_libre=True)
        self.assertEqual((r["conclusion"], r["run"], r["despachos"]), ("success", 901, 2))
        gh = GhFalso(finales=[{"conclusion": "cancelled", "jobs": [{"steps": [{"name": "Inputs"}]}]}])  # cancelled by hand once it ran
        r = R.despachar("publicar.yml", [("slug", "ha-x")], "ha-x", utc("2026-12-21T01:30:00"), gh=gh, dormir=self.dormir,
                        reloj=lambda: gh.reloj, repo="o/r", esperar_libre=True)
        self.assertEqual((r["conclusion"], r["despachos"]), ("cancelled", 1))

    def test_espera_que_la_linea_este_libre(self):
        gh = GhFalso(ocupada=2)
        r = R.despachar("publicar.yml", [("slug", "ha-x")], "ha-x", utc("2026-12-21T01:30:00"), gh=gh, dormir=self.dormir,
                        reloj=lambda: gh.reloj, repo="o/r", esperar_libre=True)
        self.assertEqual(r["conclusion"], "success")
        self.assertEqual(self.dormidas[:2], [15, 15])
        primero = [i for i, x in enumerate(gh.llamadas) if x[1:3] == ["workflow", "run"]][0]
        self.assertEqual(sum(1 for x in gh.llamadas[:primero] if x[-1] == "status"), 3)

    def test_nada_despues_de_su_ventana(self):
        gh = GhFalso()
        r = R.despachar("publicar.yml", [("slug", "ha-x")], "ha-x", utc("2026-12-21T00:30:00"), gh=gh, dormir=self.dormir,
                        reloj=lambda: gh.reloj, repo="o/r", esperar_libre=True)
        self.assertEqual((r["conclusion"], gh.despachos), ("too late", []))
        t = ny("2026-12-20T19:30")
        _, cola_marcas, ruta = self.entrada(self.despacho(t, yt_min=15), t)  # the Short's publishAt 21 minutes out: too near
        gh = GhFalso()
        self.assertEqual(R.linea(t, cola_marcas, CFG, gh=gh, dormir=self.dormir, reloj=lambda: gh.reloj, repo="o/r"), 1)
        self.assertEqual([c["donde"] for _, c in gh.despachos], ["instagram"])
        e = R.cargar(ruta)
        self.assertEqual((e["resultado"], e["linea_resultado"]["ha-20261220-1930-cierre-1v1-yt-short"]["conclusion"]), ("error", "too late"))

    def test_un_despacho_que_falla_se_intenta_otra_vez(self):
        gh = GhFalso(falla_despacho=2)
        r = R.despachar("marcas.yml", [("marca", "2026-12-21T00:30:00Z")], "2026-12-21T00:30:00Z", utc("2026-12-21T01:30:00"),
                        gh=gh, dormir=self.dormir, reloj=lambda: gh.reloj, repo="o/r")
        self.assertEqual((r["conclusion"], r["run"]), ("success", 900))
        self.assertEqual(gh.despachos, [("marcas.yml", {"marca": "2026-12-21T00:30:00Z"})])

    def test_la_orden_despachar_del_action(self):
        vistos = []
        orig = R.despachar
        R.despachar = lambda *a, **k: (vistos.append((a, k)), {"conclusion": "success", "run": 7, "url": "u", "despachos": 1})[1]
        try:
            marca = {"tipo": "marca", "formato": "cierre_1v1", "marca_utc": "2026-12-21T00:30:00Z", "hasta_utc": "2026-12-21T01:30:00Z"}
            self.assertEqual(R.main(["despachar", "--tick", json.dumps(marca)]), 0)
            pieza = {"tipo": "pieza", "slug": "ha-cold-open", "donde": "instagram,facebook", "cuando": "2099-01-01T17:00:00Z",
                     "hasta_utc": "2099-01-01T18:00:00Z"}
            self.assertEqual(R.main(["despachar", "--tick", json.dumps(pieza)]), 0)
            self.assertEqual(R.main(["despachar", "--tick", json.dumps(dict(pieza, slug="../x"))]), 2)
            self.assertEqual(R.main(["despachar", "--tick", json.dumps(dict(marca, marca_utc="2026-12-21T00:31:00Z"))]), 2)
        finally:
            R.despachar = orig
        (a1, k1), (a2, k2) = vistos
        self.assertEqual((a1[0], a1[1], a1[2], k1["esperar_libre"]), ("marcas.yml", [("marca", "2026-12-21T00:30:00Z")], "2026-12-21T00:30:00Z", False))
        self.assertEqual((a2[0], a2[2], k2["esperar_libre"]), ("publicar.yml", "ha-cold-open", True))
        self.assertEqual(dict(a2[1]), {"slug": "ha-cold-open", "canal": "deedee", "donde": "instagram,facebook",
                                       "cuando": "2099-01-01T17:00:00Z", "modo": "publicar", "seco": "false"})
        self.assertLessEqual(a2[3], dt.datetime.now(UTC) + dt.timedelta(minutes=R.LIBRE_MAX_MIN))  # within the job's hours


# ---------- the Story checkpoints (historia_punto, D-677: N, 15-dec-2026 ~17:10Z, "Yes, all 5 kinds") ----------

def ms(s):
    return str(int(utc(s).timestamp() * 1000))


def fill(ord_id, inst, lado, sz, px, cuando):
    return {"ordId": ord_id, "instId": inst, "side": lado, "fillSz": str(sz), "fillPx": str(px), "ts": ms(cuando),
            "fillTime": ms(cuando), "tag": "x"}


def contienda_punto(d, edad_min=38, sin_asignador=False):
    """Demo files for Wed 16 Dec (Day 2): both desks' equity lines and fills. Pilot's newest row before 08:50 New York
    (13:50Z) is edad_min old at the slot. A pre-season row (1,020) must never be the season high; a fill at exactly 13:50Z
    belongs to the 08:50 window, not the 16:40 one; a fill under piloto/seco/ is never read."""
    escribir(os.path.join(d, "1v1", "inicio.json"), {"hora": "2026-12-15T00:11:03Z", "capital": 1000.0,
                                                     "mesas": {"piloto": {"capital": 1000.0}, "asignador": {"capital": 1000.0}},
                                                     "temporada": {"k": 0, "inicio": "2026-12-15T00:00:00Z", "fin": "2027-01-14T00:00:00Z"}})
    reciente = z(utc("2026-12-16T13:50:00") - dt.timedelta(minutes=edad_min))
    escribir(os.path.join(d, "piloto", "equidad.jsonl"), [
        {"hora": "2026-12-14T23:30:00Z", "equity": 1020.0}, {"hora": "2026-12-15T00:07:00Z", "equity": 1000.0},
        {"hora": "2026-12-15T23:12:00Z", "equity": 1004.0}, {"hora": "2026-12-16T08:12:00Z", "equity": 1012.5},
        {"hora": reciente, "equity": 1007.43}, {"hora": "2026-12-16T21:12:00Z", "equity": 1009.9}])
    escribir(os.path.join(d, "asignador", "equidad.jsonl"), [] if sin_asignador else [
        {"hora": "2026-12-15T00:07:00Z", "equity": 1000.0}, {"hora": "2026-12-15T23:12:00Z", "equity": 998.0},
        {"hora": "2026-12-16T13:12:00Z", "equity": 990.02}, {"hora": "2026-12-16T21:12:00Z", "equity": 985.0}])
    escribir(os.path.join(d, "piloto", "fills.jsonl"), [
        fill("p-old", "BTC-USDT-SWAP", "sell", 0.1, 97000, "2026-12-15T22:00:00"),
        fill("p-a", "BTC-USDT-SWAP", "sell", 0.2, 98000, "2026-12-16T02:00:00"),
        fill("p-a", "BTC-USDT-SWAP", "sell", 0.3, 98100, "2026-12-16T02:00:05"),
        fill("p-edge", "XRP-USDT-SWAP", "buy", 10, 0.51234, "2026-12-16T13:50:00"),
        fill("p-c", "SOL-USDT-SWAP", "buy", 1.5, 190.123, "2026-12-16T15:00:00")])
    escribir(os.path.join(d, "piloto", "seco", "fills.jsonl"), [fill("seco-1", "ETH-USDT-SWAP", "buy", 1, 3000, "2026-12-16T03:00:00")])
    escribir(os.path.join(d, "asignador", "fills.jsonl"), [fill("a-d", "ETH-USDT-SWAP", "buy", 1.0, 3000.5, "2026-12-16T05:00:00")])
    return d


def numeros_punto(manana=True):
    """What historias.punto writes for the fixture, figure by figure, computed by hand (labels as historias.py writes them)."""
    if manana:
        return [{"que": "Pilot equity", "valor": "$1,007.43", "fuente": "piloto/equidad.jsonl:5"},
                {"que": "Pilot since the 7 PM ET close", "valor": "+0.34%", "fuente": "against 1004.0000"},
                {"que": "Pilot season high", "valor": "$1,012.50", "fuente": "piloto/equidad.jsonl:4"},
                {"que": "Pilot fall from its season high", "valor": "−0.50%", "fuente": "x"},
                {"que": "Pilot orders filled in the window", "valor": "2", "fuente": "piloto/fills.jsonl"},
                {"que": "Allocator equity", "valor": "$990.02", "fuente": "asignador/equidad.jsonl:3"},
                {"que": "Allocator since the 7 PM ET close", "valor": "−0.80%", "fuente": "against 998.0000"},
                {"que": "Allocator season high", "valor": "$1,000.00", "fuente": "asignador/equidad.jsonl:1"},
                {"que": "Allocator fall from its season high", "valor": "−1.00%", "fuente": "x"},
                {"que": "Allocator orders filled in the window", "valor": "1", "fuente": "asignador/fills.jsonl"},
                {"que": "Pilot sold BTC, average fill price", "valor": "98,060.00", "fuente": "piloto/fills.jsonl:2,3"},
                {"que": "Pilot bought XRP, average fill price", "valor": "0.5123", "fuente": "piloto/fills.jsonl:4"},
                {"que": "Allocator bought ETH, average fill price", "valor": "3,000.50", "fuente": "asignador/fills.jsonl:1"},
                {"que": "the time of the row read", "valor": "8:12 AM", "fuente": "the equity rows above"},
                {"que": "the window starts", "valor": "7:00 PM", "fuente": "the plan's window"}]
    return [{"que": "Pilot equity", "valor": "$1,009.90", "fuente": "x"},
            {"que": "Pilot since the 7 PM ET close", "valor": "+0.59%", "fuente": "x"},
            {"que": "Pilot season high", "valor": "$1,012.50", "fuente": "x"},
            {"que": "Pilot fall from its season high", "valor": "−0.26%", "fuente": "x"},
            {"que": "Pilot orders filled in the window", "valor": "1", "fuente": "x"},
            {"que": "Allocator equity", "valor": "$985.00", "fuente": "x"},
            {"que": "Allocator since the 7 PM ET close", "valor": "−1.30%", "fuente": "x"},
            {"que": "Allocator season high", "valor": "$1,000.00", "fuente": "x"},
            {"que": "Allocator fall from its season high", "valor": "−1.50%", "fuente": "x"},
            {"que": "Allocator orders filled in the window", "valor": "0", "fuente": "x"},
            {"que": "Pilot bought SOL, average fill price", "valor": "190.12", "fuente": "x"},
            {"que": "the time of the row read", "valor": "4:12 PM", "fuente": "x"},
            {"que": "the window starts", "valor": "8:50 AM", "fuente": "x"}]


AVISO_HISTORIA = "DEMO ACCOUNT, SIMULATED DOLLARS. NOT FINANCIAL ADVICE. DYOR."
MANANA, TARDE = ny("2026-12-16T08:50"), ny("2026-12-16T16:40")

RENDERER_PUNTO = """import argparse, json, os, sys
CONTRATO_1V1 = {"formato": "historia_punto", "carpetas": ["earn/content-production-enterprise/atc/lanzamiento/historias"]}
AQUI = os.path.dirname(os.path.abspath(__file__))
ap = argparse.ArgumentParser()
for x in ("--datos", "--ahora", "--salida"):
    ap.add_argument(x)
ap.add_argument("--sin-video", action="store_true")
a = ap.parse_args()
if not a.sin_video:
    sys.exit("a Story checkpoint is an image: the sender must pass --sin-video")
p = json.load(open(os.path.join(AQUI, "plan.json"))).get("historia_punto|" + a.ahora)
if not p:
    print("REFUSED: nothing to show")
    sys.exit(3)
os.makedirs(a.salida, exist_ok=True)
from PIL import Image
Image.new("RGB", tuple(p.get("tam", (1080, 1920))), (90, 10, 20)).save(os.path.join(a.salida, p["id"] + ".jpg"), "JPEG", quality=90)
nj = {k: v for k, v in p.items() if k != "tam"}
json.dump(nj, open(os.path.join(a.salida, p["id"] + ".numeros.json"), "w"), ensure_ascii=False)
print("ok")
"""


def renderer_punto(d):
    with open(os.path.join(d, "historia_punto.py"), "w") as f:
        f.write(RENDERER_PUNTO)
    return d


def plan_punto(t, **cambios):
    p = {"formato": "historia_punto", "id": f"historia-punto-{t.strftime('%Y%m%d-%H%M')}", "aviso_en_cuadro": True,
         "aviso": AVISO_HISTORIA, "numeros": numeros_punto(t.hour < 12), "titulo": "Hallucinated Alpha Story: Checkpoint"}
    p.update(cambios)
    return p


class HistoriaPunto(unittest.TestCase):
    """The Story checkpoint at 08:50 and 16:40 New York: its slots, its dispatcher, its fresh files, its number check, its
    output (one Story image, no caption) and its staging for the line under N's standing row SY-4."""

    def setUp(self):
        self.d = contienda_punto(tempfile.mkdtemp(dir=TMP))
        self.D = R.leer_1v1(self.d)

    def test_las_dos_franjas_y_el_formato(self):
        self.assertEqual(R.debidas(MANANA, CFG), ["historia_punto"])
        self.assertEqual(R.debidas(TARDE, CFG), ["historia_punto"])
        self.assertEqual((R.iso(MANANA), R.iso(TARDE)), ("2026-12-16T13:50:00Z", "2026-12-16T21:40:00Z"))
        self.assertEqual(R.debidas(ny("2026-12-15T08:50"), CFG), [])  # from Wed 16
        self.assertEqual(R.debidas(ny("2027-01-13T16:40"), CFG), ["historia_punto"])
        self.assertEqual(R.debidas(ny("2027-01-14T08:50"), CFG), [])
        f = CFG["formatos"]["historia_punto"]
        self.assertEqual((f["nombre"], f["salidas"], f["renderer"], f["sin_renderer"], f["origen"]),
                         ("Checkpoint Story", ["ig_historia"], "historia_punto.py", "saltar", "codigo"))
        s = [x for x in CFG["slots"] if x["formato"] == "historia_punto"]
        self.assertEqual(sorted((x["hora"], x["dias"], x["desde"], x["hasta"]) for x in s),
                         [("08:50", "todos", "2026-12-16", "2027-01-13"), ("16:40", "todos", "2026-12-16", "2027-01-13")])
        raiz = tempfile.mkdtemp(dir=TMP)  # a pushed tick works too
        ruta = R.escribir_tick(R.ruta_tick(MANANA, "historia_punto", os.path.join(raiz, R.TICKS_REL)),
                               R.tick_marca(MANANA, "historia_punto", CFG))
        item, por_que = R.leer_tick(ruta, CFG, utc("2026-12-16T12:00:00"), raiz)
        self.assertEqual((por_que, item["formato"]), ("", "historia_punto"))

    def test_el_despachador_de_los_puntos(self):
        """historias-punto.yml: a cron 3 hours before each slot (crons ran 26 to 142 min late), a wait to 14 minutes before,
        then marcas.yml with the slot; nothing before Wed 16 or after 13 Jan; never past the slot's window; no secret."""
        import re
        import yaml
        with open(os.path.join(os.path.dirname(FLUJO), "historias-punto.yml"), encoding="utf-8") as f:
            texto = f.read()
        flujo = yaml.safe_load(texto)
        on = flujo.get(True) or flujo.get("on")
        self.assertEqual(sorted(on), ["schedule"])
        crones = [c["cron"] for c in on["schedule"]]
        self.assertEqual(crones, ["50 10 * * *", "40 18 * * *"])
        for c, t in zip(crones, (MANANA, TARDE)):  # each cron 3 hours before its slot's UTC minute
            mm, hh = map(int, c.split()[:2])
            self.assertEqual((t.astimezone(UTC) - dt.timedelta(hours=3)).strftime("%H:%M"), f"{hh:02d}:{mm:02d}")
        self.assertEqual(flujo["permissions"], {"contents": "read"})
        (job,) = flujo["jobs"].values()
        self.assertEqual(job["permissions"], {"actions": "write", "contents": "read"})
        self.assertEqual(re.findall(r"secrets\.(\w+)", texto), [])
        corre = "\n".join(st.get("run", "") for st in job["steps"])
        self.assertNotIn("publicar.yml", corre)  # it dispatches the sender, never the line itself
        for st in job["steps"]:
            self.assertNotIn("${{", st.get("run", ""), st.get("name"))  # values reach the shell only through env
        self.assertIn('gh workflow run marcas.yml -R "$GITHUB_REPOSITORY" --ref main -f marca="$MARCA"', corre)
        for x in ('"50 10 * * *") hhmm=13:50', '"40 18 * * *") hhmm=21:40', "2026-12-16", "2027-01-13", "14 * 60", "45 * 60"):
            self.assertIn(x, corre)
        self.assertGreaterEqual(job["timeout-minutes"], 200)
        self.assertLessEqual(job["timeout-minutes"], 355)
        self.assertIs(job["concurrency"]["cancel-in-progress"], False)

    def test_frescura(self):
        self.assertEqual(R.frescura("historia_punto", MANANA, self.D, CFG), ("", False))
        self.assertEqual(R.frescura("historia_punto", TARDE, self.D, CFG), ("", False))
        d = contienda_punto(tempfile.mkdtemp(dir=TMP), edad_min=98)  # Pilot's newest row 98 min before 08:50
        m, puede = R.frescura("historia_punto", MANANA, R.leer_1v1(d), CFG)
        self.assertIn("stale", m)
        self.assertIn("Pilot", m)
        self.assertTrue(puede)  # a later checkout may hold the next row
        d = contienda_punto(tempfile.mkdtemp(dir=TMP), edad_min=90)  # 90 min exactly is still fresh
        self.assertEqual(R.frescura("historia_punto", MANANA, R.leer_1v1(d), CFG), ("", False))
        d = contienda_punto(tempfile.mkdtemp(dir=TMP), sin_asignador=True)
        self.assertIn("Allocator", R.frescura("historia_punto", MANANA, R.leer_1v1(d), CFG)[0])

    def test_lee_los_fills_nunca_seco(self):
        self.assertEqual(sorted({x["ordId"] for x in self.D["fills"]["piloto"]}), ["p-a", "p-c", "p-edge", "p-old"])
        self.assertEqual([x["ordId"] for x in self.D["fills"]["asignador"]], ["a-d"])
        with self.assertRaises(ValueError):
            R.seguro(os.path.join(self.d, "piloto", "seco", "fills.jsonl"))

    def test_los_hechos(self):
        E = R.esperado("historia_punto", MANANA, self.D).E
        for etq, v in (("pilot equity", "$1,007.43"), ("pilot since the 7 pm et close", "+0.34%"), ("pilot season high", "$1,012.50"),
                       ("pilot fall from its season high", "−0.50%"), ("pilot orders filled in the window", "2"),
                       ("allocator equity", "$990.02"), ("allocator since the 7 pm et close", "−0.80%"),
                       ("allocator season high", "$1,000.00"), ("allocator fall from its season high", "−1.00%"),
                       ("allocator orders filled in the window", "1"), ("pilot sold btc, average fill price", "98,060.00"),
                       ("pilot bought xrp, average fill price", "0.5123"), ("allocator bought eth, average fill price", "3,000.50"),
                       ("the time of the row read", "8:12 AM"), ("the window starts", "7:00 PM")):
            self.assertIn(v, E[etq][0], etq)
        E = R.esperado("historia_punto", TARDE, self.D).E  # the 16:40 window starts at 08:50: (13:50Z, 21:40Z]
        self.assertEqual(E["the window starts"][0], {"8:50 AM"})
        self.assertEqual(E["pilot orders filled in the window"][0], {"1"})
        self.assertEqual(E["allocator orders filled in the window"][0], {"0"})
        self.assertNotIn("pilot bought xrp, average fill price", E)  # 13:50:00.000Z is the morning's
        self.assertEqual(E["pilot bought sol, average fill price"][0], {"190.12"})

    def chequeo(self, numeros, t=MANANA, **cambios):
        nj = dict({"aviso_en_cuadro": True, "aviso": AVISO_HISTORIA, "numeros": numeros}, **cambios)
        return R.chequeo("historia_punto", nj, t, self.D, [("title", "Hallucinated Alpha Story: Checkpoint")])

    def test_el_chequeo_pasa_y_falla_con_una_cifra_cambiada(self):
        self.assertEqual(self.chequeo(numeros_punto()), [])
        self.assertEqual(self.chequeo(numeros_punto(False), TARDE), [])
        for etq, malo in (("Pilot equity", "$1,007.44"), ("Allocator since the 7 PM ET close", "−0.79%"),
                          ("Pilot sold BTC, average fill price", "98,050.00"), ("Pilot orders filled in the window", "3"),
                          ("the window starts", "8:50 AM"), ("Pilot season high", "$1,020.00")):
            n = [dict(x, valor=malo) if x["que"] == etq else x for x in numeros_punto()]
            f = self.chequeo(n)
            self.assertEqual(len(f), 1, (etq, f))
            self.assertIn(etq, f[0])

    def test_lo_que_falta_y_lo_que_sobra(self):
        n = [x for x in numeros_punto() if x["que"] != "Allocator equity"]
        self.assertTrue(any("allocator equity" in x and "not drawn" in x for x in self.chequeo(n)))
        n = numeros_punto() + [{"que": "Allocator sold SOL, average fill price", "valor": "191.00", "fuente": "made up"}]
        self.assertTrue(any("Allocator sold SOL" in x for x in self.chequeo(n)))  # a fill the files do not hold fails
        self.assertTrue(self.chequeo(numeros_punto(), aviso_en_cuadro=False))
        self.assertEqual(self.chequeo(numeros_punto(), fixture="x"), [])  # a dry render passes a dry run
        nj = {"aviso_en_cuadro": True, "aviso": AVISO_HISTORIA, "numeros": numeros_punto(), "fixture": "x"}
        self.assertTrue(R.chequeo("historia_punto", nj, MANANA, self.D, [], vivo=True))  # never live

    def test_la_salida_es_una_historia_sin_texto(self):
        from PIL import Image
        c = tempfile.mkdtemp(dir=TMP)
        Image.new("RGB", (1080, 1920), (90, 10, 20)).save(os.path.join(c, "h.jpg"), "JPEG", quality=90)
        self.assertEqual(R.texto_para("ig_historia", {"texto_post": "Day 2 " + R.COLA_TEXTO}), "")
        sal = R.salidas_de(["ig_historia"], c, "h", {"ig_historia": ""}, "Hallucinated Alpha Story: Checkpoint")
        self.assertEqual(sal, {"ig_historia": {"archivos": [os.path.join(c, "h.jpg")], "fallas": []}})  # no "link in bio" on a Story
        Image.new("RGB", (1080, 1350), (90, 10, 20)).save(os.path.join(c, "f.jpg"), "JPEG", quality=90)
        self.assertTrue(R.salidas_de(["ig_historia"], c, "f", {"ig_historia": ""}, "x")["ig_historia"]["fallas"])
        self.assertTrue(R.salidas_de(["ig_historia"], c, "nada", {"ig_historia": ""}, "x")["ig_historia"]["fallas"])
        self.assertEqual(R.sale_de("ig_historia", MANANA), MANANA.astimezone(UTC) + dt.timedelta(minutes=2))
        self.assertEqual(R.donde_de_salida("ig_historia"), "instagram")

    def test_sy4_la_fila_de_n(self):
        f = next(x for x in SI["filas"] if x["id"] == "SY-4")
        self.assertEqual((f["tipo"], f["palabras"], f["dicho_utc"], f["fuente"], f["retirada"]),
                         ("permanente", "Yes, all 5 kinds", "2026-12-15T17:10:00Z", "n-words 2026-12-15 ~17:10Z (HA Stories)", None))
        self.assertEqual(f["formatos"], ["historia_noticia", "historia_agenda", "historia_termino", "historia_punto"])
        for x in ("historias.py", "every check", "fact gate", "number check"):
            self.assertIn(x, f["condicion"])
        self.assertRegex(f["plantillas"]["historia_punto"]["version"], r"^[0-9a-f]{12}$")  # remitente.py plantillas, filled before the PR
        self.assertEqual(f["plantillas"]["historia_punto"]["renderer"], "historia_punto.py")
        fila, _ = R.permiso("historia_punto", [MANANA.astimezone(UTC), MANANA.astimezone(UTC) + R.MARGEN_YT], SI)
        self.assertEqual(fila["id"], "SY-4")
        t = utc("2026-12-17T12:45:00")  # historias.py escenificar --via permanente --fila SY-4 (room Stories, Thu 17 on)
        for fm in ("historia_noticia", "historia_agenda", "historia_termino"):
            self.assertEqual(registro.fila_permanente("SY-4", fm, t, ruta=R.SI)[0]["id"], "SY-4")
        self.assertIsNone(registro.fila_permanente("SY-4", "cierre_1v1", t, ruta=R.SI)[0])
        self.assertIsNone(registro.fila_permanente("SY-4", "historia_punto", utc("2026-12-15T17:00:00"), ruta=R.SI)[0])

    def test_la_plantilla_fuera_de_los_renderers(self):
        """plantilla_fuera: only the named files outside the renderers folder make the template, so a day's plan or a studio
        file in the same folder never moves the version N approved; a name outside the declared folders falls back to them."""
        raiz = tempfile.mkdtemp(dir=TMP)
        rend = os.path.join(raiz, R.RENDERERS_REL)
        h = os.path.join(raiz, "earn/content-production-enterprise/atc/lanzamiento/historias")
        os.makedirs(os.path.join(h, "plan"))
        os.makedirs(rend)
        car = '"earn/content-production-enterprise/atc/lanzamiento/historias"'
        fuera = '"earn/content-production-enterprise/atc/lanzamiento/historias/historias.py"'
        for ruta, texto in ((os.path.join(rend, "historia_punto.py"),
                             f'CONTRATO_1V1 = {{"formato": "historia_punto", "carpetas": [{car}], "plantilla": ["td.py"], '
                             f'"plantilla_fuera": [{fuera}]}}\n'),
                            (os.path.join(rend, "td.py"), "x = 1\n"), (os.path.join(rend, "textos_1v1.json"), "{}"),
                            (os.path.join(h, "historias.py"), "y = 1\n"), (os.path.join(h, "plan", "2026-12-17.json"), "{}")):
            with open(ruta, "w") as f:
                f.write(texto)
        dcl = lambda: R.renderer_de("historia_punto", rend)[:2]
        v = lambda: R.version_plantilla(*dcl(), rend)
        self.assertEqual(sorted(os.path.relpath(x, raiz) for x in R.archivos_plantilla(*dcl(), rend)),
                         ["earn/content-production-enterprise/atc/lanzamiento/historias/historias.py",
                          R.RENDERERS_REL + "/historia_punto.py", R.RENDERERS_REL + "/td.py"])
        v0 = v()
        for ruta in (os.path.join(h, "plan", "2026-12-17.json"), os.path.join(rend, "textos_1v1.json")):
            with open(ruta, "w") as f:
                f.write('{"new": 1}')
            self.assertEqual(v(), v0, ruta)  # the day's plan and other renderers' words are not this template
        for ruta in (os.path.join(h, "historias.py"), os.path.join(rend, "td.py")):
            with open(ruta, "a") as f:
                f.write("# changed\n")
            self.assertNotEqual(v(), v0, ruta)
            v0 = v()
        with open(os.path.join(rend, "historia_punto.py"), "w") as f:  # a name outside its own folders: the whole folders count
            f.write(f'CONTRATO_1V1 = {{"formato": "historia_punto", "carpetas": [{car}], "plantilla": ["td.py"], '
                    f'"plantilla_fuera": ["earn/content-production-enterprise/catalogo/estilo.json"]}}\n')
        self.assertIn("earn/content-production-enterprise/atc/lanzamiento/historias/plan/2026-12-17.json",
                      [os.path.relpath(x, raiz) for x in R.archivos_plantilla(*dcl(), rend)])

    def test_un_punto_seco_entero(self):
        rend = renderer_punto(tempfile.mkdtemp(dir=TMP))
        escribir_plan(rend, {("historia_punto", MANANA): plan_punto(MANANA)})
        si = si_firmado(rend, formatos=("historia_punto",))
        a = a_seco(self.d, rend, tempfile.mkdtemp(dir=TMP))
        e = R.Remitente(a, CFG, si, {}).despertar(MANANA, ultimo=True)[0]
        self.assertEqual((e["chequeo"], e["decision"]), ("ok", "enviaria"), e.get("razon"))
        self.assertEqual(e["sale"], ["ig_historia"])
        self.assertEqual(e["textos"], {"ig_historia": ""})
        self.assertIn("--sin-video", e["render"]["orden"])
        self.assertEqual(e["datos"]["hora"], "2026-12-16T13:12:00Z")  # the newest row read: the time of the figures
        self.assertIn("donde=instagram", e["linea"]["ig_historia"])
        self.assertIn("slug=ha-20261216-0850-historia-punto-ig-historia", e["linea"]["ig_historia"])
        e = R.Remitente(a_seco(self.d, rend, tempfile.mkdtemp(dir=TMP)), CFG, SI, {}).despertar(TARDE, ultimo=True)[0]
        self.assertEqual(e["resultado"], "rechazado")  # no render planned for 16:40: the renderer refuses
        escribir_plan(rend, {("historia_punto", MANANA): plan_punto(MANANA, tam=(1080, 1350))})
        e = R.Remitente(a_seco(self.d, rend, tempfile.mkdtemp(dir=TMP)), CFG, si, {}).despertar(MANANA, ultimo=True)[0]
        self.assertEqual(e["resultado"], "rechazado")  # not a 1080x1920 Story: the platform check refuses it
        self.assertIn("platform check", e["razon"])

    def test_en_vivo_se_escenifica_como_historia(self):
        rend = renderer_punto(tempfile.mkdtemp(dir=TMP))
        escribir_plan(rend, {("historia_punto", MANANA): plan_punto(MANANA)})
        si = si_firmado(rend, formatos=("historia_punto",))
        orig = R.COLA, R.COLA_MARCAS, R.LIBRO
        R.COLA, R.COLA_MARCAS, R.LIBRO = COLA_T, os.path.join(TMP, "marcas-punto"), os.path.join(TMP, "libro-punto.csv")
        try:
            a = types.SimpleNamespace(datos=self.d, renderers=rend, salida=tempfile.mkdtemp(dir=TMP), suponer_valvula=None,
                                      de_verdad=True)
            e = R.Remitente(a, CFG, si, {"PUBLICAR_DEEDEE": "on"}, ahora=lambda: MANANA.astimezone(UTC)).despertar(MANANA, ultimo=True)[0]
        finally:
            R.COLA, R.COLA_MARCAS, R.LIBRO = orig
        self.assertEqual((e["decision"], e["resultado"]), ("enviar", "enviar"), e.get("razon") or e.get("envios"))
        (d,) = e["despacho"]
        self.assertEqual((d["slug"], d["salida"], d["donde"], d["cuando"]),
                         ("ha-20261216-0850-historia-punto-ig-historia", "ig_historia", "instagram", "2026-12-16T13:52:00Z"))
        carpeta = os.path.join(COLA_T, d["slug"])
        p = R.cargar(os.path.join(carpeta, "pieza.json"))
        self.assertEqual((p["canales"], p["archivo"], p["caption"], p["formato_marca"], p["sintetico"]),
                         (["historia"], "historia.jpg", "", "historia_punto", True))
        self.assertTrue(os.path.isfile(os.path.join(carpeta, "historia.jpg")))
        self.assertFalse(os.path.exists(os.path.join(carpeta, "video.mp4")))
        est = R.cargar(os.path.join(carpeta, "estado.json"))
        self.assertEqual(est["aprobacion"], "permanente")
        cuando = MANANA.astimezone(UTC) + dt.timedelta(minutes=2)
        orig_a, orig_si = registro.ahora, registro.SI_PERMANENTE  # what publicar.yml checks at its minute
        registro.ahora, registro.SI_PERMANENTE = (lambda: cuando), si["_ruta"]
        try:
            ok, r = registro.verificar(d["slug"], "historia", est["hashes"]["historia"], cuando=cuando)
            self.assertTrue(ok, r)
            self.assertTrue(r["cita"].startswith("permanente SY-T:"))
            self.assertIsNone(publicar.compuerta_real(d["slug"], "historia", COLA_T)[0])
        finally:
            registro.ahora, registro.SI_PERMANENTE = orig_a, orig_si


if __name__ == "__main__":
    unittest.main()
