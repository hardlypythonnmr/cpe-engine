#!/usr/bin/env python3
"""Dry tests of revisar_crons.py: reading a one-off file and the decision per cron. No network, no git."""
import datetime as dt, json, os, sys, tempfile, unittest
from unittest import mock

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
import publicar  # noqa: E402
import revisar_crons as rc  # noqa: E402

UTC = dt.timezone.utc
T = dt.datetime(2026, 12, 7, 14, 5, tzinfo=UTC)


def fila(slug="s", version="3", sale="2026-12-07T14:00:00Z", vence="2026-12-07T17:00:00Z", url_reel="", canal="reel"):
    return dict(slug=slug, canal=canal, version=version, aprobado_por="mesa", aprobado_utc="2026-12-04T12:34:59Z",
                via="mesa", hash="h", sale_utc=sale, vence_utc=vence, url_short="", url_reel=url_reel)


class Leer(unittest.TestCase):
    def test_lee_el_archivo_que_escribe_publicar(self):
        with tempfile.TemporaryDirectory() as d:
            ruta = os.path.join(d, "publicar-una-vez-dtt-x.yml")
            open(ruta, "w").write(publicar.yml_una_vez("dtt-x", "naos", ["instagram"], T))
            c = rc.leer_cron(ruta)
        self.assertEqual((c["slug"], c["hora"], c["canal"], c["donde"]), ("dtt-x", T, "naos", "instagram"))

    def test_archivo_raro(self):
        with tempfile.TemporaryDirectory() as d:
            ruta = os.path.join(d, "publicar-una-vez-y.yml")
            open(ruta, "w").write("name: y\n")
            self.assertIn("error", rc.leer_cron(ruta))


class Decidir(unittest.TestCase):
    def setUp(self):
        self.cola = tempfile.TemporaryDirectory()
        os.makedirs(os.path.join(self.cola.name, "s"))
        json.dump({"canales": ["short", "reel"]}, open(os.path.join(self.cola.name, "s", "pieza.json"), "w"))
        self.p = mock.patch.object(publicar, "COLA", self.cola.name)
        self.p.start()
        self.c = dict(slug="s", hora=T, canal="naos", donde="instagram")
        self.ok = lambda s, f: (None, {})
        self.libre = lambda s, v: ""
        self.quieto = lambda c, s: False

    def tearDown(self):
        self.p.stop()
        self.cola.cleanup()

    def dec(self, filas, ahora, compuerta=None, reclamo=None, en_curso=None):
        return rc.decidir(self.c, filas, ahora, compuerta or self.ok, reclamo or self.libre, en_curso or self.quieto)[0]

    def test_despacha_un_cron_que_no_salio(self):
        self.assertEqual(self.dec([fila()], T + dt.timedelta(minutes=30)), "despachar")

    def test_espera_15_minutos(self):
        self.assertEqual(self.dec([fila()], T + dt.timedelta(minutes=10)), "pendiente")

    def test_no_antes_de_la_hora_aprobada(self):
        # an old cron for a piece approved again for later: never sent before N's time
        self.assertEqual(self.dec([fila(sale="2026-12-07T18:00:00Z", vence="2026-12-07T21:00:00Z")],
                                  T + dt.timedelta(hours=1)), "pendiente")

    def test_vencida_no_despacha(self):
        self.assertEqual(self.dec([fila()], T + dt.timedelta(hours=4)), "vencida")

    def test_fuera_si_hay_enlace_de_esta_version(self):
        self.assertEqual(self.dec([fila(url_reel="https://www.instagram.com/reel/X/")], T + dt.timedelta(hours=4)), "fuera")

    def test_enlace_de_otra_version_no_cuenta(self):
        filas = [fila(version="2", url_reel="https://www.instagram.com/reel/X/"), fila()]
        self.assertEqual(self.dec(filas, T + dt.timedelta(minutes=30)), "despachar")

    def test_compuerta_manda(self):
        self.assertEqual(self.dec([fila()], T + dt.timedelta(minutes=30), compuerta=lambda s, f: ("hash", {})), "bloqueada")

    def test_respeta_el_reclamo(self):
        self.assertEqual(self.dec([fila()], T + dt.timedelta(minutes=30), reclamo=lambda s, v: "refs/tags/reel-claim/s-v3"),
                         "reclamada")

    def test_corrida_en_curso(self):
        self.assertEqual(self.dec([fila()], T + dt.timedelta(minutes=30), en_curso=lambda c, s: True), "en curso")

    def test_sin_lista_de_corridas_no_despacha(self):
        self.assertEqual(self.dec([fila()], T + dt.timedelta(minutes=30), en_curso=lambda c, s: None), "despachar?")

    def test_solo_naos_instagram(self):
        self.c["canal"] = "deedee"
        self.assertEqual(self.dec([fila()], T + dt.timedelta(minutes=30)), "fuera de alcance")

    def test_orden_de_despacho(self):
        self.assertEqual(" ".join(rc.despacho("s")),
                         "gh api -X POST repos/hardlypythonnmr/cpe-engine/actions/workflows/publicar.yml/dispatches -f ref=main "
                         "-f inputs[slug]=s -f inputs[canal]=naos -f inputs[donde]=instagram -f inputs[cuando]=now "
                         "-f inputs[modo]=publicar -f inputs[seco]=false")


if __name__ == "__main__":
    unittest.main()
