#!/usr/bin/env python3
"""Offline tests of despachar_una_vez.py: fixture YAML strings and a fake api, no network."""
import datetime as dt, os, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import despachar_una_vez as d  # noqa: E402

UTC = dt.timezone.utc


def yml(cron="38 16 18 12 *", hasta="2026-12-18T19:30:00Z"):
    h = ("hasta=$(date -u -d %s +%%s)" % hasta) if hasta else ""
    return 'on:\n  schedule:\n    - cron: "%s"\n  workflow_dispatch:\njobs:\n  x:\n    steps:\n      - run: |\n          ahora=$(date -u +%%s); %s\n' % (cron, h)


class Leer(unittest.TestCase):
    def test_parse(self):
        hora, hasta = d.leer(yml(), dt.datetime(2026, 12, 15, tzinfo=UTC))
        self.assertEqual(hora, dt.datetime(2026, 12, 18, 16, 38, tzinfo=UTC))
        self.assertEqual(hasta, dt.datetime(2026, 12, 18, 19, 30, tzinfo=UTC))

    def test_sin_hasta_ni_cron(self):
        self.assertEqual(d.leer(yml(hasta=None), dt.datetime(2026, 12, 15, tzinfo=UTC))[1], None)
        self.assertEqual(d.leer("on:\n  push:\n", dt.datetime(2026, 12, 15, tzinfo=UTC)), (None, None))

    def test_year_wrap(self):
        # cron 2 Jan read on 30 Dec is next year's (>300 days ahead is wrong, so only rewind when far): 15 Dec cron read on 2 Jan -> this year
        hora, _ = d.leer(yml("0 12 20 12 *"), dt.datetime(2027, 1, 2, tzinfo=UTC))
        self.assertEqual(hora.year, 2026)
        hora, _ = d.leer(yml("0 12 20 12 *"), dt.datetime(2026, 12, 15, tzinfo=UTC))
        self.assertEqual(hora.year, 2026)
        hora, _ = d.leer(yml("0 12 5 1 *"), dt.datetime(2026, 12, 15, tzinfo=UTC))  # far past in this year -> next year
        self.assertEqual(hora.year, 2027)
        hora, _ = d.leer(yml("0 12 30 12 *"), dt.datetime(2027, 1, 2, tzinfo=UTC))  # 362 days ahead -> rewound
        self.assertEqual(hora.year, 2026)


class Ventana(unittest.TestCase):
    now = dt.datetime(2026, 12, 18, 16, 10, tzinfo=UTC)
    hora = dt.datetime(2026, 12, 18, 16, 38, tzinfo=UTC)
    hasta = dt.datetime(2026, 12, 18, 19, 30, tzinfo=UTC)

    def test_due_tras_la_hora(self):
        self.assertTrue(d.veredicto(self.hora, self.hasta, self.hora + dt.timedelta(minutes=5), False)[0])

    def test_nunca_antes(self):
        self.assertFalse(d.veredicto(self.hora, self.hasta, self.now, False)[0])

    def test_no_aun(self):
        self.assertFalse(d.veredicto(self.hora, self.hasta, self.now - dt.timedelta(minutes=13), False)[0])

    def test_vencido(self):
        self.assertFalse(d.veredicto(self.hora, self.hasta, self.hasta, False)[0])

    def test_sin_hasta_usa_3h(self):
        self.assertTrue(d.veredicto(self.hora, None, self.hora + dt.timedelta(hours=2, minutes=59), False)[0])
        self.assertFalse(d.veredicto(self.hora, None, self.hora + dt.timedelta(hours=3), False)[0])

    def test_ya_corrio(self):
        self.assertFalse(d.veredicto(self.hora, self.hasta, self.now, True)[0])


class Vuelta(unittest.TestCase):
    now = dt.datetime(2026, 12, 18, 16, 45, tzinfo=UTC)

    def fake(self, n, corridos=(), dispatched=None):
        dispatched = [] if dispatched is None else dispatched
        wfs = [dict(id=i, path=".github/workflows/publicar-una-vez-w%02d.yml" % i, state="active") for i in range(n)]
        wfs.append(dict(id=900, path=".github/workflows/publicar.yml", state="active"))
        wfs.append(dict(id=901, path=".github/workflows/publicar-una-vez-off.yml", state="disabled_manually"))

        def api(args, metodo="GET"):
            u = args[0]
            if "/dispatches" in u:
                dispatched.append(int(u.split("/workflows/")[1].split("/")[0]))
                return {}
            if "/runs" in u:
                i = int(u.split("/workflows/")[1].split("/")[0])
                return {"total_count": 1 if i in corridos else 0}
            return {"workflows": wfs}
        return api, dispatched

    def test_seco_no_despacha(self):
        api, sent = self.fake(3)
        self.assertEqual(d.correr("o/r", ".", self.now, False, api, leer_archivo=lambda p: yml()), 3)
        self.assertEqual(sent, [])

    def test_ya_corrio_se_salta_y_solo_activos(self):
        api, sent = self.fake(3, corridos=(1,))
        d.correr("o/r", ".", self.now, True, api, leer_archivo=lambda p: yml())
        self.assertEqual(sorted(sent), [0, 2])

    def test_tope(self):
        api, sent = self.fake(20)
        n = d.correr("o/r", ".", self.now, True, api, leer_archivo=lambda p: yml())
        self.assertEqual((n, len(sent)), (12, 12))

    def test_vencido_no_despacha(self):
        api, sent = self.fake(2)
        d.correr("o/r", ".", self.now + dt.timedelta(days=1), True, api, leer_archivo=lambda p: yml())
        self.assertEqual(sent, [])


class Puntual(unittest.TestCase):
    def test_cada_una_a_su_minuto_y_nunca_antes(self):
        reloj = [dt.datetime(2026, 12, 18, 16, 10, tzinfo=UTC)]
        fin = dt.datetime(2026, 12, 18, 16, 37, tzinfo=UTC)
        horas = {1: "25 16", 2: "15 16", 3: "37 16", 4: "5 16", 5: "20 16", 6: "0 12"}  # 4 came due, 6 expired
        wfs = [dict(id=i, path=".github/workflows/publicar-una-vez-w%d.yml" % i, state="active") for i in horas]
        enviados = []

        def api(args, metodo="GET"):
            u = args[0]
            if "/dispatches" in u:
                enviados.append((int(u.split("/workflows/")[1].split("/")[0]), reloj[0].strftime("%H:%M")))
                return {}
            if "/runs" in u:
                return {"total_count": int("/workflows/5/" in u)}
            return {"workflows": wfs}

        def dormir(s):
            reloj[0] += dt.timedelta(seconds=s)

        n = d.puntuales("o/r", ".", fin, True, api, leer_archivo=lambda p: yml("%s 18 12 *" % horas[int(p.split("-w")[1].split(".")[0])], hasta=None if "-w6" in p else "2026-12-18T19:30:00Z"),
                        reloj=lambda: reloj[0], dormir=dormir)
        self.assertEqual((n, enviados, reloj[0]), (3, [(4, "16:10"), (2, "16:15"), (1, "16:25")], fin))


if __name__ == "__main__":
    unittest.main()
