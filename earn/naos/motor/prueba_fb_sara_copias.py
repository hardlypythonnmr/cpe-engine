#!/usr/bin/env python3
"""prueba_fb_sara_copias.py: offline tests of fb_sara_copias.py and sara-facebook.yml. A fake `gh`; nothing is dispatched or posted.
The gate test runs the real publicar.py on a real approved piece in a temporary queue. Stdlib + pyyaml."""
import contextlib, csv, datetime as dt, io, json, os, sys, tempfile, unittest
from unittest import mock

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
import prueba_publicar as pp  # noqa: E402  (Linea: a piece approved via mesa in a temp queue)
import fb_sara_copias as fbc  # noqa: E402
import publicar  # noqa: E402
import registro  # noqa: E402

FLUJOS = os.path.join(publicar.REPO, ".github", "workflows")
AHORA = registro.de_utc("2026-12-23T16:00:00Z")


def fila(slug, salio="2026-12-23T14:05:00Z", canal="imagen", vence="2026-12-23T17:00:00Z", url="https://www.instagram.com/p/x/", version="1"):
    r = {c: "" for c in registro.COLUMNAS}
    r.update(slug=slug, canal=canal, version=version, aprobado_por="mesa", via="mesa", hash="h", publicado_utc=salio, vence_utc=vence, url_reel=url)
    return r


class GitHub:
    """What the script reads and writes on GitHub: the ledger on main, the publicar.yml runs, the claim refs, the dispatch.
    A dispatched run is queued at first, in progress at the next read and completed at the one after."""

    def __init__(self):
        self.copiadas, self.runs, self.refs, self.fin, self.eventos, self.enviados = [], [], [], {}, [], []
        self.sin_fila, self.roto, self.de_video = set(), "", set()
        self.n = 100

    def corrida(self, slug, conclusion="success", status="completed", creada="2026-12-23T15:00:00Z", seco=False):
        self.n += 1
        self.runs.insert(0, {"id": self.n, "display_title": f"publicar sara publicar {slug} " + ("(seco)" if seco else ""), "status": status,
                             "conclusion": conclusion if status == "completed" else None, "created_at": creada, "html_url": f"u/{self.n}"})
        return self.runs[0]

    def avanzar(self):
        for r in self.runs:
            slug = r.get("nueva")
            if slug and r["status"] == "queued":
                r["status"] = "in_progress"
            elif slug and r["status"] == "in_progress":
                r["status"], r["conclusion"] = "completed", self.fin.get(slug, "success")
                self.eventos.append(("fin", slug))
                if r["conclusion"] == "success" and slug not in self.sin_fila:
                    self.copiadas.append(slug)

    def __call__(self, *args, entrada=None):
        ruta = next(a for a in args if a.startswith("repos/"))
        if self.roto and self.roto in ruta:
            return 1, "", "HTTP 502"
        if ruta.endswith("/dispatches"):
            cuerpo = json.loads(entrada)
            self.enviados.append(cuerpo)
            slug = cuerpo["inputs"]["slug"]
            self.eventos.append(("envio", slug))
            if self.fin.get(slug) == "rechazado":
                return 1, "", "HTTP 403: Resource not accessible by integration"
            self.corrida(slug, status="queued", creada=registro.a_utc(AHORA))["nueva"] = slug
            return 0, "", ""
        if "/pieza.json" in ruta:
            slug = ruta.split("/pieza.json")[0].rsplit("/", 1)[1]
            return 0, json.dumps({"laminas": ["1.mp4"] if slug in self.de_video else ["1.jpg"]}), ""
        if "/contents/" in ruta:
            return 0, "slug,post_id,permalink,publicado_utc\n" + "".join(f"{s},1,u,t\n" for s in self.copiadas), ""
        if "/runs?" in ruta:
            self.avanzar()
            return 0, json.dumps({"workflow_runs": self.runs}), ""
        pedido = "refs/" + ruta.split("/git/matching-refs/")[1]
        return 0, json.dumps([{"ref": r} for r in self.refs if r.startswith(pedido)]), ""


class Copias(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.csv = os.path.join(tmp.name, "publicados.csv")
        self.gh = GitHub()

    def correr(self, filas, *argv, ahora=AHORA):
        registro.escribir(filas, self.csv)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = fbc.main(["--publicados", self.csv, *argv], gh=self.gh, ahora=lambda: ahora, dormir=lambda s: None)
        return rc, out.getvalue()

    def enviados(self):
        return [c["inputs"]["slug"] for c in self.gh.enviados]

    def test_dry_by_default_sends_nothing(self):
        rc, out = self.correr([fila("sara-a")])
        self.assertEqual((rc, self.enviados()), (0, []))
        self.assertIn("dry: would fire sara-a", out)

    def test_date_floor_is_midnight_of_tuesday_in_medellin(self):
        v = "2026-12-22T08:00:00Z"
        filas = [fila("sara-before", salio="2026-12-22T04:59:59Z", vence=v), fila("sara-old", salio="2026-12-16T14:00:00Z", vence=v),
                 fila("sara-no-time", salio="", vence=v), fila("sara-from", salio="2026-12-22T05:00:00Z", vence=v)]
        self.correr(filas, "--apply", ahora=registro.de_utc("2026-12-22T06:00:00Z"))
        self.assertEqual(self.enviados(), ["sara-from"])

    def test_only_her_feed_pieces_that_are_on_instagram(self):
        filas = [fila("sara-img", salio="2026-12-23T14:01:00Z"), fila("sara-car", canal="carrusel", salio="2026-12-23T14:02:00Z"),
                 fila("sara-reel-x", canal="reel", salio="2026-12-23T14:03:00Z"), fila("sara-story", canal="historia"),
                 fila("sara-armed", url="", salio=""), fila("naos-img"), fila("sara-yt", url="https://youtube.com/shorts/x")]
        self.correr(filas, "--apply")
        self.assertEqual(self.enviados(), ["sara-img", "sara-car", "sara-reel-x"])  # oldest Instagram post first
        self.assertEqual(set(fbc.TIPOS), set(publicar.FB_TIPOS["sara"]))

    def test_a_failed_video_carousel_copy_warns_and_the_pass_goes_on(self):
        self.gh.de_video, self.gh.fin["sara-sound"] = {"sara-sound"}, "failure"
        rc, out = self.correr([fila("sara-sound", canal="carrusel"), fila("sara-b", salio="2026-12-23T15:00:00Z")], "--apply")
        self.assertEqual((rc, self.enviados()), (0, ["sara-sound", "sara-b"]))
        self.assertIn("::warning::sara-sound: the run ended failure", out)

    def test_a_newer_approved_version_not_yet_on_instagram_is_not_copied(self):
        self.correr([fila("sara-a"), fila("sara-a", version="2", url="", salio="")], "--apply")
        self.assertEqual(self.enviados(), [])

    def test_fires_the_line_for_facebook_one_at_a_time(self):
        rc, _ = self.correr([fila("sara-a"), fila("sara-b", salio="2026-12-23T15:00:00Z")], "--apply")
        self.assertEqual(rc, 0)
        self.assertEqual(self.gh.eventos, [("envio", "sara-a"), ("fin", "sara-a"), ("envio", "sara-b"), ("fin", "sara-b")])
        self.assertEqual(self.gh.enviados[0], {"ref": "main", "inputs": {"slug": "sara-a", "canal": "sara", "donde": "facebook",
                                                                       "cuando": "now", "modo": "publicar", "seco": "false"}})

    def test_stops_at_the_first_run_that_does_not_succeed(self):
        filas = [fila("sara-a"), fila("sara-b", salio="2026-12-23T15:00:00Z")]
        for fin, dice in (("failure", "ended failure"), ("cancelled", "ended cancelled"), ("rechazado", "the dispatch failed")):
            self.gh = GitHub()
            self.gh.fin["sara-a"] = fin
            rc, out = self.correr(filas, "--apply")
            self.assertEqual((rc, self.enviados()), (1, ["sara-a"]), fin)
            self.assertIn(dice, out)

    def test_a_green_run_that_left_no_row_stops_the_pass(self):
        """publicar.py ends in success when another run holds the claim: nothing was posted."""
        self.gh.sin_fila.add("sara-a")
        rc, out = self.correr([fila("sara-a"), fila("sara-b", salio="2026-12-23T15:00:00Z")], "--apply")
        self.assertEqual((rc, self.enviados()), (1, ["sara-a"]))
        self.assertIn("has no row for it", out)

    def test_a_run_that_never_finishes_stops_the_pass(self):
        self.gh.avanzar = lambda: None
        rc, out = self.correr([fila("sara-a"), fila("sara-b", salio="2026-12-23T15:00:00Z")], "--apply")
        self.assertEqual((rc, self.enviados()), (1, ["sara-a"]))
        self.assertIn("no finished run after 15 minutes", out)

    def test_never_more_than_six_in_a_pass(self):
        filas = [fila(f"sara-{i}", salio=f"2026-12-23T14:{i:02d}:00Z") for i in range(9)]
        self.correr(filas, "--apply", "--max", "20")
        self.assertEqual(self.enviados(), [f"sara-{i}" for i in range(6)])

    def test_already_on_the_page_is_never_fired(self):
        self.gh.copiadas.append("sara-a")
        rc, _ = self.correr([fila("sara-a")], "--apply")
        self.assertEqual((rc, self.enviados()), (0, []))

    def test_copied_by_someone_else_while_the_pass_waited_is_not_fired_again(self):
        avanzar = self.gh.avanzar

        def otro_copia_b():
            avanzar()
            if "sara-a" in self.gh.copiadas and "sara-b" not in self.gh.copiadas:
                self.gh.copiadas.append("sara-b")

        self.gh.avanzar = otro_copia_b
        self.correr([fila("sara-a"), fila("sara-b", salio="2026-12-23T15:00:00Z")], "--apply")
        self.assertEqual(self.enviados(), ["sara-a"])

    def test_a_queued_or_running_run_of_the_piece_holds_it(self):
        for estado in ("queued", "in_progress", "waiting", "pending"):
            self.gh = GitHub()
            self.gh.corrida("sara-a", status=estado)
            rc, out = self.correr([fila("sara-a"), fila("sara-a-2", salio="2026-12-23T15:00:00Z")], "--apply")
            self.assertEqual((rc, self.enviados()), (0, ["sara-a-2"]), estado)  # sara-a's run is not sara-a-2's
            self.assertIn("queued or running", out)

    def test_a_claim_holds_the_piece_so_it_is_never_posted_twice(self):
        """publicar.py takes over a claim older than 20 minutes: a post that went out but was not recorded would go out again."""
        for ref in ("refs/tags/reel-claim/sara-a-facebook-v1", "refs/heads/claims/sara-a-facebook-v1"):
            self.gh = GitHub()
            self.gh.refs.append(ref)
            rc, out = self.correr([fila("sara-a")], "--apply")
            self.assertEqual((rc, self.enviados()), (0, []), ref)
            self.assertIn("Facebook claim", out)

    def test_instagram_and_other_version_claims_do_not_hold_it(self):
        self.gh.refs += ["refs/tags/reel-claim/sara-a-v1", "refs/tags/reel-claim/sara-a-facebook-v10"]
        self.correr([fila("sara-a")], "--apply")
        self.assertEqual(self.enviados(), ["sara-a"])

    def test_a_failed_copy_is_left_for_a_person_and_does_not_block_the_next(self):
        self.gh.corrida("sara-a", conclusion="failure", creada="2026-12-23T15:00:00Z")  # after its Instagram post (14:05)
        rc, out = self.correr([fila("sara-a"), fila("sara-b", salio="2026-12-23T15:00:00Z")], "--apply")
        self.assertEqual((rc, self.enviados()), (0, ["sara-b"]))
        self.assertIn("ended failure", out)

    def test_cancelled_dry_and_earlier_runs_do_not_hold_it(self):
        self.gh.corrida("sara-a", conclusion="cancelled")
        self.gh.corrida("sara-a", conclusion="failure", seco=True)
        self.gh.corrida("sara-a", conclusion="failure", creada="2026-12-23T13:00:00Z")  # an Instagram try before it came out
        self.gh.corrida("sara-a", conclusion="success", creada="2026-12-23T14:00:00Z")
        self.correr([fila("sara-a")], "--apply")
        self.assertEqual(self.enviados(), ["sara-a"])

    def test_closed_approval_is_listed_and_not_fired(self):
        filas = [fila("sara-closed", vence="2026-12-23T15:00:00Z"), fila("sara-closing", vence="2026-12-23T16:04:00Z"),
                 fila("sara-open", vence="2026-12-23T16:06:00Z")]
        rc, out = self.correr(filas, "--apply")
        self.assertEqual((rc, self.enviados()), (0, ["sara-open"]))
        self.assertIn("::warning::2 not copied", out)
        self.assertIn("sara-closed, sara-closing", out)

    def test_what_cannot_be_read_stops_before_firing(self):
        for roto in ("/contents/", "/runs?", "/git/matching-refs/"):
            self.gh = GitHub()
            self.gh.roto = roto
            with self.assertRaises(SystemExit, msg=roto) as e:
                self.correr([fila("sara-a")], "--apply")
            self.assertIn("could not read", str(e.exception.code))
            self.assertEqual(self.enviados(), [], roto)


class Compuerta(pp.Linea):
    """The real line: a facebook-only run of a Sara piece already on Instagram passes N's gate until vence_utc, and not after."""
    CANAL = "sara"

    def test_the_line_takes_what_the_pass_fires_and_refuses_what_it_leaves(self):
        r = registro.vigente("cierre", "reel", registro.leer(self.csv))
        registro.completar("cierre", "reel", r["version"], {"url_reel": "https://www.instagram.com/reel/x/",
                                                             "publicado_utc": "2030-01-01T00:00:00Z"}, self.csv)
        v = registro.vigente("cierre", "reel", registro.leer(self.csv))
        claim = publicar.planear(pp.args(canal="sara", slug="cierre", donde="facebook", de_verdad=True), self.reg,
                                 dict(pp.LLAVES_SARA), cola=self.cola, publicados=self.csv, trabajo=self.trabajo)
        self.assertEqual(claim.fallas, [])
        self.assertEqual(claim.pasos[-1]["reclamo"], {"slug": "cierre-facebook", "version": v["version"]})  # the ref reclamada() reads
        vence = registro.de_utc(v["vence_utc"])
        self.assertFalse(fbc.cerrada(v, vence - dt.timedelta(minutes=6)))
        self.assertTrue(fbc.cerrada(v, vence - dt.timedelta(minutes=4)))
        with mock.patch.object(registro, "ahora", lambda: vence + dt.timedelta(minutes=1)):
            tarde = publicar.planear(pp.args(canal="sara", slug="cierre", donde="facebook"), self.reg, dict(pp.LLAVES_SARA),
                                     cola=self.cola, publicados=self.csv, trabajo=self.trabajo)
        self.assertTrue(any(f.startswith("aprobacion reel:") for f in tarde.fallas), tarde.fallas)


class Flujo(unittest.TestCase):
    def setUp(self):
        import yaml
        self.yaml = yaml
        self.wf = self.cargar("sara-facebook.yml")

    def cargar(self, nombre):
        with open(os.path.join(FLUJOS, nombre), encoding="utf-8") as f:
            return self.yaml.safe_load(f)

    def test_dry_by_default_by_hand_live_on_schedule_and_least_permissions(self):
        on = self.wf[True]
        self.assertEqual(sorted(on), ["schedule", "workflow_dispatch"])
        self.assertIs(on["workflow_dispatch"]["inputs"]["seco"]["default"], True)
        self.assertEqual(self.wf["permissions"], {"actions": "write", "contents": "read"})
        self.assertEqual(self.wf["concurrency"], {"group": "sara-facebook", "cancel-in-progress": False})
        job = self.wf["jobs"]["copiar"]
        self.assertEqual(job["if"], "vars.PUBLICAR_SARA == 'on'")
        paso = job["steps"][-1]
        self.assertEqual(paso["env"]["SECO"], "${{ github.event_name == 'workflow_dispatch' && inputs.seco }}")
        self.assertIn('[ "$SECO" = "true" ] || args+=(--apply)', paso["run"])
        self.assertNotIn("${{", paso["run"])
        self.assertGreaterEqual(job["timeout-minutes"], fbc.TOPE * fbc.PASO_S * fbc.PASOS // 60)

    def test_latido_starts_it_live_at_every_beat(self):
        pasos = self.cargar("latido.yml")["jobs"]["latir"]["steps"]
        self.assertIn('gh workflow run sara-facebook.yml --ref main -R "$GITHUB_REPOSITORY" -f seco=false', pasos[-1]["run"])

    def test_the_inputs_and_the_run_title_are_the_ones_publicar_yml_has(self):
        linea = self.cargar("publicar.yml")
        self.assertEqual(linea["run-name"],
                         "publicar ${{ inputs.canal }} ${{ inputs.modo }} ${{ inputs.slug }} ${{ inputs.seco && '(seco)' || '' }}")
        entradas = linea[True]["workflow_dispatch"]["inputs"]
        self.assertLessEqual({"slug", "canal", "donde", "cuando", "modo", "seco"}, set(entradas))
        self.assertIn("sara", entradas["canal"]["options"])


if __name__ == "__main__":
    unittest.main()
