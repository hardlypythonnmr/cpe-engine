#!/usr/bin/env python3
"""Tests of republicar_dia.py's pure parts (selection, skips, platforms, the cita, done detection). No network, no git."""
import csv, json, os, sys, tempfile, unittest

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
import republicar_dia as rd  # noqa: E402


def fila(**k):
    base = {"name": "x", "in_option_all": "yes", "needs_youtube": "yes", "youtube_route": "upload", "youtube_live": "none",
            "needs_instagram": "yes", "youtube_slug": "x", "instagram_slug": "x", "draft_upload_day": "2026-12-05",
            "draft_youtube_publish_at": "2026-12-06T14:00:00Z", "draft_instagram_at": "2026-12-06T14:05:00Z",
            "queue_estado": "aprobado", "stale_class": "evergreen", "hash_recomputed_matches": "yes", "canales": "reel+short",
            "mesa_cita": "N words"}
    base.update(k)
    return base


class TestElegir(unittest.TestCase):
    def test_dia_y_ig_sola(self):
        filas = [fila(name="a"), fila(name="b", draft_upload_day="2026-12-06"),
                 fila(name="c", needs_youtube="no", draft_upload_day="", draft_instagram_at="2026-12-06T15:00:00Z"),
                 fila(name="d", needs_youtube="no", draft_upload_day="", draft_instagram_at="2026-12-08T15:00:00Z"),
                 fila(name="e", needs_youtube="no", draft_upload_day="", draft_instagram_at="2026-12-15T15:00:00Z")]
        self.assertEqual([r["name"] for r in rd.elegir(filas, "2026-12-05")], ["a", "c"])
        # e is on 15-dic: outside a token window that ends that day (the window itself comes from token_estado.json)
        self.assertEqual([r["name"] for r in rd.elegir(filas, "2026-12-14", ig_hasta="2026-12-15T00:00:00Z")], [])

    def test_leer_csv_solo_opcion_all(self):
        with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False, newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(fila()))
            w.writeheader()
            w.writerow(fila(name="si"))
            w.writerow(fila(name="no", in_option_all="no"))
        try:
            self.assertEqual([r["name"] for r in rd.leer_csv(f.name)], ["si"])
        finally:
            os.unlink(f.name)


class TestSalto(unittest.TestCase):
    def test_razones(self):
        self.assertIn("changed", rd.salto(fila(name="quick-check-47")))
        self.assertIn("changed", rd.salto(fila(hash_recomputed_matches="no")))
        self.assertIn("Ekadashi", rd.salto(fila(name="ekadashi-bet")))
        self.assertIn("stale", rd.salto(fila(stale_class="drop")))
        self.assertIn("private", rd.salto(fila(youtube_route="mover-or-studio")))
        self.assertIn("Dee Dee", rd.salto(fila(name="dd-thing")))
        self.assertEqual(rd.salto(fila()), "")
        self.assertEqual(rd.salto(fila(queue_estado="vetada")), "")  # N, 13:05Z: "Que entren también"


class TestPlataformas(unittest.TestCase):
    def test_short_y_reel_juntos(self):
        self.assertEqual(rd.plataformas(fila())[0], [("x", ["youtube", "instagram"], "2026-12-06T14:00:00Z")])

    def test_ig_fuera_de_ventana(self):
        p, avisos = rd.plataformas(fila(draft_youtube_publish_at="2027-01-01T14:00:00Z", draft_instagram_at="2027-01-01T14:05:00Z"),
                                   ig_hasta="2026-12-15T00:00:00Z")
        self.assertEqual(p, [("x", ["youtube"], "2027-01-01T14:00:00Z")])
        self.assertIn("token window", avisos[0])

    def test_youtube_ya_programado(self):
        p, avisos = rd.plataformas(fila(youtube_live="scheduled", needs_youtube="yes"))
        self.assertEqual(p, [("x", ["instagram"], "2026-12-06T14:05:00Z")])
        self.assertTrue(avisos)

    def test_slugs_distintos(self):
        p, _ = rd.plataformas(fila(youtube_slug="x-yt", instagram_slug="x-ig"))
        self.assertEqual([s for s, _, _ in p], ["x-yt", "x-ig"])

    def test_solo_medio(self):
        p, _ = rd.plataformas(fila(needs_instagram="no", draft_instagram_at=""))
        self.assertEqual(p, [("x", ["youtube"], "2026-12-06T14:00:00Z")])


    def test_privado_sube_de_nuevo(self):
        p, _ = rd.plataformas(fila(youtube_live="private", needs_youtube="yes"))
        self.assertIn("youtube", p[0][1])
        self.assertEqual(rd.decidido_de(fila(youtube_live="private"), False), rd.PRIV_UTC)
        self.assertEqual(rd.decidido_de(fila(youtube_live="private"), True), rd.VETO_UTC)
        self.assertEqual(rd.decidido_de(fila(), False), rd.REPUB_UTC)


class TestCita(unittest.TestCase):
    def test_cita(self):
        c = rd.cita_de(fila(), False)
        self.assertTrue(c.startswith("N words"))
        self.assertIn("go all of it", c)
        self.assertIn('"Dale"', c)
        self.assertNotIn("Que entren", c)
        self.assertIn("Que entren también", rd.cita_de(fila(queue_estado="vetada"), True))


class TestHecho(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.pub = os.path.join(self.tmp, "publicados.csv")
        cols = "slug,canal,issue,version,aprobado_por,aprobado_utc,via,cita,hash,sale_utc,vence_utc,url_short,url_reel,contenedor,media_id,publicado_utc"
        with open(self.pub, "w", encoding="utf-8") as f:
            f.write(cols + "\n")
            f.write("x,short,,3,mesa,2026-12-04T12:34:59Z,mesa,c,h,2026-12-06T14:00:00Z,2026-12-06T17:00:00Z,https://www.youtube.com/shorts/abcdefghijk,,,,\n")
        self.wf = os.path.join(self.tmp, "wf")
        os.makedirs(self.wf)

    def test_youtube_hecho_por_version(self):
        self.assertIn("abcdefghijk", rd.hecho("x", "youtube", {"version": 3}, self.pub, workflows=self.wf))
        self.assertEqual(rd.hecho("x", "youtube", {"version": 4}, self.pub, workflows=self.wf), "")

    def test_instagram_cron_y_reclamo(self):
        self.assertEqual(rd.hecho("x", "instagram", {"version": 3}, self.pub, workflows=self.wf), "")
        open(os.path.join(self.wf, "publicar-una-vez-x.yml"), "w").close()
        self.assertIn("cron", rd.hecho("x", "instagram", {"version": 3}, self.pub, workflows=self.wf))
        self.assertIn("claimed", rd.hecho("y", "youtube", {"version": 1}, self.pub, refs={"refs/heads/claims/y-youtube-v1"}, workflows=self.wf))


class TestPuntero(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.bytes = b"real video bytes"
        import hashlib
        self.oid = hashlib.sha256(self.bytes).hexdigest()
        self.puntero = os.path.join(self.tmp, "video.mp4")
        with open(self.puntero, "w") as f:
            f.write(f"version https://git-lfs.github.com/spec/v1\noid sha256:{self.oid}\nsize {len(self.bytes)}\n")
        self.sitio, self.lfs = os.path.join(self.tmp, "sitio"), os.path.join(self.tmp, "lfs")
        os.makedirs(os.path.join(self.sitio, "assets", "reels"))
        self.viejo = (rd.SITIO, rd.LFS_OBJETOS)
        rd.SITIO, rd.LFS_OBJETOS = self.sitio, self.lfs

    def tearDown(self):
        rd.SITIO, rd.LFS_OBJETOS = self.viejo

    def test_pages_con_la_misma_huella(self):
        ruta = os.path.join(self.sitio, "assets", "reels", "x.mp4")
        open(ruta, "wb").write(self.bytes)
        self.assertEqual(rd.bytes_de_puntero(self.puntero, "x", "video.mp4"), ruta)

    def test_otra_huella_no_vale(self):
        open(os.path.join(self.sitio, "assets", "reels", "x.mp4"), "wb").write(b"other bytes")
        self.assertEqual(rd.bytes_de_puntero(self.puntero, "x", "video.mp4"), "")

    def test_objeto_lfs_ya_traido(self):
        d = os.path.join(self.lfs, self.oid[:2], self.oid[2:4])
        os.makedirs(d)
        open(os.path.join(d, self.oid), "wb").write(self.bytes)
        self.assertEqual(rd.bytes_de_puntero(self.puntero, "x", "video.mp4"), os.path.join(d, self.oid))


class TestPrepararEnSlot(unittest.TestCase):
    """The dry preparar has to see the new slot: a private piece's old sale_utc has passed (stop-the-beep, 7-dic)."""
    VIEJO, NUEVO = "2026-11-28T00:00:00Z", "2026-12-30T18:30:00Z"

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cola_antes, self.correr_antes = rd.COLA, rd.correr
        rd.COLA = self.tmp.name
        os.makedirs(os.path.join(rd.COLA, "x"))
        self.ruta = os.path.join(rd.COLA, "x", "pieza.json")
        with open(self.ruta, "w", encoding="utf-8") as f:
            json.dump({"slug": "x", "sale_utc": self.VIEJO}, f)
        self.texto = open(self.ruta, encoding="utf-8").read()
        self.visto = []

    def tearDown(self):
        rd.COLA, rd.correr = self.cola_antes, self.correr_antes
        self.tmp.cleanup()

    def falso(self, rc):
        def correr(argv, eco=True):  # like aprobar.py: refuses when the release time in pieza.json has passed
            with open(self.ruta, encoding="utf-8") as f:
                sale = json.load(f)["sale_utc"]
            self.visto.append((argv[-1], sale))
            return (rc, "Release time: The release time already passed") if sale == self.VIEJO or rc else (0, "ok")
        return correr

    def test_vivo_queda_en_el_slot(self):
        rd.correr = self.falso(0)
        rc, _, previo = rd.preparar_en_slot("x", self.NUEVO, [], seco=False)
        self.assertEqual((rc, self.visto), (0, [("--seco", self.NUEVO)]))
        self.assertEqual(json.load(open(self.ruta, encoding="utf-8"))["sale_utc"], self.NUEVO)
        self.assertEqual(previo, self.texto)

    def test_seco_no_deja_nada(self):
        rd.correr = self.falso(0)
        rc, _, _ = rd.preparar_en_slot("x", self.NUEVO, [], seco=True)
        self.assertEqual((rc, self.visto), (0, [("--seco", self.NUEVO)]))
        self.assertEqual(open(self.ruta, encoding="utf-8").read(), self.texto)

    def test_rechazo_vuelve_como_estaba(self):
        rd.correr = self.falso(2)
        rc, _, _ = rd.preparar_en_slot("x", self.NUEVO, [], seco=False)
        self.assertEqual(rc, 2)
        self.assertEqual(open(self.ruta, encoding="utf-8").read(), self.texto)


class TestSoloReel(unittest.TestCase):
    """A Reel-only piece in a YouTube row skips; it must not stop the day (om-mani-padme-hum-16-seconds-yt, 12-dic)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.antes = rd.COLA, rd.correr, rd.copiar_medios, rd.cuota_yt.puede
        rd.COLA = self.tmp.name
        os.makedirs(os.path.join(rd.COLA, "x"))
        self.llamadas = []
        rd.correr = lambda argv, eco=True: self.llamadas.append(argv) or (1, "NO  the piece has no 'short' format")
        rd.copiar_medios = lambda slug, r, seco: ""
        rd.cuota_yt.puede = lambda *a, **k: True

    def tearDown(self):
        rd.COLA, rd.correr, rd.copiar_medios, rd.cuota_yt.puede = self.antes
        self.tmp.cleanup()

    def pieza(self, canales):
        for nombre, datos in (("pieza", {"slug": "x", "canales": canales}), ("estado", {"estado": "aprobado", "version": 5})):
            with open(os.path.join(rd.COLA, "x", nombre + ".json"), "w", encoding="utf-8") as f:
                json.dump(datos, f)

    def test_solo_reel_se_salta_sin_tocar_nada(self):
        self.pieza(["reel"])
        a = rd.argumentos(["--csv", "c.csv", "--dia", "2027-01-08"])
        linea = rd.una("x", ["youtube"], "2099-01-01T00:00:00Z", fila(), a, set(), [])
        self.assertTrue(linea.startswith("skip x: no 'short'"), linea)
        self.assertEqual(self.llamadas, [])


if __name__ == "__main__":
    unittest.main()
