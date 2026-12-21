#!/usr/bin/env python3
"""Dry tests of revisar_crons.py: reading a one-off file and the decision per cron. No network: the claim tests (B1) fake
gh and run git only against a local bare remote, with the line's own accion_reel.reclamar."""
import datetime as dt, json, os, subprocess, sys, tempfile, unittest
from unittest import mock

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
import publicar  # noqa: E402
import revisar_crons as rc  # noqa: E402
import accion_reel as ar  # noqa: E402  (publicar puts instagram/ on the path)
import registro  # noqa: E402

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

    # B1: a claim counts as free only with the proof of reclamo_muerto; without it, as before, it holds
    def decide_b1(self, filas, muerto, en_curso=None):
        return rc.decidir(self.c, filas, T + dt.timedelta(minutes=30), self.ok, lambda s, v: "refs/tags/reel-claim/s-v3",
                          en_curso or self.quieto, muerto)

    def test_un_reclamo_probado_muerto_se_despacha(self):
        estado, detalle = self.decide_b1([fila()], lambda s, v, r, a: (True, "run 1 ended, saved to main and left no link"))
        self.assertEqual(estado, "despachar")
        self.assertIn("refs/tags/reel-claim/s-v3 is free: run 1 ended", detalle)

    def test_un_reclamo_sin_prueba_sigue_reclamado(self):
        estado, detalle = self.decide_b1([fila()], lambda s, v, r, a: (False, "run 1 is not over"))
        self.assertEqual(estado, "reclamada")
        self.assertIn("run 1 is not over", detalle)

    def test_un_reclamo_libre_con_otra_corrida_viva_no_se_despacha(self):
        libre = lambda s, v, r, a: (True, "run 1 ended")
        self.assertEqual(self.decide_b1([fila()], libre, en_curso=lambda c, s: True)[0], "en curso")
        self.assertEqual(self.decide_b1([fila()], libre, en_curso=lambda c, s: None)[0], "despachar?")  # runs unread: not sent

    def test_con_enlace_no_se_mira_el_reclamo(self):
        def nunca(*a):
            raise AssertionError("a piece that is out never reaches the claim")
        self.assertEqual(self.decide_b1([fila(url_reel="https://www.instagram.com/reel/X/")], nunca)[0], "fuera")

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


def guardar_json(ruta, d):
    with open(ruta, "w", encoding="utf-8") as f:
        json.dump(d, f)


def trabajos(status="completed", guardar="success", linea="failure"):
    """The jobs answer of publicar.yml for one run (gh api actions/runs/<id>/jobs), with the two steps that matter."""
    pasos = [{"name": "The line", "status": status, "conclusion": linea if status == "completed" else None}]
    if guardar is not None:
        pasos.append({"name": "Save to main (publicados.csv, estado.json, contenedores.json, the ledger)", "status": status,
                      "conclusion": guardar if status == "completed" else None})
    return {"total_count": 1, "jobs": [{"name": "linea", "status": status, "conclusion": linea if status == "completed" else None,
                                        "steps": pasos}]}


class Pieza(unittest.TestCase):
    """A temporary queue with piece s (v3, aprobado) and an empty publicados.csv on disk."""
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        cola = os.path.join(self.t.name, "cola")
        os.makedirs(os.path.join(cola, "s"))
        guardar_json(os.path.join(cola, "s", "pieza.json"), {"canales": ["reel"]})
        self.estado = os.path.join(cola, "s", "estado.json")
        guardar_json(self.estado, {"slug": "s", "version": 3, "estado": "aprobado"})
        self.csv = os.path.join(self.t.name, "publicados.csv")
        for p in (mock.patch.object(publicar, "COLA", cola), mock.patch.object(rc, "PUBLICADOS", self.csv)):
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(self.t.cleanup)


class ReclamoMuerto(Pieza):
    """B1, the proof itself (rc.reclamo_muerto) against fake git ls-remote and gh answers."""
    SHA = "a" * 40
    AHORA = dt.datetime(2026, 12, 15, 16, 0, tzinfo=UTC)

    def setUp(self):
        super().setUp()
        self.refs = {"refs/tags/reel-claim/s-v3": self.SHA}
        self.commits = {self.SHA: {"committer": {"date": "2026-12-15T15:00:00Z"},
                                   "message": "reclamo s v3 corrida 111 2026-12-15T15:00:00Z 0a1b2c3d4e5f"}}
        self.runs = {"111": trabajos()}
        self.llamadas = []
        p = mock.patch.object(rc, "sh", self.sh)
        p.start()
        self.addCleanup(p.stop)

    def sh(self, argv, **kw):
        self.llamadas.append(argv)
        if argv[:2] == ["gh", "api"]:
            ruta = argv[2]
            if "/git/commits/" in ruta and ruta.rsplit("/", 1)[1] in self.commits:
                return subprocess.CompletedProcess(argv, 0, json.dumps(self.commits[ruta.rsplit("/", 1)[1]]), "")
            if ruta.endswith("/jobs") and ruta.split("/")[-2] in self.runs:
                return subprocess.CompletedProcess(argv, 0, json.dumps(self.runs[ruta.split("/")[-2]]), "")
            return subprocess.CompletedProcess(argv, 1, "", "gh: HTTP 403")
        if "ls-remote" in argv:
            ref = argv[-1]
            return subprocess.CompletedProcess(argv, 0, f"{self.refs[ref]}\t{ref}\n" if ref in self.refs else "", "")
        raise AssertionError(f"unexpected command {argv}")

    def libre(self, refs="refs/tags/reel-claim/s-v3", ahora=None):
        return rc.reclamo_muerto("s", "3", refs, ahora or self.AHORA)

    def test_viejo_de_una_corrida_terminada_que_guardo_esta_libre(self):
        ok, por_que = self.libre()
        self.assertTrue(ok, por_que)
        self.assertIn("run 111 ended, saved to main and left no link; claim 60 min old", por_que)

    def test_un_reclamo_de_menos_de_20_minutos_no(self):
        ok, por_que = self.libre(ahora=dt.datetime(2026, 12, 15, 15, 19, tzinfo=UTC))
        self.assertFalse(ok)
        self.assertIn("19 min old", por_que)

    def test_si_la_corrida_sigue_viva_no(self):
        self.runs["111"] = trabajos(status="in_progress")
        self.assertEqual(self.libre(), (False, "run 111 is not over"))

    def test_doble_publicacion_publico_y_no_guardo_en_main(self):
        """The double post: the run posted (its link is only in its own copy of publicados.csv) and its save to main failed,
        so main shows no link. The claim must hold: a retry would post the same Reel twice."""
        self.runs["111"] = trabajos(guardar="failure", linea="success")
        ok, por_que = self.libre()
        self.assertFalse(ok)
        self.assertIn("did not save to main", por_que)

    def test_sin_paso_de_guardar_o_saltado_no(self):
        self.runs["111"] = trabajos(guardar="skipped")
        self.assertFalse(self.libre()[0])
        self.runs["111"] = trabajos(guardar=None)  # cancelled before it, or another workflow
        self.assertFalse(self.libre()[0])

    def test_un_reclamo_sin_corrida_de_action_no(self):
        self.commits[self.SHA]["message"] = "reclamo s v3 corrida - 2026-12-15T15:00:00Z 0a1b2c3d4e5f"
        self.assertIn("names no Action run", self.libre()[1])
        self.assertFalse(self.libre()[0])

    def test_lo_que_no_se_puede_leer_cuenta_como_vivo(self):
        self.runs.clear()  # gh answers 403
        self.assertEqual(self.libre(), (False, "could not read run 111"))
        self.commits.clear()
        self.assertFalse(self.libre()[0])
        self.refs.clear()  # the ref vanished or ls-remote failed
        self.assertEqual(self.libre(), (False, "could not read refs/tags/reel-claim/s-v3"))
        self.assertEqual(self.libre("(could not read the claims: fatal: unable to access)"), (False, "the claims could not be read"))

    def test_si_hay_etiqueta_y_rama_las_dos_tienen_que_estar_muertas(self):
        otro = "b" * 40
        self.refs["refs/heads/claims/s-v3"] = otro
        self.commits[otro] = {"committer": {"date": "2026-12-15T15:55:00Z"}, "message": "reclamo s v3 corrida 222 x y"}
        self.runs["222"] = trabajos(status="in_progress")
        ok, por_que = self.libre("refs/tags/reel-claim/s-v3 refs/heads/claims/s-v3")
        self.assertFalse(ok)
        self.assertIn("5 min old", por_que)

    def test_una_pieza_marcada_como_publicada_no_y_sin_red(self):
        guardar_json(self.estado, {"slug": "s", "version": 3, "estado": "publicado"})
        self.assertFalse(self.libre()[0])
        self.assertEqual(self.llamadas, [])  # decided from the repo alone

    def test_un_enlace_de_esta_version_en_publicados_no(self):
        filas = [dict({c: "" for c in registro.COLUMNAS}, slug="s", canal="reel", version="3",
                      url_reel="https://www.instagram.com/reel/X/")]
        registro.escribir(filas, self.csv)
        self.assertFalse(self.libre()[0])


class DoblePublicacion(Pieza):
    """B1 end to end: the hourly check (decidir with the real reclamo_remoto and reclamo_muerto) and the line's real claim
    (accion_reel.reclamar) on a local bare remote. Only gh is fake: the jobs of each run, and the claim commit read back
    from the remote."""
    def setUp(self):
        super().setUp()
        base = self.t.name
        self.remoto = os.path.join(base, "remoto.git")
        subprocess.run(["git", "init", "-q", "--bare", self.remoto], check=True)
        self.a, self.b = os.path.join(base, "a"), os.path.join(base, "b")
        for d in (self.a, self.b):
            subprocess.run(["git", "init", "-q", d], check=True)
            subprocess.run(["git", "-C", d, "remote", "add", "origin", self.remoto], check=True)
        self.runs = {}
        real = rc.sh
        for p in (mock.patch.object(rc, "REPO", self.a),
                  mock.patch.object(rc, "sh", lambda argv, **kw: self.gh(argv) if argv[0] == "gh" else real(argv, **kw))):
            p.start()
            self.addCleanup(p.stop)
        self.t0 = registro.ahora().replace(microsecond=0)  # minute 0: the first dispatch; every time below is t0 + minutes
        self.sale = self.t0 - dt.timedelta(minutes=40)
        self.c = dict(slug="s", hora=self.sale, canal="naos", donde="instagram")
        self.filas = [fila(slug="s", version="3", sale=registro.a_utc(self.sale), vence=registro.a_utc(self.sale + dt.timedelta(hours=3)))]
        self.info = {"slug": "s", "version": 3}

    def gh(self, argv):
        ruta = argv[2]
        if "/git/commits/" in ruta:
            p = subprocess.run(["git", "-C", self.remoto, "show", "-s", "--format=%ct%n%B", ruta.rsplit("/", 1)[1]],
                               capture_output=True, text=True)
            if p.returncode:
                return subprocess.CompletedProcess(argv, 1, "", "gh: HTTP 404")
            t, msg = p.stdout.split("\n", 1)
            fecha = registro.a_utc(dt.datetime.fromtimestamp(int(t), dt.timezone.utc))
            return subprocess.CompletedProcess(argv, 0, json.dumps({"committer": {"date": fecha}, "message": msg}), "")
        run = ruta.split("/")[-2]
        if ruta.endswith("/jobs") and run in self.runs:
            return subprocess.CompletedProcess(argv, 0, json.dumps(self.runs[run]), "")
        return subprocess.CompletedProcess(argv, 1, "", "gh: HTTP 403")

    def en(self, minutos):
        return self.t0 + dt.timedelta(minutes=minutos)

    def revisar(self, filas, minutos):
        return rc.decidir(self.c, filas, self.en(minutos), lambda s, f: (None, {}), rc.reclamo_remoto, lambda c, s: False,
                          rc.reclamo_muerto)

    def corrida(self, run, cwd, minutos):
        """The line's claim step in run `run` at t0 + minutos (the claim commit carries that time, as on the runner)."""
        t = self.en(minutos)
        with mock.patch.dict(os.environ, {"GITHUB_RUN_ID": run, "GIT_COMMITTER_DATE": f"{int(t.timestamp())} +0000"}):
            return ar.reclamar(self.info, "x", cwd=cwd, ahora=t, salio=False)  # salio=False: as publicar.reclamo_real calls it

    def test_publico_sin_guardar_en_main_no_se_reintenta_nunca(self):
        self.assertEqual(self.revisar(self.filas, 0)[0], "despachar")  # the cron missed: first dispatch
        self.assertEqual(self.corrida("111", self.a, 2), "ok")  # run 111 takes the claim and posts the Reel ...
        self.runs["111"] = trabajos(guardar="failure", linea="success")  # ... but its save to main fails: main has no link
        for minutos in (25, 60, 120):  # every hourly check left in the window
            estado, detalle = self.revisar(self.filas, minutos)
            self.assertEqual(estado, "reclamada", detalle)
            self.assertIn("run 111 did not save to main", detalle)
        self.assertEqual(self.corrida("222", self.b, 60), "ok")  # what the line alone would do on a hand dispatch: B1 never sends it

    def test_publico_y_guardo_es_fuera(self):
        self.assertEqual(self.corrida("111", self.a, 2), "ok")
        self.runs["111"] = trabajos(guardar="success", linea="success")
        con_enlace = [dict(self.filas[0], url_reel="https://www.instagram.com/reel/X/")]
        self.assertEqual(self.revisar(con_enlace, 60)[0], "fuera")

    def test_un_fallo_antes_de_meta_se_reintenta_una_sola_vez(self):
        """dj-p2 on 10-dic: the run took the claim, stopped 3 s later (no ffprobe) and saved to main. The next check sends
        one retry; the retry takes the old claim; a second runner and the checks while the retry runs find it taken."""
        self.assertEqual(self.corrida("111", self.a, 2), "ok")
        self.runs["111"] = trabajos(guardar="success")
        self.assertEqual(self.revisar(self.filas, 12)[0], "reclamada")  # 10 minutes old: too young
        estado, detalle = self.revisar(self.filas, 60)
        self.assertEqual(estado, "despachar", detalle)
        self.assertIn("run 111 ended, saved to main and left no link; claim 58 min old", detalle)
        self.assertEqual(self.corrida("222", self.b, 63), "ok")  # the dispatched retry takes the old claim over
        self.runs["222"] = trabajos(status="in_progress")
        self.assertEqual(self.corrida("333", self.a, 64), "ocupada")  # a second runner at the same time does not post
        self.assertIn("1 min old", self.revisar(self.filas, 64)[1])
        estado, detalle = self.revisar(self.filas, 90)  # still running half an hour later: no second retry
        self.assertEqual(estado, "reclamada", detalle)
        self.assertIn("run 222 is not over", detalle)


def latido_pasos():
    import yaml
    with open(os.path.join(publicar.REPO, ".github", "workflows", "latido.yml"), encoding="utf-8") as f:
        return yaml.safe_load(f)["jobs"]["latir"]["steps"]


class Latido(unittest.TestCase):
    """21-dic: latido checked every NAOS cron without the queue, so all 162 read "no pieza.json" and none was rescued."""

    def test_su_checkout_trae_la_cola_sin_medios_y_el_medio_llega_al_leerlo(self):
        con = latido_pasos()[0]["with"]
        self.assertIs(con.get("sparse-checkout-cone-mode"), False)
        with tempfile.TemporaryDirectory() as t:
            def g(cwd, *a):
                return subprocess.run(["git", "-C", cwd, *a], capture_output=True, text=True, check=True).stdout
            origen, w = os.path.join(t, "origen"), os.path.join(t, "w")
            subprocess.run(["git", "init", "-q", "-b", "main", origen], check=True)
            rutas = {"earn/naos/cola/aprobar/s/pieza.json": "{}", "earn/naos/cola/aprobar/s/estado.json": "{}",
                     "earn/naos/cola/aprobar/s/video.mp4": "medio", "earn/naos/motor/x.py": "", "earn/naos/medicion/publicar.csv": "a",
                     ".github/workflows/x.yml": ""}
            for rel, texto in rutas.items():
                os.makedirs(os.path.dirname(os.path.join(origen, rel)), exist_ok=True)
                with open(os.path.join(origen, rel), "w") as f:
                    f.write(texto)
            for a in (("config", "user.name", "t"), ("config", "user.email", "t@t"), ("config", "uploadpack.allowFilter", "true"),
                      ("add", "-A"), ("commit", "-q", "-m", "base")):
                g(origen, *a)
            subprocess.run(["git", "clone", "-q", "--no-checkout", "--filter=blob:none", "file://" + origen, w], check=True,
                           capture_output=True)
            g(w, "sparse-checkout", "set", "--no-cone", *con["sparse-checkout"].split())
            g(w, "checkout", "-q", "main")
            medio = os.path.join(w, "earn/naos/cola/aprobar/s/video.mp4")
            self.assertEqual(sorted(r for r in rutas if os.path.exists(os.path.join(w, r))), sorted(set(rutas) - {"earn/naos/cola/aprobar/s/video.mp4"}))
            self.assertEqual(registro.materializar([medio]), [])
            with open(medio) as f:
                self.assertEqual(f.read(), "medio")

    def test_no_toma_reclamos_y_le_deja_un_latido_al_cron(self):
        paso = next(p for p in latido_pasos() if p.get("name") == "Check the one-off Instagram crons")
        argv = next(l for l in paso["run"].splitlines() if "revisar_crons.py" in l).split()[2:]
        self.assertIn("--de-verdad", argv)
        vistos = []

        def falso(c, filas, ahora, compuerta, reclamo, en_curso, muerto=None, margen=rc.MARGEN):
            vistos.append((muerto, margen))
            return "pendiente", ""
        with tempfile.TemporaryDirectory() as d, mock.patch.object(rc, "FLUJOS", d), mock.patch.object(rc, "decidir", falso), \
                mock.patch.object(rc, "sh", lambda *a, **k: subprocess.CompletedProcess(a, 0, "", "")), mock.patch("sys.stdout"):
            with open(os.path.join(d, "publicar-una-vez-dtt-x.yml"), "w") as f:
                f.write(publicar.yml_una_vez("dtt-x", "naos", ["instagram"], T))
            rc.main([a for a in argv if a != "--de-verdad"])  # dry: the same flags, nothing sent
        self.assertEqual(vistos, [(None, dt.timedelta(minutes=45))])

    def test_el_margen_de_latido_manda_en_la_decision(self):
        c = dict(slug="s", hora=T, canal="naos", donde="instagram")
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "s"))
            guardar_json(os.path.join(d, "s", "pieza.json"), {"canales": ["reel"]})
            with mock.patch.object(publicar, "COLA", d):
                def a_los(m):
                    return rc.decidir(c, [fila()], T + dt.timedelta(minutes=m), lambda s, f: (None, {}), lambda s, v: "",
                                      lambda c, s: False, None, dt.timedelta(minutes=45))[0]
                self.assertEqual((a_los(30), a_los(50)), ("pendiente", "despachar"))


class AlarmaDeArmar(unittest.TestCase):
    """armar_reels.py writes an alarm row to medicion/publicar.csv; the hourly check prints it while the Reel has no cron."""

    def test_imprime_la_alarma_sin_cron(self):
        libro = [dict(utc="2026-12-15T09:00:00Z", canal="naos", slug="s", plataforma="instagram", modo="armar",
                      cuando="2026-12-15T14:00:00Z", resultado="alarma", detalle="Short not uploaded")]
        lineas = rc.lineas_alarma(libro, [], [fila(slug="s")], T)
        self.assertEqual(len(lineas), 1)
        self.assertIn("ALARMA", lineas[0])
        self.assertIn("Short not uploaded", lineas[0])
        armado = dict(slug="s", hora=T, canal="naos", donde="instagram", cuando="")
        self.assertEqual(rc.lineas_alarma(libro, [armado], [fila(slug="s")], T), [])


if __name__ == "__main__":
    unittest.main()
