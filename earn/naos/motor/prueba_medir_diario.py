#!/usr/bin/env python3
"""prueba_medir_diario.py: dry tests of the one daily read (medir_diario.py and .github/workflows/medir.yml). Stdlib + pyyaml.

No network and no secrets: the command runner is a fake. What is checked: every channel is read with read-only commands
only, ids come from canales.json, the workflow has one short daily job off the busy hours, never posts or comments, and
commits only measurement files.
"""
import contextlib, csv, datetime as dt, io, os, re, subprocess, sys, tempfile, unittest
from unittest import mock

import yaml

AQUI = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(AQUI, "..", "..", ".."))
sys.path.insert(0, AQUI)
import medir_diario  # noqa: E402
import publicar  # noqa: E402

FLUJO = os.path.join(REPO, ".github", "workflows", "medir.yml")


class TestOrdenes(unittest.TestCase):
    def setUp(self):
        self.reg = publicar.cargar_registro()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.salud = os.path.join(self.tmp.name, "salud.csv")

    def correr(self, argv, ejecutar):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = medir_diario.main(argv, ejecutar=ejecutar, reg=self.reg, entorno={"DD_INSTAGRAM_TOKEN": "x"}, salud=self.salud,
                                   ahora=dt.datetime(2026, 11, 26, 18, 47, tzinfo=dt.timezone.utc))
        return rc, out.getvalue()

    def test_solo_lecturas_de_los_tres_canales(self):
        ords = medir_diario.ordenes(self.reg)
        self.assertEqual([(c, q) for c, q, _ in ords], [(c, q) for c in ("naos", "deedee", "sara") for q in ("medir", "salud")])
        for _, q, argv in ords:
            guion = os.path.relpath(argv[1], AQUI)
            self.assertIn(guion, ("medir.py", os.path.join("instagram", "ig.py")))
            if guion.endswith("ig.py"):
                self.assertEqual(argv[-1], "salud")  # the only ig.py order here: read-only
        self.assertEqual([a[3] for _, _, a in ords], ["naos", "naos", "mercury", "mercury", "sara", "sara"])
        self.assertEqual([a[4:] for _, q, a in ords if q == "medir"], [[], [], ["--dias", "7", "--historias-h", "24"]])
        self.assertTrue(all("--seco" in a for _, q, a in medir_diario.ordenes(self.reg, seco=True) if q == "medir"))

    def test_un_canal_con_medir_false_no_entra_en_la_lectura_del_dia(self):
        reg = {k: dict(v) for k, v in self.reg.items()}
        reg["sara"]["medir"] = False
        self.assertNotIn("sara", {c for c, _, _ in medir_diario.ordenes(reg)})

    def test_los_ids_salen_de_canales_json(self):
        vistos = []
        self.correr([], lambda argv, e: vistos.append((argv, e)) or (0, "OK: valid token\n"))
        dd = [e for a, e in vistos if "mercury" in a][0]
        self.assertEqual(dd["MERCURY_INSTAGRAM_USER_ID"], self.reg["deedee"]["plataformas"]["instagram"]["user_id"])
        self.assertEqual(dd["DD_FB_PAGE_ID"], self.reg["deedee"]["plataformas"]["facebook"]["pagina_id"])
        self.assertEqual(dd["MERCURY_INSTAGRAM_TOKEN"], "x")  # DD_* reaches the engine's MERCURY_* names

    def test_una_falla_pone_rojo_despues_de_leer_todo_y_anota_la_salud(self):
        def ejecutar(argv, e):
            if argv[-1] == "salud" and "mercury" in argv:
                return 1, "FAIL: the token is for @otra\n"
            return 0, "OK: valid token, @naos.v3\n"
        rc, out = self.correr([], ejecutar)
        self.assertEqual(rc, 1)
        self.assertIn("deedee salud", out)
        filas = list(csv.DictReader(open(self.salud, encoding="utf-8")))
        self.assertEqual([(f["canal"], f["resultado"]) for f in filas], [("naos", "OK"), ("deedee", "FAIL"), ("sara", "OK")])
        self.assertEqual(filas[1]["detalle"], "FAIL: the token is for @otra")

    def test_un_canal_lento_falla_solo_y_no_tumba_a_los_de_despues(self):
        with mock.patch.object(medir_diario.subprocess, "run", side_effect=subprocess.TimeoutExpired("medir.py", 240)):
            self.assertEqual(medir_diario.correr_orden(["medir.py"], {}), (1, "FAIL: no answer after 240 s"))

    def test_en_seco_no_escribe(self):
        rc, _ = self.correr(["--seco"], lambda argv, e: (0, "OK\n"))
        self.assertEqual(rc, 0)
        self.assertFalse(os.path.exists(self.salud))


class TestFlujo(unittest.TestCase):
    def setUp(self):
        self.fuente = open(FLUJO, encoding="utf-8").read()
        self.wf = yaml.safe_load(self.fuente)

    def test_cuatro_lecturas_al_dia_fuera_de_las_horas_y_fuera_de_la_hora_en_punto(self):
        on = self.wf[True]
        self.assertEqual(set(on), {"schedule", "workflow_dispatch"})
        self.assertEqual(len(on["schedule"]), 1)
        minuto, hora, dia, mes, semana = on["schedule"][0]["cron"].split()
        self.assertEqual((dia, mes, semana), ("*", "*", "*"))
        self.assertTrue(minuto.isdigit() and int(minuto) not in (0, 30))
        horas = [int(h) for h in hora.split(",")]  # four a day since 24 Dec 2026
        self.assertEqual(len(horas), 4)
        self.assertFalse([h for h in horas if 11 <= h <= 16])
        self.assertIs(on["workflow_dispatch"]["inputs"]["seco"]["default"], True)

    def test_un_trabajo_corto_que_solo_lee_y_solo_guarda_medicion(self):
        self.assertEqual(self.wf["permissions"], {"contents": "write"})
        self.assertEqual(list(self.wf["jobs"]), ["medir"])
        job = self.wf["jobs"]["medir"]
        self.assertLessEqual(job["timeout-minutes"], 10)
        codigo = "\n".join(l.split(" #")[0] for l in self.fuente.splitlines() if not l.lstrip().startswith("#"))
        for prohibido in ("gh issue", "gh workflow run", "gh pr", "publicar.py", "subir.py", "accion_reel", "fb_pagina.py",
                          "comment", "fijar.py", "refrescar", "--de-verdad"):
            self.assertNotIn(prohibido.lower(), codigo.lower(), prohibido)
        guardar = job["steps"][-1]["run"]
        rutas = re.findall(r"earn/\S+", guardar.split("done")[0])
        self.assertTrue(rutas)
        self.assertTrue(all(r.startswith("earn/naos/medicion/") for r in rutas), rutas)
        self.assertNotIn("git add -A", guardar)
        self.assertNotIn("git add .", guardar)

    def test_los_secretos_son_los_nombres_de_canales_json(self):
        reg = publicar.cargar_registro()
        nombres = {n for c in reg.values() for p in c["plataformas"].values() for n in p.get("secretos", []) + p.get("opcionales", [])}
        usados = set(re.findall(r"secrets\.([A-Z0-9_]+)", self.fuente))
        self.assertTrue(usados)
        self.assertLessEqual(usados - {"DD_YOUTUBE_API_KEY"}, nombres)
        self.assertNotIn("GITHUB_TOKEN", usados)

    def test_sara_entra_con_su_llave_y_se_guarda_su_carpeta(self):
        job = self.wf["jobs"]["medir"]
        leer = next(p for p in job["steps"] if p.get("id") == "leer")
        self.assertEqual(leer["env"]["SARA_INSTAGRAM_TOKEN"], "${{ secrets.SARA_INSTAGRAM_TOKEN }}")
        self.assertIn("earn/naos/medicion/sara", job["steps"][-1]["run"].split())

    def test_los_flujos_viejos_quedaron_en_el_archivo(self):
        vivos = os.listdir(os.path.dirname(FLUJO))
        self.assertNotIn("dd-medir.yml", vivos)
        self.assertNotIn("naos-ig-salud.yml", vivos)
        archivo = os.path.join(REPO, "archive", "github-workflows")
        self.assertTrue(os.path.exists(os.path.join(archivo, "dd-medir.yml")))
        self.assertTrue(os.path.exists(os.path.join(archivo, "naos-ig-salud.yml")))


if __name__ == "__main__":
    unittest.main()
