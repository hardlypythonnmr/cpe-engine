#!/usr/bin/env python3
"""Offline tests of sara_reintento.py: the real script, in a throwaway repo, against a fake `gh` (no network, nothing dispatched)."""
import csv, datetime as dt, json, os, subprocess, sys, tempfile, unittest

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
import publicar  # noqa: E402
import registro  # noqa: E402

FALSO = """#!%s
import json, os, sys
d = json.load(open(os.environ["GH_FALSO"]))
ruta = next(x for x in sys.argv[2:] if x.startswith("repos/"))
corto = ruta.split("repos/o/r/")[1].split("?")[0]
if d.get("roto") and corto.startswith(d["roto"]):
    sys.exit(1)
if corto.startswith("git/matching-refs/"):
    r = [{"ref": "refs/" + c} for c in d["reclamos"] if c.startswith(corto[len("git/matching-refs/"):])]
elif corto == "actions/workflows/publicar.yml/runs":
    r = {"workflow_runs": d["runs"]}
else:
    nombre = corto.split("/")[2]
    estado, veces = d["flujos"].get(nombre, ["active", 0])
    r = {"total_count": veces} if corto.endswith("/runs") else {"state": estado}
print(json.dumps(r))
""" % sys.executable


class Reintento(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.t = self.tmp.name
        for d in (".github/workflows", "earn/naos/medicion", "earn/naos/motor/instagram", "bin"):
            os.makedirs(os.path.join(self.t, d))
        with open(os.path.join(self.t, "bin", "gh"), "w") as f:
            f.write(FALSO)
        os.chmod(os.path.join(self.t, "bin", "gh"), 0o755)
        self.ahora = dt.datetime.now(dt.timezone.utc).replace(second=0, microsecond=0)
        self.filas, self.libro, self.gh = [], [], {"reclamos": [], "runs": [], "flujos": {}}

    def pieza(self, slug, hace_min, archivo=True, libro=False, url=""):
        t = self.ahora - dt.timedelta(minutes=hace_min)
        self.filas.append({"slug": slug, "canal": "historia", "version": "1", "aprobado_por": "N", "via": "mesa", "hash": "h",
                           "sale_utc": registro.a_utc(t), "vence_utc": registro.a_utc(t + dt.timedelta(hours=3)), "url_reel": url})
        if archivo:
            with open(os.path.join(self.t, ".github/workflows", f"publicar-una-vez-{slug}.yml"), "w") as f:
                f.write(publicar.yml_una_vez(slug, "sara", ["instagram"], t))
        if libro:
            self.libro.append(["x", "sara", slug, "instagram", "programar", registro.a_utc(t), "ok", ""])

    def corrida(self, slug, conclusion, status="completed"):
        self.gh["runs"].append({"name": f"publicar sara publicar {slug} ", "status": status, "conclusion": conclusion,
                                "created_at": registro.a_utc(self.ahora), "html_url": "u"})

    def correr(self):
        with open(os.path.join(self.t, "earn/naos/medicion/publicar.csv"), "w", newline="") as f:
            csv.writer(f).writerows([publicar.LIBRO_COLUMNAS] + self.libro)
        with open(os.path.join(self.t, "earn/naos/motor/instagram/publicados.csv"), "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=registro.COLUMNAS)
            w.writeheader()
            w.writerows(self.filas)
        with open(os.path.join(self.t, "gh.json"), "w") as f:
            json.dump(self.gh, f)
        env = dict(os.environ, PATH=os.path.join(self.t, "bin") + os.pathsep + os.environ["PATH"], GH_FALSO=os.path.join(self.t, "gh.json"))
        r = subprocess.run([sys.executable, os.path.join(AQUI, "sara_reintento.py"), "--repo", "o/r"], cwd=self.t, env=env,
                           capture_output=True, text=True, timeout=60)
        return r.returncode, r.stdout + r.stderr, sorted(l.split(":")[0] for l in r.stdout.splitlines() if l.endswith("-> retry"))

    def test_ve_las_piezas_armadas_sin_fila_en_el_libro(self):
        self.pieza("cancelada", 30)
        self.corrida("cancelada", "cancelled")
        self.pieza("nunca-despachada", 60)                       # the date guard skipped it: the one-off ran, publicar did not
        self.gh["flujos"]["publicar-una-vez-nunca-despachada.yml"] = ["disabled_manually", 1]
        self.pieza("latido-parado", 60)                          # still armed, never ran
        self.pieza("del-libro", 30, archivo=False, libro=True)   # the ledger route still counts
        self.corrida("del-libro", "cancelled")
        self.gh["flujos"]["publicar-una-vez-del-libro.yml"] = ["disabled_manually", 1]
        rc, out, van = self.correr()
        self.assertEqual((rc, van), (0, ["cancelada", "del-libro", "latido-parado", "nunca-despachada"]), out)

    def test_no_manda_nada_que_pueda_salir_dos_veces_o_que_no_deba_salir(self):
        for slug in ("reclamada", "en-rama", "publicada", "fallida", "en-cola", "apagada", "quitada"):
            self.pieza(slug, 60, url="https://www.instagram.com/stories/x/1" if slug == "publicada" else "",
                       archivo=slug != "quitada", libro=slug == "quitada")
            if slug not in ("apagada", "quitada"):
                self.corrida(slug, "failure" if slug == "fallida" else None if slug == "en-cola" else "cancelled",
                             "pending" if slug == "en-cola" else "completed")
        self.gh["reclamos"] = ["tags/reel-claim/reclamada-v1", "heads/claims/en-rama-v1"]
        self.gh["flujos"]["publicar-una-vez-apagada.yml"] = ["disabled_manually", 0]
        self.gh["flujos"]["publicar-una-vez-quitada.yml"] = ["deleted", 0]
        self.pieza("vencida", 200)                               # approval window (3 h) closed
        self.pieza("recien", 25)                                 # no run yet: the one-off still has its beat
        rc, out, van = self.correr()
        self.assertEqual((rc, van), (0, []), out)

    def test_lo_que_no_se_puede_leer_no_se_manda(self):
        self.pieza("cancelada", 30)
        self.corrida("cancelada", "cancelled")
        for roto in ("actions/workflows/publicar.yml/runs", "git/matching-refs/", "actions/workflows/publicar-una-vez-"):
            self.gh["roto"] = roto
            rc, out, van = self.correr()
            self.assertEqual(van, [], f"{roto}: {out}")

    def test_la_action_tiene_los_archivos_que_el_guion_lee(self):
        import yaml
        ruta = os.path.join(AQUI, "..", "..", "..", ".github", "workflows", "sara-reintento.yml")
        with open(ruta, encoding="utf-8") as f:
            paso = yaml.safe_load(f)["jobs"]["reintentar"]["steps"][0]
        for carpeta in (".github/workflows", "earn/naos/motor", "earn/naos/medicion"):
            self.assertIn(carpeta, paso["with"]["sparse-checkout"].split())

    def test_latido_la_arranca_en_cada_latido_y_nunca_con_parar(self):
        import yaml
        ruta = os.path.join(AQUI, "..", "..", "..", ".github", "workflows", "latido.yml")
        with open(ruta, encoding="utf-8") as f:
            guion = yaml.safe_load(f)["jobs"]["latir"]["steps"][-1]["run"]
        self.assertIn("gh workflow run sara-reintento.yml", guion)
        self.assertGreater(guion.index("sara-reintento.yml"), guion.index("PARAR"))  # a stopped chain starts nothing


if __name__ == "__main__":
    unittest.main()
