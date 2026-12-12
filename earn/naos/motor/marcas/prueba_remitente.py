#!/usr/bin/env python3
"""Dry tests of the mark sender (remitente.py) and of the standing-yes gate (registro.falla_fila_permanente,
publicar.compuerta_real). No network, no git, no renderer: the renderer is a fake and td's formatters are copied here."""
import datetime as dt, json, os, subprocess, sys, tempfile, types, unittest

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


def ny(s):
    return dt.datetime.fromisoformat(s).replace(tzinfo=NY)


MINUS = "−"
TD = types.SimpleNamespace(
    MESAS=[("equipo", "Huddle"), ("escaner", "Shortlist"), ("mix", "Twin Engine"), ("libro16", "Rulebook")],
    usd=lambda x, dec=2: (MINUS if round(x, dec) < 0 else "") + f"${abs(x):,.{dec}f}",
    usd_s=lambda x, dec=2: f"${0:.{dec}f}" if round(x, dec) == 0 else ("+" if x > 0 else MINUS) + f"${abs(round(x, dec)):,.{dec}f}",
    precio=lambda x: f"{x:,.{2 if abs(x) >= 100 else 3 if abs(x) >= 10 else 4 if abs(x) >= 0.1 else 5}f}".replace("-", MINUS),
    leer_json=lambda p: R.cargar(p) if os.path.exists(p) else None,
    fila_marcador=lambda m, sub: next((f for f in m.get("filas", []) if f.get("subdesk") == sub), None))


def datos_falsos(d):
    """A contest folder with a scoreboard and one round with a fill."""
    filas = [{"subdesk": s, "equity": 1000 - i, "equity_inicio": 1000, "sombra_usd": 1.0, "valor_agente_usd": -1.0 - i}
             for i, s in enumerate(R.MESAS)]
    json.dump({"generado": "2026-12-11T13:41:28Z", "filas": filas,
               "cuenta": {"equidad": 5000.0, "cuadre": {"colchon": 1000.0, "suma_libros": 3994.0, "hueco": -2.26}}},
              open(os.path.join(d, "marcador.json"), "w"))
    for s in R.MESAS:
        os.makedirs(os.path.join(d, s), exist_ok=True)
        open(os.path.join(d, s, "diario.jsonl"), "w").close()
    ronda = {"tipo": "round", "modo": "envio", "hora": "2026-12-11T13:41:15Z",
             "fills": [{"instId": "XRP-USDT-SWAP", "fillSz": "0.84", "fillPx": "0.7728", "ts": "1796996478000", "side": "sell"}],
             "aceptadas": [{"instId": "XRP-USDT-SWAP", "accion": "open", "stop": 0.865}]}
    open(os.path.join(d, "equipo", "diario.jsonl"), "w").write(json.dumps(ronda) + "\n")


def tablero_nj(cambia=None, caption="Shortlist has lost the least: $999.00."):
    n = []
    for i, (s, nombre) in enumerate(TD.MESAS):
        n += [[f"{nombre} equity", TD.usd(1000 - i)], [f"{nombre} ghost equity", TD.usd(1001.0)],
              [f"{nombre} agent minus ghost", TD.usd_s(-1.0 - i)]]
    n += [["account", "$5,000.00"], ["buffer", "$1,000.00"], ["books", "$3,994.00"], ["gap", MINUS + "$2.26"]]
    if cambia:
        n = [[a, cambia[1] if a == cambia[0] else b] for a, b in n]
    return {"id": "td-race-board-x", "numeros": n, "captions": [[0, 3, caption]], "seco": None}


class Marcas(unittest.TestCase):
    def test_lunes_19_slots_y_apertura_mensual(self):
        s = R.slots(dt.date(2026, 12, 14), CFG)
        self.assertEqual(len(s), 19)
        self.assertIn("true monthly open", s["00:00"])

    def test_martes_apertura_semanal(self):
        self.assertIn("true weekly open", R.slots(dt.date(2026, 12, 15), CFG)["00:00"])

    def test_fin_de_semana_y_festivos(self):
        self.assertEqual(R.slots(dt.date(2026, 12, 19), CFG), {})
        self.assertEqual(list(R.slots(dt.date(2026, 12, 20), CFG)), ["19:00", "19:30", "20:00", "22:00"])
        self.assertEqual(list(R.slots(dt.date(2026, 12, 25), CFG)), ["01:30"])
        s24 = R.slots(dt.date(2026, 12, 24), CFG)
        self.assertNotIn("16:00", s24)
        self.assertNotIn("20:00", s24)
        self.assertIn("19:00", s24)
        self.assertEqual(list(R.slots(dt.date(2026, 12, 18), CFG))[-1], "16:00")  # Friday: no evening marks

    def test_lo_que_toca(self):
        f = lambda t: [x["formato"] for x in R.debidas(ny(t), CFG)]
        self.assertEqual(f("2026-12-14T19:30"), ["cierre"])
        self.assertEqual(f("2026-12-13T19:30"), [])  # the close starts on Mon 14
        self.assertEqual(f("2026-12-19T19:30"), ["cierre"])  # Saturday: the close, no marks
        self.assertEqual(f("2026-12-20T20:00"), ["semana"])
        self.assertEqual(f("2026-12-14T08:30"), ["resumen"])
        self.assertEqual(f("2026-12-14T09:30"), ["tablero", "sala"])
        self.assertEqual(f("2026-12-14T09:00"), [])


class Llamadas(unittest.TestCase):
    def r(self, hhmm):
        return {"sub": "equipo", "hora": "x" + hhmm, "fill": ny("2026-12-14T" + hhmm).astimezone(UTC)}

    def test_espera_al_slot_dentro_de_60_min(self):
        rs = [self.r("08:34")]
        self.assertEqual(R.llamadas(ny("2026-12-14T09:00"), dt.timedelta(0), rs, set(), CFG), [])
        self.assertEqual(len(R.llamadas(ny("2026-12-14T09:30"), dt.timedelta(0), rs, set(), CFG)), 1)

    def test_sin_slot_cerca_sale_al_despertar(self):
        rs = [self.r("14:05")]  # next slot 16:00 is 115 minutes away
        self.assertEqual(len(R.llamadas(ny("2026-12-14T14:30"), dt.timedelta(0), rs, set(), CFG)), 1)

    def test_ronda_vieja_no_se_llama(self):
        self.assertEqual(R.llamadas(ny("2026-12-14T17:00"), dt.timedelta(0), [self.r("14:05")], set(), CFG), [])

    def test_una_vez_por_ronda(self):
        rs = [self.r("14:05")]
        self.assertEqual(R.llamadas(ny("2026-12-14T14:30"), dt.timedelta(0), rs, {("equipo", "x14:05")}, CFG), [])

    def test_jugada_del_dia(self):
        self.assertTrue(R.es_del_dia(ny("2026-12-14T08:34"), CFG))
        self.assertFalse(R.es_del_dia(ny("2026-12-14T10:01"), CFG))
        self.assertFalse(R.es_del_dia(ny("2026-12-19T08:34"), CFG))


class Permiso(unittest.TestCase):
    def test_formatos_de_codigo_y_tableros(self):
        t = ny("2026-12-16T19:30").astimezone(UTC)
        for f, fila in (("cierre", "SY-1"), ("jugada", "SY-1"), ("semana", "SY-1"), ("tablero", "SY-2")):
            self.assertEqual(R.permiso(f, t, SI)[0]["id"], fila)

    def test_preaprobacion_hasta_el_lunes_2359(self):
        self.assertEqual(R.permiso("sala", ny("2026-12-14T23:59").astimezone(UTC), SI)[0]["id"], "PRE-1")
        self.assertIsNone(R.permiso("sala", ny("2026-12-15T00:00").astimezone(UTC), SI)[0])
        self.assertIsNone(R.permiso("regla", ny("2026-12-15T09:30").astimezone(UTC), SI)[0])

    def test_fila_retirada(self):
        with tempfile.TemporaryDirectory() as d:
            si = json.loads(json.dumps(R.cargar(R.SI)))
            for f in si["filas"]:
                f["retirada"] = "2026-12-12T10:00:00Z: N 'stop the boards'"
            ruta = os.path.join(d, "si.json")
            with open(ruta, "w") as f:
                json.dump(si, f)
            self.assertIsNone(R.permiso("tablero", ny("2026-12-14T09:30").astimezone(UTC), dict(si, _ruta=ruta))[0])


class Chequeo(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(dir=TMP)
        datos_falsos(self.d)

    def chk(self, nj, formato="tablero", vivo=False, texto=None):
        return R.chequeo_numeros(formato, nj, self.d, TD, R.texto_post(nj) if texto is None else texto, vivo=vivo)

    def test_tablero_que_cuadra(self):
        self.assertEqual(self.chk(tablero_nj()), [])

    def test_una_cifra_cambiada(self):
        f = self.chk(tablero_nj(cambia=("Huddle equity", "$1,000.01")))
        self.assertTrue(any("Huddle equity" in x for x in f), f)

    def test_cifra_del_caption_que_no_se_dibuja(self):
        self.assertTrue(any("$12.00" in x for x in self.chk(tablero_nj(caption="Up $12.00 today."))))

    def test_sin_aviso(self):
        self.assertTrue(any("disclaimer" in x for x in self.chk(tablero_nj(), texto="no lines")))

    def test_render_seco_nunca_en_vivo(self):
        nj = dict(tablero_nj(), seco="warm-up log")
        self.assertEqual(self.chk(nj), [])
        self.assertTrue(any("dry render" in x for x in self.chk(nj, vivo=True)))

    def test_jugada(self):
        nj = {"id": "td-race-call-equipo-xrp-20261211-1341", "fuentes": ["x/diario.jsonl (round 2026-12-11T13:41:15Z)"],
              "numeros": [["fill size", "0.84 contracts"], ["fill price", "0.7728"], ["entry", "0.7728"], ["stop", "0.8650"]],
              "captions": [[0, 3, "The stop is at 0.8650."]]}
        self.assertEqual(self.chk(nj, "jugada"), [])
        nj["numeros"][3] = ["stop", "0.8600"]
        self.assertTrue(any(x.startswith("stop") for x in self.chk(nj, "jugada")))


class Despertar(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(dir=TMP)
        datos_falsos(self.d)
        self.sal = tempfile.mkdtemp(dir=TMP)

    def rem(self, correr, valvula="on", entorno=None):
        a = types.SimpleNamespace(datos=self.d, renderers="/nada", desfase_dias=3, salida=self.sal, suponer_valvula=valvula,
                                  de_verdad=False)
        r = R.Remitente(a, CFG, SI, entorno or {}, correr=correr, td=TD)
        r.rs = []  # no desk round: only the mark's own piece
        return r

    def test_rechazo_del_renderer_es_no_con_razon(self):
        def correr(argv, **k):
            return subprocess.CompletedProcess(argv, 3, "REFUSED: stale: marcador.json was made 2026-12-11T13:41:28Z\n", "")
        e = self.rem(correr).despertar(ny("2026-12-14T11:30"))
        self.assertEqual([x["decision"] for x in e], ["no"])
        self.assertIn("stale", e[0]["razon"])
        self.assertTrue(os.path.exists(e[0]["_ruta"]))
        self.assertIn("2026-12-14", e[0]["_ruta"])

    def test_valvula_cerrada_no_envia(self):
        from PIL import Image

        def correr(argv, **k):
            sal = argv[argv.index("--salida") + 1]
            os.makedirs(sal, exist_ok=True)
            Image.new("RGB", (1080, 1920)).save(os.path.join(sal, "td-race-board-x.png"))
            for i in (1, 2):
                Image.new("RGB", (1080, 1350)).save(os.path.join(sal, f"td-race-board-x-feed-{i}.png"))
            with open(os.path.join(sal, "td-race-board-x.numeros.json"), "w") as f:
                json.dump(tablero_nj(), f)
            return subprocess.CompletedProcess(argv, 0, "", "")
        e = self.rem(correr, valvula=None).despertar(ny("2026-12-14T11:30"))
        self.assertEqual(e[0]["chequeo"], "ok")
        self.assertEqual(set(e[0]["salidas"]), {"ig_historia", "ig_carrusel"})
        self.assertIn("valve", e[0]["razon"])
        e = self.rem(correr, valvula="on").despertar(ny("2026-12-14T11:30"))
        self.assertEqual(e[0]["decision"], "enviaria")
        self.assertEqual(e[0]["sale"], ["ig_carrusel"])  # the Story is held: no disclaimer on the frame
        self.assertIn("ig_historia", e[0]["no_salen"])
        self.assertIn("--donde instagram", e[0]["linea"]["ig_carrusel"])

    def test_historia_con_aviso_en_el_cuadro_sale(self):
        self.assertTrue(R.aviso_en_cuadro(dict(tablero_nj(), aviso_en_cuadro=True)))
        self.assertFalse(R.aviso_en_cuadro(dict(tablero_nj(), aviso_en_cuadro="yes")))
        self.assertFalse(R.aviso_en_cuadro(tablero_nj()))

    def test_una_segunda_corrida_no_repite(self):
        """The Action starts fresh: the queue on disk is its memory. A rerun of the same mark, or a late run, repeats nothing."""
        llamadas = []

        def correr(argv, **k):
            llamadas.append(argv)
            return subprocess.CompletedProcess(argv, 3, "REFUSED: stale\n", "")
        a = types.SimpleNamespace(datos=self.d, renderers="/nada", desfase_dias=3, salida=self.sal, suponer_valvula="on",
                                  de_verdad=False)
        cola = os.path.join(self.sal, "cola")
        r1 = R.Remitente(a, CFG, SI, {}, correr=correr, td=TD)
        t = ny("2026-12-14T09:30")
        e1 = r1.despertar(t)
        self.assertEqual(sorted(x["formato"] for x in e1), ["jugada", "jugada_del_dia", "sala", "tablero"])
        r2 = R.Remitente(a, CFG, SI, {}, correr=correr, td=TD)
        r2.cola_marcas = cola
        r2.cargar_estado(hoy=t.date())
        self.assertEqual(r2.despertar(t), [])
        self.assertEqual(r2.despertar(ny("2026-12-14T10:00"))[0]["formato"], "tablero")  # the next mark still runs


class Objetivo(unittest.TestCase):
    def test_la_marca_de_cada_corrida(self):
        f = lambda s: R.objetivo(dt.datetime.fromisoformat(s).replace(tzinfo=UTC)).strftime("%H:%M")
        self.assertEqual(f("2026-12-14T14:15:00"), "09:30")  # on time, 15 minutes before
        self.assertEqual(f("2026-12-14T14:42:00"), "09:30")  # 27 minutes late: still its own mark, posts at once
        self.assertEqual(f("2026-07-14T13:15:00"), "09:30")  # summer time: the same cron line lands on the same NY mark

    def test_slug_de_una_jugada_es_el_de_su_ronda(self):
        a = R.slug_de(ny("2026-12-14T09:30"), "jugada", "ig_historia", "mix", "2026-12-11T13:34:49Z")
        b = R.slug_de(ny("2026-12-14T10:00"), "jugada", "ig_historia", "mix", "2026-12-11T13:34:49Z")
        self.assertEqual(a, b)
        self.assertRegex(a, r"^[a-z0-9][a-z0-9-]{0,80}$")
        self.assertRegex(R.slug_de(ny("2026-12-14T09:30"), "jugada_del_dia", "yt_short", "libro16", "2026-12-11T13:35:29Z"),
                         r"^[a-z0-9][a-z0-9-]{0,80}$")


class Compuerta(unittest.TestCase):
    """The live hand-off up to the line: one Story staged, the standing row applied, then the line's own gate."""

    def setUp(self):
        from PIL import Image
        self.jpg = os.path.join(TMP, "h.jpg")
        Image.new("RGB", (1080, 1920), (90, 10, 20)).save(self.jpg, "JPEG", quality=90)
        self.t = ny("2026-12-16T09:30").astimezone(UTC)
        self.cuando = self.t - dt.timedelta(minutes=1)

    def armar(self, slug, formato="tablero"):
        R.escenificar(slug, "ig_historia", [self.jpg], formato, "text\n\n" + R.DEMO + "\n" + R.AVISO, self.t, "HA",
                      R.iso(self.t - dt.timedelta(minutes=20)), cola=COLA_T)
        fila, _ = R.permiso(formato, self.t, SI)
        orig = registro.ahora
        registro.ahora = lambda: self.cuando
        try:
            e, cita = R.aprobar_permanente(slug, fila, cola=COLA_T, cuando=self.cuando)
        finally:
            registro.ahora = orig
        return e

    def test_la_linea_acepta_la_fila_permanente(self):
        e = self.armar("ha-prueba-tablero")
        ok, r = registro.verificar("ha-prueba-tablero", "historia", e["hashes"]["historia"], cuando=self.cuando)
        self.assertTrue(ok, r)
        self.assertEqual(r["via"], "permanente")
        self.assertTrue(r["cita"].startswith("permanente SY-2:"))
        orig = registro.ahora
        registro.ahora = lambda: self.cuando
        try:
            razon, _ = publicar.compuerta_real("ha-prueba-tablero", "historia", COLA_T)
        finally:
            registro.ahora = orig
        self.assertIsNone(razon)

    def test_formato_sin_fila_se_niega(self):
        e = self.armar("ha-prueba-regla")
        p = os.path.join(COLA_T, "ha-prueba-regla", "pieza.json")
        pj = json.load(open(p))
        pj["formato_marca"] = "regla"  # a rule card: no standing row after Monday
        json.dump(pj, open(p, "w"))
        ok, r = registro.verificar("ha-prueba-regla", "historia", e["hashes"]["historia"], cuando=self.cuando)
        self.assertFalse(ok)
        self.assertIn("no cubre", r)

    def test_fila_retirada_se_niega(self):
        e = self.armar("ha-prueba-retirada")
        si = R.cargar(R.SI)
        for f in si["filas"]:
            f["retirada"] = "N, 2026-12-15: off"
        ruta = os.path.join(TMP, "si-retirada.json")
        json.dump(si, open(ruta, "w"))
        orig = registro.SI_PERMANENTE
        registro.SI_PERMANENTE = ruta
        try:
            ok, r = registro.verificar("ha-prueba-retirada", "historia", e["hashes"]["historia"], cuando=self.cuando)
        finally:
            registro.SI_PERMANENTE = orig
        self.assertFalse(ok)
        self.assertIn("retiró", r)

    def test_la_fila_no_es_de_n(self):
        e = self.armar("ha-prueba-firma")
        filas = registro.leer()
        r = next(x for x in filas if x["slug"] == "ha-prueba-firma")
        self.assertEqual((r["aprobado_por"], r["via"]), ("permanente", "permanente"))
        self.assertFalse(registro.es_mesa(r))


if __name__ == "__main__":
    unittest.main()
