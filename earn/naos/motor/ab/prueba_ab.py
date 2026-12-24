#!/usr/bin/env python3
"""prueba_ab.py: the A/B line (ab.py, miniaturas.py and the preparar gate), offline. No network, no keys: the YouTube API
is a fake that records every call."""
import contextlib, csv, datetime as dt, io, json, os, shutil, sys, tempfile, unittest
from unittest import mock

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
sys.path.insert(0, os.path.join(AQUI, "..", "aprobar"))
import ab  # noqa: E402
import miniaturas  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402

HAY_FUENTE = os.path.exists(miniaturas.FUENTE)
RG = ab.regla()


def cuadros_falsos(carpeta, formato="short", n=3):
    """Flat illustrations with a subject, different per frame (like the pieces' own frames)."""
    os.makedirs(carpeta, exist_ok=True)
    w, h = (1080, 1920) if formato == "short" else (1280, 720)
    out = []
    colores = [(200, 190, 240), (250, 230, 200), (40, 40, 48)]
    for i in range(n):
        im = Image.new("RGB", (w, h), colores[i % 3])
        d = ImageDraw.Draw(im)
        d.rectangle((w * 0.1 + i * 80, h * 0.6, w * 0.4 + i * 80, h * 0.9), fill=(20, 20, 20))
        d.ellipse((w * 0.55, h * 0.1 + i * 60, w * 0.85, h * 0.3 + i * 60), fill=(230, 60, 40))
        for k in range(12 * (i + 1)):
            d.line((0, k * 37 % h, w, (k * 91 + i * 50) % h), fill=(120, 120, 255 - 20 * i), width=3)
        r = os.path.join(carpeta, f"c{i}.png")
        im.save(r)
        out.append((r, f"prueba@{i}"))
    return out


TITULOS = {"a": "Me telling the waiter you too",
           "b": "The waiter says enjoy your meal and I answer you too",
           "c": "You have said you too to a waiter, admit it"}


def hacer_set_prueba(carpeta, formato="short", titulos=None, portada=True):
    tmp = tempfile.mkdtemp()
    if portada:
        os.makedirs(os.path.dirname(carpeta), exist_ok=True)
        Image.new("RGB", (1080, 1920), (90, 90, 200)).save(os.path.join(os.path.dirname(carpeta), "portada.jpg"))
    s = ab.hacer_set(carpeta, formato, titulos or TITULOS, "You too, really", {"b": "the moment itself", "c": "talks to you"},
                     cuadros_falsos(tmp, formato), slug="waiter", videos=["vid00000001"], canal="naos",
                     miniatura_a="../portada.jpg" if portada else None, nota_a=None if portada else "sin portada")
    shutil.rmtree(tmp)
    return s


class TestTextos(unittest.TestCase):
    def test_reglas_de_voz_y_unslop(self):
        self.assertEqual(ab.fallas_texto("The waiter says enjoy and I answer you too"), [])
        casos = {"Phone down — finally": "raya", "It's not a habit, it's a ritual": "no es X",
                 "This is not rest, it's avoidance": "no es X", "No es pereza, es miedo": "no es X",
                 "A quiet morning.": "punto final", "x" * 101: "101 caracteres", "The <best> morning": "< o >",
                 "You won't believe this morning": "cebo", "Morning routine \U0001F305": "emoji", "Morning #shorts": "hashtag",
                 "THE BEST MORNING EVER": "mayúsculas", " lead space": "espacios"}
        for t, esperado in casos.items():
            self.assertTrue(any(esperado in f for f in ab.fallas_texto(t)), (t, ab.fallas_texto(t)))

    def test_rotulo_de_dos_a_cinco_palabras(self):
        self.assertTrue(ab.fallas_texto("Phone", rotulo=True))
        self.assertTrue(ab.fallas_texto("one two three four five six", rotulo=True))
        self.assertEqual(ab.fallas_texto("Your phone, face down", rotulo=True), [])

    def test_titulos_casi_iguales_no_valen(self):
        f = ab.fallas_titulos({"a": "Me telling the waiter you too", "b": "Me telling the waiter you too!", "c": "Other words here"})
        self.assertTrue(any("casi iguales" in x for x in f))

    def test_el_titulo_a_no_se_juzga(self):
        self.assertEqual(ab.fallas_titulos({"a": "Approved title, with a period.", "b": TITULOS["b"], "c": TITULOS["c"]}), [])


@unittest.skipUnless(HAY_FUENTE, "falta la fuente Inter Display Bold")
class TestDuelo(unittest.TestCase):
    def test_la_lista_es_la_de_aprobar(self):
        sys.path.insert(0, os.path.join(ab.MOTOR, "aprobar"))
        import aprobar
        self.assertEqual(ab.DUELO, aprobar.DUELO)

    def test_una_variante_no_trae_duelo(self):
        f = ab.fallas_titulos({"a": "Moving to a new city", "b": "New city, no one you know", "c": "Moved lately? Here's what it does"})
        self.assertTrue(any("C7" in x for x in f))
        self.assertFalse(ab.fallas_titulos({"a": "Grief, in one line", "b": "One line about grief and a chair", "c": "When grief visits you"}))


class TestSet(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.carpeta = os.path.join(self.tmp, "waiter", "ab")

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def test_hace_un_set_valido_con_tres_brazos(self):
        s = hacer_set_prueba(self.carpeta)
        self.assertEqual(ab.fallas_set(self.carpeta), [])
        self.assertEqual({k: s["brazos"][k]["hipotesis"] for k in "abc"}, {"a": "control", "b": "concreto", "c": "tu"})
        for k in "bc":
            im = Image.open(os.path.join(self.carpeta, f"{k}.jpg"))
            self.assertEqual(im.size, (1080, 1920))
            self.assertTrue(s["brazos"][k]["fuente"]["origen"].startswith("prueba@"))
        self.assertIn("sin modelo de imagen", s["generador"])
        self.assertIsNone(s["brazos"]["b"]["rotulo"])
        self.assertEqual(s["brazos"]["c"]["rotulo"], "You too, really")
        self.assertGreaterEqual(s["brazos"]["c"]["rotulo_info"]["contraste"], 4.5)

    def test_largo_mide_1280x720(self):
        hacer_set_prueba(self.carpeta, "largo")
        self.assertEqual(Image.open(os.path.join(self.carpeta, "b.jpg")).size, (1280, 720))
        self.assertEqual(ab.fallas_set(self.carpeta), [])

    def test_editar_a_mano_rompe_el_hash_y_una_imagen_cambiada_tambien(self):
        hacer_set_prueba(self.carpeta)
        s = ab.leer_set(self.carpeta)
        s["brazos"]["b"]["titulo"] = "Another concrete title about the waiter"
        json.dump(s, open(os.path.join(self.carpeta, "ab.json"), "w"))
        self.assertTrue(any("hash" in f for f in ab.fallas_set(self.carpeta)))
        hacer_set_prueba(self.carpeta)
        Image.new("RGB", (1080, 1920), "red").save(os.path.join(self.carpeta, "c.jpg"))
        self.assertTrue(any("c.jpg no es el archivo del set" in f for f in ab.fallas_set(self.carpeta)))

    def test_titulo_con_raya_no_se_dibuja(self):
        with self.assertRaises(ab.ErrorAB):
            hacer_set_prueba(self.carpeta, titulos=dict(TITULOS, c="You said you too — admit it"))
        self.assertFalse(os.path.exists(os.path.join(self.carpeta, "ab.json")))

    def test_miniaturas_iguales_al_control_se_rechazan(self):
        tmp = tempfile.mkdtemp()
        cuadros = cuadros_falsos(tmp)
        with self.assertRaises(miniaturas.ErrorMiniatura):  # no two thumbnails can be 65 bits apart: the check must refuse
            miniaturas.hacer(cuadros, "short", "You too, really", self.carpeta, control=cuadros[0][0], umbral=65)
        self.assertFalse(os.path.exists(os.path.join(self.carpeta, "b.jpg")))
        shutil.rmtree(tmp)

    def test_sin_set_falla(self):
        self.assertTrue(ab.fallas_set(os.path.join(self.tmp, "nada")))


@unittest.skipUnless(HAY_FUENTE, "falta la fuente Inter Display Bold")
class TestCompuertaPreparar(unittest.TestCase):
    """preparar refuses a YouTube piece without its set, and takes it with one (N, 15-dec-2026)."""

    def setUp(self):
        import aprobar
        import registro
        from prueba_aprobar import Base, pieza_falsa, DEC_CAB  # noqa: F401
        self.aprobar, self.registro = aprobar, registro
        self.base = Base("run")
        self.base.setUp()
        self.addCleanup(self.base.tearDown)
        self.cola = self.base.cola
        dec = os.path.join(self.base.tmp.name, "decisiones-sistema.csv")
        open(dec, "w", encoding="utf-8").write(DEC_CAB)
        p = mock.patch.object(registro, "DECISIONES", dec)
        p.start()
        self.addCleanup(p.stop)
        pieza_falsa(self.cola)
        q = mock.patch.object(aprobar, "EXIGIR_AB", True)
        q.start()
        self.addCleanup(q.stop)

    def test_sin_set_no_se_prepara(self):
        with self.assertRaises(SystemExit) as cm:
            self.aprobar.preparar("cierre", self.cola)
        self.assertIn("A/B", str(cm.exception.code))
        self.assertIsNone(self.aprobar.leer_estado("cierre", self.cola))

    def test_con_set_se_prepara_y_estado_lleva_su_hash(self):
        carpeta = os.path.join(self.cola, "cierre", "ab")
        tmp = tempfile.mkdtemp()
        s = ab.hacer_set(carpeta, "short", {"a": "Close brief", "b": "Stocks closed mixed at the bell today",
                                            "c": "You missed the close, here it is"}, "The close, in short",
                         {"b": "the number itself", "c": "talks to you"}, cuadros_falsos(tmp), slug="cierre",
                         miniatura_a="../portada.jpg")
        shutil.rmtree(tmp)
        e = self.aprobar.preparar("cierre", self.cola)
        self.assertEqual(e["estado"], "por-aprobar")
        self.assertEqual(e["ab"], s["hash"])

    def test_titulo_a_distinto_del_aprobado_no_vale(self):
        carpeta = os.path.join(self.cola, "cierre", "ab")
        tmp = tempfile.mkdtemp()
        ab.hacer_set(carpeta, "short", {"a": "Another approved title", "b": "Stocks closed mixed at the bell today",
                                        "c": "You missed the close, here it is"}, "The close, in short",
                     {"b": "x", "c": "y"}, cuadros_falsos(tmp), slug="cierre", miniatura_a="../portada.jpg")
        shutil.rmtree(tmp)
        with self.assertRaises(SystemExit) as cm:
            self.aprobar.preparar("cierre", self.cola)
        self.assertIn("título a no es el título aprobado", str(cm.exception.code))

    def test_una_cola_temporal_sin_la_bandera_no_exige(self):
        with mock.patch.object(self.aprobar, "EXIGIR_AB", None):
            self.assertFalse(self.aprobar.exige_ab(self.cola))
            self.assertTrue(self.aprobar.exige_ab(None))


class TestCalendario(unittest.TestCase):
    def test_cuadrado_latino_cada_dos_dias_y_luego_a(self):
        e = {"inicio": "2026-12-20"}
        d0 = dt.date(2026, 12, 20)
        vistos = [ab.brazo_en(e, d0 + dt.timedelta(days=i), RG) for i in range(0, 18, 2)]
        self.assertEqual("".join(vistos), "abcbcacab")
        self.assertIsNone(ab.brazo_en(e, d0 - dt.timedelta(days=1), RG))
        self.assertEqual(ab.brazo_en(e, d0 + dt.timedelta(days=1), RG), "a")
        self.assertEqual(ab.brazo_en(e, d0 + dt.timedelta(days=36), RG), "a")  # after 6 cycles
        self.assertEqual(ab.brazo_en(dict(e, decision="c"), d0 + dt.timedelta(days=3), RG), "c")

    def test_cada_brazo_pasa_por_cada_posicion(self):
        for pos in range(3):
            self.assertEqual({o[pos] for o in RG["orden_ciclos"]}, set("abc"))


class ApiFalsa:
    def __init__(self, videos, errores=None):
        self.videos = videos  # id -> item
        self.errores = errores or {}
        self.llamadas = []

    def llamar(self, metodo, url, params=None, cuerpo=None, cabeceras=None):
        self.llamadas.append((metodo, url, dict(params or {}), cuerpo))
        clave = (metodo, url.rsplit("/", 1)[-1], (params or {}).get("videoId") or (cuerpo or {}).get("id") if isinstance(cuerpo, dict) else (params or {}).get("videoId"))
        if clave in self.errores:
            raise self.errores[clave]
        if metodo == "GET":
            ids = (params or {}).get("id", "").split(",")
            return {"items": [self.videos[i] for i in ids if i in self.videos]}
        if metodo == "PUT":
            self.videos[cuerpo["id"]]["snippet"]["title"] = cuerpo["snippet"]["title"]
        return {}

    def escrituras(self):
        return [c for c in self.llamadas if c[0] != "GET"]


def item(vid, titulo, priv="public"):
    return {"id": vid, "snippet": {"title": titulo, "description": "desc " + vid, "tags": ["t1"], "categoryId": "22",
                                   "defaultLanguage": "en", "channelId": "UCx", "publishedAt": "2026-12-01T00:00:00Z",
                                   "thumbnails": {}}, "status": {"privacyStatus": priv}}


class BaseRotar(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.libro = os.path.join(self.tmp, "ab-rotacion.csv")
        self.cuota = os.path.join(self.tmp, "cuota.csv")
        self.img = os.path.join(self.tmp, "img")
        os.makedirs(self.img)
        self.videos = {}
        entradas = []
        for i in range(3):
            vid = f"vid0000000{i}"
            mins, shas = {}, {}
            for k in "abc":
                r = os.path.join(self.img, f"{vid}-{k}.jpg")
                Image.new("RGB", (1080, 1920), (40 * i, 80, 120 if k == "a" else 200)).save(r)
                mins[k] = os.path.relpath(r, ab.REPO)
                shas[k] = ab.sha_archivo(r)
            tit = {"a": f"Title A {i}", "b": f"Concrete title {i}", "c": f"Your moment {i}"}
            entradas.append({"video": vid, "slug": f"s{i}", "formato": "short", "inicio": "2026-12-20", "fase": 0,
                             "set": "x", "set_hash": "h", "titulos": tit, "miniaturas": mins, "miniatura_sha": shas})
            self.videos[vid] = item(vid, tit["a"])
        self.plan = {"canal": "naos", "regla": ab.hash_regla(), "inicio": "2026-12-20", "activo": True, "videos": entradas, "fuera": []}
        self.plan["hash"] = ab.hash_plan(self.plan)
        self.hoy = dt.date(2026, 12, 22)  # day 2: every video wants b
        self.t = dt.datetime(2026, 12, 22, 8, 10, tzinfo=dt.timezone.utc)  # 00:10 PT
        p = mock.patch.dict(os.environ, {"NAOS_CUOTA_YT": self.cuota})
        p.start()
        self.addCleanup(p.stop)

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def rotar(self, api, de_verdad=True, hoy=None, t=None):
        with contextlib.redirect_stdout(io.StringIO()):
            return ab.rotar("naos", self.plan, RG, api, hoy=hoy or self.hoy, de_verdad=de_verdad, libro=self.libro,
                            ruta_cuota=self.cuota, run="1", sal=print, t=t or self.t)

    def filas(self):
        return list(csv.DictReader(open(self.libro))) if os.path.exists(self.libro) else []


class TestRotar(BaseRotar):
    def test_seco_solo_lee(self):
        api = ApiFalsa(self.videos)
        r = self.rotar(api, de_verdad=False)
        self.assertEqual((r["pendientes"], r["cambiados"]), (3, 3))
        self.assertEqual(api.escrituras(), [])
        self.assertEqual(self.filas(), [])
        self.assertFalse(os.path.exists(self.cuota))

    def test_de_verdad_pone_miniatura_y_titulo_y_conserva_el_resto(self):
        api = ApiFalsa(self.videos)
        r = self.rotar(api)
        self.assertEqual(r["cambiados"], 3)
        esc = api.escrituras()
        self.assertEqual([c[0] for c in esc], ["POST", "PUT"] * 3)
        put = esc[1][3]
        self.assertEqual(put["snippet"]["title"], "Concrete title 0")
        self.assertEqual((put["snippet"]["description"], put["snippet"]["tags"], put["snippet"]["categoryId"]), ("desc vid00000000", ["t1"], "22"))
        self.assertNotIn("thumbnails", put["snippet"])
        filas = self.filas()
        self.assertEqual([(f["de"], f["a"], f["resultado"]) for f in filas], [("a", "b", "cambiado")] * 3)
        self.assertEqual(ab.gastado_hoy("naos", self.t, self.cuota), (301, 301))
        r2 = self.rotar(api)  # same day again: nothing left
        self.assertEqual(r2["pendientes"], 0)

    def test_plan_inactivo_o_regla_cambiada_no_escribe(self):
        api = ApiFalsa(self.videos)
        self.plan["activo"] = False
        with self.assertRaises(ab.ErrorAB):
            self.rotar(api)
        self.plan["activo"] = True
        self.plan["regla"] = "otra"
        self.plan["hash"] = ab.hash_plan(self.plan)
        with self.assertRaises(ab.ErrorAB):
            self.rotar(api)
        self.assertEqual(api.escrituras(), [])

    def test_titulo_cambiado_fuera_se_pausa_y_no_se_pisa(self):
        self.videos["vid00000001"]["snippet"]["title"] = "N changed it in Studio"
        api = ApiFalsa(self.videos)
        r = self.rotar(api)
        self.assertEqual(r["cambiados"], 2)
        self.assertIn(("vid00000001", "fuera"), r["saltados"])
        self.assertEqual(self.videos["vid00000001"]["snippet"]["title"], "N changed it in Studio")
        r2 = self.rotar(api, hoy=dt.date(2026, 12, 24), t=self.t + dt.timedelta(days=2))
        self.assertNotIn("vid00000001", [c[2].get("videoId") for c in api.escrituras()[4:]])
        self.assertEqual(r2["cambiados"], 2)

    def test_test_and_compare_de_n_saca_el_video_para_siempre(self):
        err = ab.ErrorYT(400, ab.NATIVO_MARCA, "Updating the video title isn't allowed while a title test-and-compare experiment is running")
        api = ApiFalsa(self.videos, {("PUT", "videos", "vid00000002"): err})
        r = self.rotar(api)
        self.assertIn(("vid00000002", "nativo"), r["saltados"])
        vivo, pausa, motivo = ab.estado_en_libro(self.filas(), "naos", "vid00000002")
        self.assertTrue(pausa)
        self.assertIn("nativo", motivo)
        err403 = ab.ErrorYT(403, "forbidden", "The thumbnail can't be set: the video has an active thumbnail A/B test experiment")
        self.assertTrue(err403.es_nativo())

    def test_tope_de_miniaturas_para_el_dia(self):
        err = ab.ErrorYT(429, "uploadRateLimitExceeded", "too many thumbnails")
        api = ApiFalsa(self.videos, {("POST", "set", "vid00000000"): err})
        r = self.rotar(api)
        self.assertEqual(r["cambiados"], 0)
        self.assertEqual([c for c in api.escrituras()], [api.escrituras()[0]] if api.escrituras() else [])

    def test_la_cuota_deja_la_reserva_para_las_subidas(self):
        dia = ab.fecha_pacifica(self.t).isoformat()
        with open(self.cuota, "w") as f:
            f.write("fecha_pacifico,hora_utc,consumidor,operacion,unidades\n")
            f.write(f"{dia},2026-12-22T08:01:00Z,shorts,videos.insert,3850\n")
        api = ApiFalsa(self.videos)
        r = self.rotar(api)
        self.assertEqual(r["cambiados"], 1)  # 3850 + 101 + 101 would leave less than 6000
        self.assertTrue(ab.cabe(100, 0, 1900, RG))
        self.assertFalse(ab.cabe(100, 0, 1901, RG))
        self.assertFalse(ab.cabe(100, 3901, 0, RG))

    def test_primero_va_quien_mas_espera(self):
        for i, utc in ((0, "2026-12-21T08:10:00Z"), (1, "2026-12-20T08:10:00Z")):
            ab.anotar_libro({"utc": utc, "fecha_pacifico": utc[:10], "canal": "naos", "video": f"vid0000000{i}", "de": "a", "a": "a",
                             "titulo_ok": "si", "miniatura_ok": "si", "resultado": "cambiado"}, self.libro)
        api = ApiFalsa(self.videos)
        self.rotar(api)
        orden = [c[2]["videoId"] for c in api.escrituras() if c[0] == "POST"]
        self.assertEqual(orden, ["vid00000002", "vid00000001", "vid00000000"])

    def test_reiniciar_cuenta_desde_el_dia_nuevo_y_no_toca_titulos(self):
        antes = [dict(e["titulos"]) for e in self.plan["videos"]]
        self.plan["videos"][1]["fase"] = 1
        ab.reiniciar(self.plan, dt.date(2027, 1, 4), RG, "prueba")
        self.assertEqual([e["inicio"] for e in self.plan["videos"]], ["2027-01-04", "2027-01-05", "2027-01-04"])
        self.assertEqual([e["titulos"] for e in self.plan["videos"]], antes)
        self.assertTrue(self.plan["activo"])
        self.assertEqual(self.plan["hash"], ab.hash_plan(self.plan))

    def test_miniatura_cambiada_desde_el_plan_no_sube(self):
        Image.new("RGB", (1080, 1920), "red").save(os.path.join(ab.REPO, self.plan["videos"][0]["miniaturas"]["b"]))
        api = ApiFalsa(self.videos)
        r = self.rotar(api)
        self.assertIn(("vid00000000", "error"), r["saltados"])


class TestLectura(unittest.TestCase):
    def test_ganador_claro_con_impresiones_suficientes(self):
        e = {"inicio": "2026-12-01"}
        bd, dias = {}, {}
        d0 = dt.date(2026, 12, 1)
        for i in range(18):
            d = (d0 + dt.timedelta(days=i)).isoformat()
            b = ab.brazo_en(e, d0 + dt.timedelta(days=i), RG)
            bd[d] = b
            dias[d] = (400, {"a": 4, "b": 16, "c": 5}[b])
        v, det = ab.veredicto(dias, bd, RG, 3)
        self.assertEqual(v, "ganador:b", det)
        self.assertEqual(ab.ciclos_ganados(dias, bd, e, RG, "b"), 3)

    def test_pocas_impresiones_sigue_y_al_final_vuelve_a(self):
        bd = {f"2026-12-{i + 1:02d}": "abc"[(i // 2) % 3] for i in range(18)}
        dias = {d: (20, 1) for d in bd}
        self.assertEqual(ab.veredicto(dias, bd, RG, 3)[0], "seguir")
        self.assertEqual(ab.veredicto(dias, bd, RG, 6)[0], "a:pocas-impresiones")
        self.assertEqual(ab.veredicto(dias, bd, RG, 2)[0], "seguir")

    def test_guardia_de_duracion_en_largos(self):
        bd = {f"2026-12-{i + 1:02d}": "abc"[(i // 2) % 3] for i in range(18)}
        dias = {d: (400, {"a": 4, "b": 16, "c": 5}[b]) for d, b in bd.items()}
        v, _ = ab.veredicto(dias, bd, RG, 6, duracion={"a": 100, "b": 50, "c": 100}, formato="largo")
        self.assertEqual(v, "a:sin-ganador")

    def test_dia_con_cambio_tarde_no_cuenta(self):
        libro = [{"canal": "naos", "video": "v", "utc": "2026-12-03T08:05:00Z", "fecha_pacifico": "2026-12-03", "resultado": "cambiado", "a": "b"},
                 {"canal": "naos", "video": "v", "utc": "2026-12-05T12:00:00Z", "fecha_pacifico": "2026-12-05", "resultado": "cambiado", "a": "c"}]
        bd = ab.dias_por_brazo(libro, "naos", "v", {"inicio": "2026-12-01"}, RG, dt.date(2026, 12, 6))
        self.assertEqual(bd, {"2026-12-01": "a", "2026-12-02": "a", "2026-12-03": "b", "2026-12-04": "b", "2026-12-06": "c"})

    def test_tras_un_reinicio_se_cuenta_el_brazo_que_estaba_puesto(self):
        libro = [{"canal": "naos", "video": "v", "utc": "2026-12-03T08:05:00Z", "fecha_pacifico": "2026-12-03", "resultado": "cambiado", "a": "b"},
                 {"canal": "naos", "video": "v", "utc": "2026-12-11T08:05:00Z", "fecha_pacifico": "2026-12-11", "resultado": "cambiado", "a": "a"}]
        bd = ab.dias_por_brazo(libro, "naos", "v", {"inicio": "2026-12-10"}, RG, dt.date(2026, 12, 12))
        self.assertEqual(bd, {"2026-12-10": "b", "2026-12-11": "a", "2026-12-12": "a"})

    def test_latido_no_despacha_un_plan_que_corre_una_sesion(self):
        sal = io.StringIO()
        with mock.patch.object(ab, "hora_pacifica", return_value=0), mock.patch.object(ab.subprocess, "run") as corre, \
                mock.patch.object(ab, "leer_plan", side_effect=lambda c: {"activo": True, "corre_en": "sesion"} if c == "naos" else {"activo": False}), \
                contextlib.redirect_stdout(sal):
            ab.cmd_latido(mock.Mock(de_verdad=True))
        corre.assert_not_called()
        self.assertIn("lo corre una sesión", sal.getvalue())

    def test_cmh(self):
        self.assertIsNone(ab.cmh([]))
        chi2, p, orr = ab.cmh([(30, 1000, 10, 1000), (25, 900, 9, 950)])
        self.assertLess(p, 0.01)
        self.assertGreater(orr, 2)


class TestLista(unittest.TestCase):
    @unittest.skipUnless(HAY_FUENTE, "falta la fuente")
    def test_lista_lleva_los_tres_titulos_y_los_enlaces(self):
        tmp = tempfile.mkdtemp()
        carpeta = os.path.join(tmp, "waiter", "ab")
        s = hacer_set_prueba(carpeta, "largo")
        md = ab.lista_md("vid00000001", "waiter", carpeta, s)
        for k in "abc":
            self.assertIn(TITULOS[k], md)
        self.assertIn("Title and thumbnail", md)
        self.assertIn("studio.youtube.com/video/vid00000001", md)
        self.assertIn("b.jpg", md)
        self.assertNotIn("—", md)
        shutil.rmtree(tmp)


class TestPlan(unittest.TestCase):
    @unittest.skipUnless(HAY_FUENTE, "falta la fuente")
    def test_plan_ordena_por_impresiones_y_deja_fuera_lo_que_no_vale(self):
        tmp = tempfile.mkdtemp()
        cola = os.path.join(tmp, "cola")
        slugs = {}
        inv = []
        for i in range(4):
            slug = f"p{i}"
            os.makedirs(os.path.join(cola, slug))
            vid = f"vid0000000{i}"
            slugs[vid] = slug
            if i != 3:
                hacer_set_prueba(os.path.join(cola, slug, "ab"))
            inv.append({"id": vid, "titulo": TITULOS["a"], "privacidad": "public", "seg": 30, "ninos": False})
        inv.append({"id": "vidprivado1", "titulo": "x", "privacidad": "private", "publishAt": "2099-01-01T00:00:00Z", "seg": 30})
        p = ab.hacer_plan("naos", inv, {"vid00000002": 9.0, "vid00000001": 3.0}, dt.date(2026, 12, 20), RG, slugs=slugs, cola=cola, maximo=2)
        self.assertEqual([e["video"] for e in p["videos"]], ["vid00000002", "vid00000001"])
        self.assertEqual([e["inicio"] for e in p["videos"]], ["2026-12-20", "2026-12-21"])
        motivos = {f["video"]: f["motivo"] for f in p["fuera"]}
        self.assertIn("sin set", motivos["vid00000003"])
        self.assertIn("cupo", motivos["vid00000000"])
        self.assertIn("programado", motivos["vidprivado1"])
        self.assertFalse(p["activo"])
        self.assertEqual(p["hash"], ab.hash_plan(p))
        shutil.rmtree(tmp)


if __name__ == "__main__":
    unittest.main()
