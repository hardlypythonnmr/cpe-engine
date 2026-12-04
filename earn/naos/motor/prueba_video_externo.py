#!/usr/bin/env python3
"""prueba_video_externo.py: a YouTube-only piece whose video lives outside git (pieza.json `video_externo`, 4-dic-2026).

The almanac long is 3.4 GB: over GitHub's 100 MB per file, so it cannot sit in cola/aprobar/<slug>/. These tests check:
the field is refused unless it is an absolute path on a piece with canales ["short"]; preparar and the gate hash the bytes
of that file (one streamed read); the line sends it to YouTube from the session only, and refuses the Action, Instagram
and Facebook with a clear reason; accion_reel.py refuses it too. No network, no secrets; every file is temporary.
"""
import contextlib, datetime as dt, io, json, os, shutil, subprocess, sys, unittest
from unittest import mock

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(AQUI, "aprobar"))
sys.path.insert(0, os.path.join(AQUI, "instagram"))
sys.path.insert(0, AQUI)
import prueba_publicar as pp  # noqa: E402  (its Linea base: temp queue, mesa rows, the real gate)

aprobar, registro, publicar = pp.aprobar, pp.registro, pp.publicar
SLUG = "largo-fuera"


class Externo(pp.Linea):
    """The base piece `cierre` stays; a second piece SLUG keeps its mp4 in a folder outside the queue and is approved via mesa."""

    def setUp(self):
        super().setUp()
        self.fuera = os.path.join(self.tmp.name, "fuera")
        os.makedirs(self.fuera)
        self.video = os.path.join(self.fuera, "largo.mp4")
        d = pp.pa.pieza_falsa(self.cola, SLUG)
        shutil.move(os.path.join(d, "video.mp4"), self.video)
        self.pieza = os.path.join(d, "pieza.json")
        self.editar(canales=["short"], formato="largo", familia="slowtv", video_externo=self.video)
        with contextlib.redirect_stdout(io.StringIO()):
            self.e = aprobar.preparar(SLUG, self.cola)
            aprobar.aprobar_mesa(slug=SLUG, decision="aprobar", hash_contenido=self.e["hash_contenido"], cita=self.CITA,
                                 decidido_utc=registro.a_utc(registro.ahora() - dt.timedelta(minutes=1)), version=1, cola=self.cola)

    def editar(self, **kw):
        with open(self.pieza, encoding="utf-8") as f:
            p = json.load(f)
        p.update(kw)
        with open(self.pieza, "w", encoding="utf-8") as f:
            json.dump(p, f)

    def plan_ext(self, entorno=None, **kw):
        kw.setdefault("slug", SLUG)
        kw.setdefault("donde", "youtube")
        kw.setdefault("modo", "programar")
        return self.plan(entorno=entorno, **kw)


class TestCampo(Externo):
    def test_ruta_video_elige_el_externo_o_la_carpeta(self):
        self.assertEqual(registro.ruta_video({"video_externo": "/x/y.mp4"}, "/c"), "/x/y.mp4")
        self.assertEqual(registro.ruta_video({"video": "v.mp4"}, "/c"), os.path.join("/c", "v.mp4"))
        self.assertEqual(registro.ruta_video({}, "/c"), os.path.join("/c", "video.mp4"))

    def test_cargar_rechaza_ruta_relativa_y_otros_canales(self):
        for campos, texto in (({"video_externo": "largo.mp4"}, "absolute path"), ({"video_externo": ""}, "absolute path"),
                              ({"canales": ["short", "reel"]}, "YouTube only"), ({"canales": ["reel"]}, "YouTube only")):
            self.editar(canales=["short"], video_externo=self.video)
            self.editar(**campos)
            with self.assertRaises(SystemExit) as cm:
                aprobar.cargar(SLUG, self.cola)
            self.assertIn(texto, str(cm.exception), campos)

    def test_sin_el_campo_todo_igual(self):
        self.assertEqual(registro.falla_video_externo({"canales": ["short", "reel"]}), "")


class TestHuella(Externo):
    def test_preparar_hashea_los_bytes_del_archivo_de_afuera(self):
        p = aprobar.cargar(SLUG, self.cola)
        portada = os.path.join(self.cola, SLUG, "portada.jpg")
        self.assertEqual(self.e["hashes"]["short"], registro.hash_canal("short", self.video, p["descripcion"], p["titulo"], portada))
        self.assertEqual(self.e["canales"], ["short"])
        self.assertFalse(os.path.exists(os.path.join(self.cola, SLUG, "video.mp4")))  # nothing was copied into the queue

    def test_una_sola_lectura_del_video(self):
        real, leidos = registro.sha_archivo, []
        def contar(ruta, *a, **k):
            leidos.append(ruta)
            return real(ruta, *a, **k)
        with mock.patch.object(registro, "sha_archivo", contar):
            aprobar.huellas(aprobar.cargar(SLUG, self.cola), self.cola)
        self.assertEqual(leidos.count(self.video), 1)

    def test_otro_byte_cambia_la_huella_y_la_compuerta_para(self):
        with open(self.video, "ab") as f:
            f.write(b"x")
        razon, _ = publicar.compuerta_real(SLUG, "short", self.cola, self.csv)
        self.assertTrue(razon)

    def test_sin_el_archivo_lo_dice_y_no_toca_git(self):
        os.remove(self.video)
        with mock.patch.object(registro, "materializar") as mat, self.assertRaises(SystemExit) as cm:
            aprobar.huellas(aprobar.cargar(SLUG, self.cola), self.cola)
        self.assertIn("no está en esta máquina", str(cm.exception))
        mat.assert_not_called()
        self.assertFalse(os.path.exists(self.video))


class TestLinea(Externo):
    def test_youtube_desde_la_sesion_pasa_y_sube_el_archivo_de_afuera(self):
        plan = self.plan_ext()
        self.assertEqual(plan.fallas, [])
        yt = self.argvs(plan)[0]
        self.assertTrue(yt[1].endswith("youtube/subir.py"))
        self.assertEqual(yt[2], self.video)
        self.assertEqual(yt[yt.index("--publicar-en") + 1], self.e["sale_utc"])

    def test_el_seco_de_subir_py_da_la_aprobacion_en_regla(self):
        yt = self.argvs(self.plan_ext())[0]
        entorno = {"PATH": os.environ.get("PATH", ""), "HOME": self.tmp.name, "NAOS_PUBLICADOS": self.csv, "NAOS_COLA": self.cola,
                   "NAOS_CUOTA_YT": os.path.join(self.tmp.name, "cuota.csv"), "HTTPS_PROXY": "http://127.0.0.1:9"}
        p = subprocess.run(yt, capture_output=True, text=True, env=entorno, cwd=self.tmp.name, timeout=120)
        self.assertEqual(p.returncode, 0, p.stderr[-500:])
        self.assertIn("aprobación de N: en regla", p.stdout)
        self.assertIn("formato: largo", p.stdout)

    def test_instagram_y_facebook_se_niegan(self):
        for donde in ("youtube,instagram", "instagram", "facebook"):
            plan = self.plan_ext(donde=donde, modo="publicar")
            fallas = [f for f in plan.fallas if f.startswith("video externo:")]
            self.assertEqual(len(fallas), 1, (donde, plan.fallas))
            self.assertIn("lives outside git", fallas[0])
            self.assertIn("Only --donde youtube", fallas[0])

    def test_la_action_se_niega(self):
        plan = self.plan_ext(entorno=dict(pp.LLAVES, GITHUB_ACTIONS="true"))
        self.assertTrue(any(f.startswith("video externo:") and "the Action only has the repo" in f for f in plan.fallas), plan.fallas)

    def test_sin_llaves_de_youtube_no_despacha_a_la_action(self):
        entorno = {k: v for k, v in pp.LLAVES.items() if not k.startswith("GOOGLE_OAUTH")}
        plan = publicar.planear(pp.args(slug=SLUG, donde="youtube", modo="programar"), self.reg, entorno, cola=self.cola,
                                publicados=self.csv, trabajo=self.trabajo, rutear=True)
        self.assertTrue(any(f.startswith("video externo:") and "no YouTube keys" in f for f in plan.fallas), plan.fallas)
        ejecutar = mock.Mock()
        rc, out = self.correr(plan, ejecutar=ejecutar, reclamar=mock.Mock())
        self.assertEqual(rc, 3)
        ejecutar.assert_not_called()

    def test_una_pieza_normal_no_cambia(self):
        plan = self.plan(slug="cierre")
        self.assertEqual(plan.fallas, [])
        self.assertTrue(self.argvs(plan)[0][2].endswith(os.path.join("cierre", "video.mp4")))


class TestAccionReel(Externo):
    def test_accion_reel_se_niega(self):
        import accion_reel
        with self.assertRaises(SystemExit) as cm:
            accion_reel.datos(SLUG, os.path.join(self.tmp.name, "ig"), cola=self.cola, ruta=self.csv)
        self.assertIn("video_externo", str(cm.exception))


if __name__ == "__main__":
    unittest.main()
