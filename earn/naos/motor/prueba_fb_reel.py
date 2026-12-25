#!/usr/bin/env python3
"""Pruebas de fb_pagina.publicar_reel con dobles: sin red y sin credenciales.   python3 prueba_fb_reel.py"""
import datetime as dt, json, os, shutil, sys, tempfile, unittest

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
sys.path.insert(0, os.path.join(AQUI, "aprobar"))
import fb_pagina as fb  # noqa: E402

TOKEN, TP = "EAAB-SECRETO-1", "EAAP-PAGINA-2"
VIDEO = "https://ejemplo.github.io/naos/assets/reels/naos-x.mp4"
ENV_NAOS = {"NAOS_FB_PAGE_ID": "999", "DD_INSTAGRAM_TOKEN": TOKEN}


class Http:
    def __init__(self):
        self.llamadas = []

    def __call__(self, metodo, url, datos=None, cab=None):
        self.llamadas.append((metodo, url, datos, cab))
        if "rupload.facebook.com" in url:
            return 200, {"success": True}
        if "graph.facebook.com" not in url:
            return 200, {}
        ruta = url.split("graph.facebook.com/")[1].split("?")[0].split("/", 1)[1]
        if metodo == "GET" and "permalink_url" in url:
            return 200, {"permalink_url": "https://www.facebook.com/reel/55"}
        if metodo == "GET":
            return 200, {"access_token": TP}
        if ruta.endswith("/video_reels"):
            if datos["upload_phase"] == "START":
                return 200, {"video_id": "55", "upload_url": "https://rupload.facebook.com/video-upload/v25.0/55"}
            return 200, {"success": True, "post_id": "999_55"}
        return 200, {}

    def graph(self):
        return [l for l in self.llamadas if "graph.facebook.com" in l[1] or "rupload" in l[1]]


class T(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.mkdtemp()
        self.fbcsv = os.path.join(self.t, "fb.csv")
        self.out = []

    def tearDown(self):
        shutil.rmtree(self.t, ignore_errors=True)

    def reel(self, slug="naos-x", marca="naos", env=ENV_NAOS, verdad=False, http=None, **k):
        return fb.publicar_reel(slug, marca, VIDEO, "Texto.\n\nLink in bio.", verdad, env, http or Http(), self.fbcsv, salida=self.out.append, **k)

    def test_seco_no_llama_a_la_red_ni_pide_token(self):
        h = Http()
        self.assertEqual(self.reel(env={"NAOS_FB_PAGE_ID": "999"}, http=h), 0)
        self.assertEqual(h.llamadas, [])
        t = "\n".join(self.out)
        self.assertIn("EN SECO", t)
        self.assertIn("upload_phase=START", t)
        self.assertNotIn("Link in bio", t)
        self.assertFalse(os.path.exists(self.fbcsv))

    def test_falta_page_id_de_naos(self):
        with self.assertRaisesRegex(fb.ErrorFb, "falta NAOS_FB_PAGE_ID"):
            self.reel(env={"DD_INSTAGRAM_TOKEN": TOKEN})
        with self.assertRaisesRegex(fb.ErrorFb, "falta NAOS_FB_PAGE_ID"):
            self.reel(env={"NAOS_FB_PAGE_ID": "  "}, verdad=True)

    def test_pagina_por_marca(self):
        self.assertEqual(fb.pagina_de("dd", {}), fb.dp.PAGINA_FB)
        self.assertEqual(fb.pagina_de("dd", {"DD_FB_PAGE_ID": "111"}), "111")
        self.assertEqual(fb.pagina_de("naos", {"NAOS_FB_PAGE_ID": "999", "DD_FB_PAGE_ID": "111"}), "999")
        with self.assertRaises(fb.ErrorFb):
            fb.pagina_de("otra", {})

    def test_no_mezcla_marcas(self):
        with self.assertRaisesRegex(fb.ErrorFb, "es de DD"):
            self.reel(slug="dd-algo")
        with self.assertRaisesRegex(fb.ErrorFb, "no es de DD"):
            self.reel(slug="naos-x", marca="dd", env={})

    def test_tres_fases_en_orden_y_libro(self):
        h = Http()
        self.assertEqual(self.reel(verdad=True, http=h), 0)
        g = h.graph()
        fases = [(l[0], l[2].get("upload_phase") if isinstance(l[2], dict) else None, l[1].split("//")[1].split("/")[0]) for l in g if l[0] == "POST"]
        self.assertEqual(fases, [("POST", "START", "graph.facebook.com"), ("POST", None, "rupload.facebook.com"), ("POST", "FINISH", "graph.facebook.com")])
        start, up, fin = [l for l in g if l[0] == "POST"]
        self.assertIn("/999/video_reels", start[1])
        self.assertEqual(up[3]["file_url"], VIDEO)
        self.assertEqual(up[3]["Authorization"], "OAuth " + TP)
        self.assertEqual(fin[2]["video_id"], "55")
        self.assertEqual(fin[2]["video_state"], "PUBLISHED")
        self.assertEqual(fin[2]["description"], "Texto.")
        fila = fb.leer_fb(self.fbcsv)
        self.assertEqual([(r["slug"], r["post_id"]) for r in fila], [("naos-x", "999_55")])
        self.assertNotIn(TOKEN, "\n".join(self.out))
        self.assertNotIn(TP, "\n".join(self.out))

    def test_reel_de_ha_sale_en_la_pagina_de_dd_con_etiqueta(self):
        cola = os.path.join(self.t, "cola")
        for slug, marca in (("ha-x", "mercury"), ("ha-naos", "naos")):
            os.makedirs(os.path.join(cola, slug))
            with open(os.path.join(cola, slug, "pieza.json"), "w") as f:
                json.dump({"marca": marca, "canales": ["reel"]}, f)
        video = VIDEO.replace("naos-x", "ha-x")
        texto = "Hook.\nMore explainers on YouTube: link in bio.\nDemo account."
        h = Http()
        self.assertEqual(fb.publicar_reel("ha-x", "dd", video, texto, False, {}, h, self.fbcsv, salida=self.out.append, cola=cola), 0)
        t = "\n".join(self.out)
        self.assertIn("is_ai_generated=true", t)
        self.assertNotIn("link in bio", t.lower())
        self.assertEqual(h.llamadas, [])
        for slug in ("ha-naos", "ha-nada", "naos-x"):
            with self.assertRaises(fb.ErrorFb):
                fb.publicar_reel(slug, "dd", video, texto, False, {}, h, self.fbcsv, salida=self.out.append, cola=cola)

    def test_no_dos_veces(self):
        self.reel(verdad=True)
        h = Http()
        with self.assertRaisesRegex(fb.ErrorFb, "ya está"):
            self.reel(verdad=True, http=h)
        self.assertEqual(h.llamadas, [])

    def test_tope_30_en_24h(self):
        ahora = dt.datetime(2026, 11, 14, 12, 0, 0, tzinfo=dt.timezone.utc)
        for i in range(30):
            fb.anotar_fb({"slug": f"p{i}", "post_id": str(i), "permalink": "u", "publicado_utc": "2026-11-14T06:00:00Z"}, self.fbcsv)
        h = Http()
        with self.assertRaisesRegex(fb.ErrorFb, "tope de 30"):
            self.reel(verdad=True, http=h, ahora_utc=ahora)
        self.assertEqual(h.llamadas, [])
        # 29 recientes + 1 de hace más de 24 h: cabe
        fb.anotar_fb({"slug": "viejo", "post_id": "v", "permalink": "u", "publicado_utc": "2026-11-12T06:00:00Z"}, self.fbcsv)
        self.assertEqual(fb.posts_ultimas_24h(self.fbcsv, ahora), 30)
        os.remove(self.fbcsv)
        for i in range(29):
            fb.anotar_fb({"slug": f"p{i}", "post_id": str(i), "permalink": "u", "publicado_utc": "2026-11-14T06:00:00Z"}, self.fbcsv)
        self.assertEqual(self.reel(verdad=True, ahora_utc=ahora), 0)

    def test_de_verdad_sin_token_o_video_muerto(self):
        h = Http()
        with self.assertRaisesRegex(fb.ErrorFb, "falta DD_INSTAGRAM_TOKEN"):
            self.reel(env={"NAOS_FB_PAGE_ID": "999"}, verdad=True, http=h)
        self.assertEqual(h.llamadas, [])

    def test_url_no_https(self):
        with self.assertRaisesRegex(fb.ErrorFb, "https"):
            fb.publicar_reel("naos-x", "naos", "http://x/y.mp4", "t", False, ENV_NAOS, Http(), self.fbcsv, salida=self.out.append)


class Sara(unittest.TestCase):
    """Reels de Sara Salazar (16-dic-2026): su Página, su token, slug sara-*, "sintetico": true, primero Instagram y la etiqueta de IA
    en FINISH (guía de Reels de Meta: is_ai_generated). Sin red: Http doble."""
    PAGINA = "1566111673246442"
    VID = "https://hardlypythonnmr.github.io/sara-media/assets/reels/sara-r1.mp4"
    ENV = {"SARA_INSTAGRAM_TOKEN": "EAAS-SARA-3", "SARA_PAGES_BASE": "https://hardlypythonnmr.github.io/sara-media"}

    def setUp(self):
        self.t = tempfile.mkdtemp()
        self.fbcsv = os.path.join(self.t, "fb.csv")
        self.cola = os.path.join(self.t, "cola")
        self.pub = os.path.join(self.t, "publicados.csv")
        self.out = []
        self.pieza("sara-r1")
        self.fila("sara-r1", "https://www.instagram.com/reel/ABC/")

    def tearDown(self):
        shutil.rmtree(self.t, ignore_errors=True)

    def pieza(self, slug, **k):
        os.makedirs(os.path.join(self.cola, slug), exist_ok=True)
        with open(os.path.join(self.cola, slug, "pieza.json"), "w") as f:
            json.dump(dict({"marca": "sara", "canales": ["reel"], "caption": "Hola", "sintetico": True}, **k), f)
        with open(os.path.join(self.cola, slug, "video.mp4"), "wb") as f:
            f.write(b"mp4-falso-" * 200)

    def fila(self, slug, url):
        filas = [r for r in fb.registro.leer(self.pub) if r["slug"] != slug]
        filas.append({"slug": slug, "canal": "reel", "version": "1", "aprobado_por": "mesa", "aprobado_utc": "2026-12-15T23:20:00Z",
                      "via": "mesa", "cita": "c", "hash": "h", "url_reel": url})
        fb.registro.escribir(filas, self.pub)

    def reel(self, slug="sara-r1", verdad=False, http=None, env=None, video=None, **k):
        return fb.publicar_reel(slug, "sara", video or self.VID, "Hola.\n\nLink in bio.", verdad, dict(self.ENV if env is None else env),
                                http or HttpSara(), self.fbcsv, salida=self.out.append, cola=self.cola, publicados=self.pub, **k)

    def test_seco_imprime_los_tres_pasos_y_la_etiqueta_sin_red(self):
        h = HttpSara()
        self.assertEqual(self.reel(http=h, archivo=os.path.join(self.cola, "sara-r1", "video.mp4")), 0)
        self.assertEqual(h.llamadas, [])
        t = "\n".join(self.out)
        self.assertIn(f"POST /{self.PAGINA}/video_reels  upload_phase=START", t)
        self.assertIn("file_url=" + self.VID, t)
        self.assertIn("upload_phase=FINISH", t)
        self.assertIn("is_ai_generated=true (v27.0)", t)
        self.assertIn("archivo local video.mp4", t)

    def test_de_verdad_con_su_token_su_pagina_y_la_etiqueta_en_finish(self):
        h = HttpSara()
        self.assertEqual(self.reel(verdad=True, http=h), 0)
        posts = [l for l in h.llamadas if l[0] == "POST"]
        start, up, fin, etq = posts
        self.assertIn(f"/v25.0/{self.PAGINA}/video_reels", start[1])
        self.assertEqual(start[2]["access_token"], TP)
        self.assertEqual(up[3]["file_url"], self.VID)
        self.assertIn(f"/v27.0/{self.PAGINA}/video_reels", fin[1])
        self.assertEqual((fin[2]["upload_phase"], fin[2]["is_ai_generated"], fin[2]["description"]), ("FINISH", "true", "Hola."))
        self.assertTrue(etq[1].endswith(f"/v27.0/{self.PAGINA}_55"))
        self.assertEqual(etq[2]["is_ai_generated"], "true")
        pagina_get = [l for l in h.llamadas if l[0] == "GET" and "fields=id%2Cname%2Caccess_token" in l[1]][0]
        self.assertIn("EAAS-SARA-3", pagina_get[1])  # her token, never the DD one
        self.assertEqual([(r["slug"], r["post_id"]) for r in fb.leer_fb(self.fbcsv)], [("sara-r1", f"{self.PAGINA}_55")])
        t = "\n".join(self.out)
        self.assertNotIn("EAAS-SARA-3", t)
        self.assertNotIn(TP, t)
        self.assertIn("confirmada", t)

    def test_sin_su_token_no_usa_el_de_dd(self):
        h = HttpSara()
        with self.assertRaisesRegex(fb.ErrorFb, "falta SARA_INSTAGRAM_TOKEN"):
            self.reel(verdad=True, http=h, env={"DD_INSTAGRAM_TOKEN": TOKEN, "SARA_PAGES_BASE": self.ENV["SARA_PAGES_BASE"]})
        self.assertEqual(h.llamadas, [])

    def test_si_la_etiqueta_no_se_confirma_queda_anotado_y_sale_1(self):
        h = HttpSara(etiqueta_falla=True)
        self.assertEqual(self.reel(verdad=True, http=h), 1)
        self.assertEqual([r["slug"] for r in fb.leer_fb(self.fbcsv)], ["sara-r1"])  # recorded: the catch-up never posts it twice
        self.assertTrue(any(l.startswith("  ERROR ETIQUETA-IA") for l in self.out), self.out)
        self.assertNotIn("EAAS-SARA-3", "\n".join(self.out))
        with self.assertRaisesRegex(fb.ErrorFb, "ya está"):
            self.reel(verdad=True)

    def test_si_meta_niega_solo_la_confirmacion_por_permiso_es_aviso_y_sale_0(self):
        h = HttpSara(etiqueta_falla="(#100) This app does not have the required permission for this endpoint")
        self.assertEqual(self.reel(verdad=True, http=h), 0)
        fin = [l for l in h.llamadas if isinstance(l[2], dict) and l[2].get("upload_phase") == "FINISH"][0]
        self.assertEqual(fin[2]["is_ai_generated"], "true")  # the label itself still travels in FINISH
        self.assertTrue(any(l.startswith("::warning::ETIQUETA-IA") for l in self.out), self.out)
        self.assertFalse(any("ERROR ETIQUETA-IA" in l for l in self.out), self.out)
        self.assertEqual([r["slug"] for r in fb.leer_fb(self.fbcsv)], ["sara-r1"])
        self.assertNotIn("EAAS-SARA-3", "\n".join(self.out))

    def test_finish_sin_post_id_avisa_y_no_adivina(self):
        h = HttpSara(post_id=False)
        self.assertEqual(self.reel(verdad=True, http=h), 0)
        self.assertEqual(len([l for l in h.llamadas if l[0] == "POST"]), 3)  # no edit call on a bare video id
        self.assertIn("FINISH no devolvió post_id", "\n".join(self.out))

    def test_url_muerta_sube_el_archivo_local(self):
        h = HttpSara(url_muerta=True)
        local = os.path.join(self.cola, "sara-r1", "video.mp4")
        self.assertEqual(self.reel(verdad=True, http=h, archivo=local), 0)
        up = [l for l in h.llamadas if "rupload" in l[1]][0]
        self.assertEqual(up[2], b"mp4-falso-" * 200)
        self.assertEqual((up[3]["offset"], up[3]["file_size"]), ("0", "2000"))
        self.assertNotIn("file_url", up[3])
        h = HttpSara(url_muerta=True)
        os.remove(self.fbcsv)
        with self.assertRaisesRegex(fb.ErrorFb, "no hay archivo local"):
            self.reel(verdad=True, http=h)
        with open(local, "wb") as f:
            f.write(b"version https://git-lfs.github.com/spec/v1\noid sha256:x\nsize 9\n")
        with self.assertRaisesRegex(fb.ErrorFb, "no hay archivo local"):
            self.reel(verdad=True, http=HttpSara(url_muerta=True), archivo=local)  # an LFS pointer is never uploaded

    def test_reglas_de_slug_pieza_e_instagram_primero(self):
        with self.assertRaisesRegex(fb.ErrorFb, "es de DD"):
            self.reel(slug="dd-x")
        self.pieza("otra-r")
        with self.assertRaisesRegex(fb.ErrorFb, "no empieza con sara-"):
            self.reel(slug="otra-r")
        self.pieza("sara-r2", sintetico=False)
        with self.assertRaisesRegex(fb.ErrorFb, "sintetico"):
            self.reel(slug="sara-r2")
        self.pieza("sara-r3", marca="mercury")
        with self.assertRaisesRegex(fb.ErrorFb, "no es de Sara"):
            self.reel(slug="sara-r3")
        self.pieza("sara-r4")
        self.fila("sara-r4", "")
        self.assertEqual(self.reel(slug="sara-r4"), 0)  # dry: says it would stop
        self.assertIn("aún no salió en Instagram", "\n".join(self.out))
        h = HttpSara()
        with self.assertRaisesRegex(fb.ErrorFb, "todavía no salió en Instagram"):
            self.reel(slug="sara-r4", verdad=True, http=h)
        self.assertEqual(h.llamadas, [])

    def test_el_video_sale_solo_de_su_sitio(self):
        with self.assertRaisesRegex(fb.ErrorFb, "otro canal"):
            self.reel(video="https://hardlypythonnmr.github.io/naos-site/assets/reels/sara-r1.mp4")
        with self.assertRaisesRegex(fb.ErrorFb, "otro canal"):
            self.reel(env=dict(self.ENV, DD_PAGES_BASE="https://x.github.io/dd"), video="https://x.github.io/dd/assets/reels/sara-r1.mp4")

    def test_cli_acepta_sara(self):
        with self.assertRaises(SystemExit):
            fb.main(["reel", "sara-r1", "--marca", "otra", "--video", self.VID, "--descripcion-archivo", "x"])
        self.assertIn("sara", fb.MARCAS)


class HttpSara(Http):
    def __init__(self, etiqueta_falla=False, post_id=True, url_muerta=False):
        super().__init__()
        self.etiqueta_falla, self.post_id, self.url_muerta = etiqueta_falla, post_id, url_muerta

    def __call__(self, metodo, url, datos=None, cab=None):
        if self.url_muerta and "github.io" in url:
            self.llamadas.append((metodo, url, datos, cab))
            raise fb.ErrorFb("HTTP 404 en GET " + url)
        if "graph.facebook.com" in url and metodo == "POST" and url.rstrip("/").endswith("_55"):
            self.llamadas.append((metodo, url, datos, cab))
            if self.etiqueta_falla:
                raise fb.ErrorFb("HTTP 400 en POST " + url + ": " + (self.etiqueta_falla if isinstance(self.etiqueta_falla, str) else "(#100) Invalid parameter")
                                  + " access_token=" + datos["access_token"])
            return 200, {"success": True}
        if "graph.facebook.com" in url and metodo == "POST" and isinstance(datos, dict) and datos.get("upload_phase") == "FINISH":
            self.llamadas.append((metodo, url, datos, cab))
            return 200, ({"success": True, "post_id": "1566111673246442_55"} if self.post_id else {"success": True})
        return super().__call__(metodo, url, datos, cab)


if __name__ == "__main__":
    unittest.main(verbosity=1)
