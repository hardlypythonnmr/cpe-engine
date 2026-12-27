"""NAOS posts by NAOS_FB_TOKEN only when INSTAGRAM_TOKEN answers code 190. No network."""
import os
import unittest
from unittest import mock

import ig


def error(code):
    return ig.ErrorMeta(400, code, 0, "OAuthException", "x", "INVALIDADO")


class Respaldo(unittest.TestCase):
    def setUp(self):
        ig.usar_marca("naos")
        self.addCleanup(ig.usar_marca, "naos")

    def correr(self, efecto, llave="T"):
        with mock.patch.dict(os.environ, {"NAOS_FB_TOKEN": llave}), \
                mock.patch.object(ig, "llamar_crudo", side_effect=efecto) as m:
            return ig.respaldo_naos(), ig.MARCA, m.call_count

    def test_code_190_pasa_a_la_otra_llave(self):
        self.assertEqual(self.correr(error(190)), (True, "naos-fb", 1))

    def test_llave_viva_no_cambia(self):
        self.assertEqual(self.correr(lambda *a, **k: {"user_id": "1"}), (False, "naos", 1))

    def test_otro_error_no_cambia(self):
        self.assertEqual(self.correr(error(4)), (False, "naos", 1))
        self.assertEqual(self.correr(OSError("red")), (False, "naos", 1))

    def test_sin_la_otra_llave_no_pregunta(self):
        self.assertEqual(self.correr(error(190), llave=""), (False, "naos", 0))

    def test_otra_marca_nunca(self):
        ig.usar_marca("sara")
        self.assertEqual(self.correr(error(190)), (False, "sara", 0))

    def test_main_publicar_usa_la_otra_llave_y_salud_no(self):
        for argv, marca in ((["ig.py", "publicar", "x", "1", "--ok", "si", "--archivo", "v.mp4", "--caption", "c"], "naos-fb"),
                            (["ig.py", "salud"], "naos")):
            visto = []
            def parar(*a, **k):
                visto.append(ig.MARCA)
                raise SystemExit(0)
            with mock.patch.dict(os.environ, {"NAOS_FB_TOKEN": "T", "NAOS_IG_VIA": ""}), mock.patch("sys.argv", argv), \
                    mock.patch.object(ig, "marca_de_slug", return_value="naos"), \
                    mock.patch.object(ig, "llamar_crudo", side_effect=error(190)), \
                    mock.patch.object(ig, "leer_caption", side_effect=parar), mock.patch.object(ig, "salud", side_effect=parar, create=True), \
                    mock.patch.object(ig, "token", side_effect=lambda: "T"):
                with self.assertRaises(SystemExit):
                    ig.main()
            self.assertEqual(visto[:1], [marca], argv[1])


if __name__ == "__main__":
    unittest.main()
