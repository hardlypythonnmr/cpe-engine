"""Tests of the Reel covers (portadas.py) and of the two places that use them. No network: `abrir` and `correr` are stand-ins."""
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
import accion_reel  # noqa: E402
import portadas  # noqa: E402

JPG = b"\xff\xd8\xff\xe0\x00\x04ab\xff\xc0\x00\x11\x08" + (1920).to_bytes(2, "big") + (1080).to_bytes(2, "big") + b"\x03" + b"\x00" * 20
CITA = "make the Reel covers match · N"


def sirve(datos):
    return lambda url: io.BytesIO(datos)


def cae(url):
    raise OSError("down")


class Portadas(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.d = os.path.join(self.t.name, "uno")
        os.makedirs(self.d)
        open(os.path.join(self.d, portadas.ARCHIVO), "wb").write(JPG)
        self.ruta = os.path.join(self.t.name, "portadas.json")
        self.anota({"uno": {"sha256": portadas.sha_de(JPG), "cita": CITA}})

    def tearDown(self):
        self.t.cleanup()

    def anota(self, d):
        json.dump(d, open(self.ruta, "w"))

    def para(self, abrir, slug="uno"):
        with contextlib.redirect_stdout(io.StringIO()):
            return portadas.para(slug, self.d, self.ruta, "https://x/a.jpg", abrir)

    def test_the_approved_picture_travels(self):
        self.assertEqual(self.para(sirve(JPG)), "https://x/a.jpg")

    def test_anything_else_does_not(self):
        self.assertEqual(self.para(sirve(JPG + b"x")), "")            # the address serves another picture
        self.assertEqual(self.para(cae), "")                          # it does not answer
        self.assertEqual(self.para(sirve(JPG), "dos"), "")            # nobody approved it
        open(os.path.join(self.d, portadas.ARCHIVO), "wb").write(JPG + b"x")
        self.assertEqual(self.para(sirve(JPG + b"x")), "")            # the file changed after the approval
        os.remove(os.path.join(self.d, portadas.ARCHIVO))
        self.assertEqual(self.para(sirve(JPG)), "")
        self.anota({"uno": {"sha256": portadas.sha_de(JPG), "cita": " "}})
        self.assertIsNone(portadas.aprobada("uno", self.ruta))        # a row without N's words is no approval

    def test_the_gate_of_ig(self):
        portadas.exigir("uno", "https://x/a.jpg", self.ruta, sirve(JPG))
        for slug, abrir in (("uno", sirve(b"other")), ("uno", cae), ("dos", sirve(JPG))):
            with self.assertRaises(SystemExit):
                portadas.exigir(slug, "https://x/a.jpg", self.ruta, abrir)

    def test_the_size(self):
        self.assertEqual(portadas.fallas(JPG), "")
        self.assertTrue(portadas.fallas(JPG.replace((1920).to_bytes(2, "big"), (1080).to_bytes(2, "big"), 1)))
        self.assertTrue(portadas.fallas(b"\x89PNG"))
        self.assertTrue(portadas.fallas(JPG + b"0" * portadas.TOPE))

    def test_the_address(self):
        u = portadas.direccion("uno", "o/r", "a" * 40)
        self.assertEqual(u, "https://raw.githubusercontent.com/o/r/" + "a" * 40 + "/earn/naos/cola/aprobar/uno/portada-ig.jpg")
        self.assertEqual(portadas.direccion("uno", "", "a" * 40), "")


class Publicar(unittest.TestCase):
    """accion_reel.publicar: with the cover, and without it when Meta refuses."""
    def corre(self, url, responde):
        vistas, viejos = [], {k: getattr(accion_reel, k) for k in ("correr", "audio_para_publicar", "via_audio", "con_ia", "en_grid", "anotar_audio")}
        para, vig, leer = portadas.para, accion_reel.registro.vigente, accion_reel.registro.leer

        def correr(args, log=None):
            vistas.append(args)
            return (0, "1: PUBLISHED") if args[1] == "publicar" else responde(args)
        try:
            accion_reel.correr = correr
            accion_reel.audio_para_publicar = lambda s: ("propio", [])
            accion_reel.via_audio = lambda s, a: ""
            accion_reel.con_ia = lambda s: ["--ia"]
            accion_reel.en_grid = lambda s: ["--con-feed"]
            accion_reel.anotar_audio = lambda i, r: None
            portadas.para = lambda s, c: url
            accion_reel.registro.leer = lambda r=None: []
            accion_reel.registro.vigente = lambda s, c, f: {"url_reel": "https://i/r", "contenedor": "1", "media_id": "2", "publicado_utc": "x"}
            with tempfile.TemporaryDirectory() as d, contextlib.redirect_stdout(io.StringIO()) as o:
                accion_reel.publicar({"slug": "uno", "video_url": "https://v", "video": os.path.join(d, "video.mp4"), "titulo": "T", "short_url": "",
                                      "cita": "si", "version": 1}, d)
        finally:
            for k, v in viejos.items():
                setattr(accion_reel, k, v)
            portadas.para, accion_reel.registro.vigente, accion_reel.registro.leer = para, vig, leer
        return vistas, o.getvalue()

    def test_with_the_cover(self):
        v, o = self.corre("https://x/a.jpg", lambda a: (0, "1: FINISHED"))
        self.assertEqual([x[1] for x in v], ["preparar", "publicar"])
        self.assertEqual(v[0][v[0].index("--portada-url") + 1], "https://x/a.jpg")
        self.assertIn("carries its approved cover", o)

    def test_meta_refuses_the_cover(self):
        v, o = self.corre("https://x/a.jpg", lambda a: (1, "error") if "--portada-url" in a else (0, "1: FINISHED"))
        self.assertEqual([x[1] for x in v], ["preparar", "preparar", "publicar"])
        self.assertNotIn("--portada-url", v[1])
        self.assertIn("PORTADA-FALLBACK", o)

    def test_no_cover_is_as_before(self):
        v, o = self.corre("", lambda a: (0, "1: FINISHED"))
        self.assertEqual([x[1] for x in v], ["preparar", "publicar"])
        self.assertNotIn("--portada-url", v[0])
        self.assertNotIn("PORTADA", o)


if __name__ == "__main__":
    unittest.main()
