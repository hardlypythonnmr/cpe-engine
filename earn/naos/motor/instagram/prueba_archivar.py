#!/usr/bin/env python3
"""Pruebas de C1 (accion_reel.archivar): un Reel que ya salió deja el sitio servido de Pages, así el sitio queda bajo 1 GB.
Contra un remoto git local con el nombre del repo de NAOS y un checkout disperso como el de publicar.yml. No llaman a GitHub.

  python3 prueba_archivar.py
Un Reel con url_reel pasa de assets/reels/ a _reels-publicados/ con el mismo blob (nunca se borra); uno sin enlace, uno que el
sitio enlaza (data/invita.json), uno de otra marca o un sitio con .nojekyll se quedan donde están; seco no cambia nada.
"""
import os, subprocess, sys, tempfile, unittest

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
sys.path.insert(0, os.path.join(AQUI, "..", "aprobar"))
import accion_reel as ar  # noqa: E402
import registro  # noqa: E402

DISPERSO = ["/data/", "/assets/reels/sale.mp4", "/assets/historias/sale/", "/assets/carruseles/sale/", "/assets/imagenes/sale/"]


def git(cwd, *a):
    return subprocess.run(["git", "-C", cwd, *a], capture_output=True, text=True, check=True).stdout


def escribir(ruta, datos):
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    with open(ruta, "wb") as f:
        f.write(datos)


class Archivar(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        base = self.t.name
        self.remoto = os.path.join(base, "hardlypythonnmr", "naos-site.git")
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", self.remoto], check=True)
        self.semilla = os.path.join(base, "semilla")
        subprocess.run(["git", "clone", "-q", self.remoto, self.semilla], capture_output=True, check=True)
        self.identidad(self.semilla)
        for slug in ("sale", "pendiente", "invitada", "ajena"):
            escribir(os.path.join(self.semilla, "assets", "reels", f"{slug}.mp4"), f"mp4 de {slug}".encode())
        escribir(os.path.join(self.semilla, "data", "invita.json"), b'{"video": "assets/reels/invitada.mp4"}\n')
        escribir(os.path.join(self.semilla, "_reels-publicados", "vieja.mp4"), b"mp4 viejo")
        escribir(os.path.join(self.semilla, "index.html"), b"<p>NAOS</p>\n")
        git(self.semilla, "add", "-A")
        git(self.semilla, "commit", "-q", "-m", "base")
        git(self.semilla, "push", "-q", "origin", "HEAD:main")
        self.antes = git(self.remoto, "rev-parse", "main:assets/reels/sale.mp4").strip()
        # the Action's checkout of the Pages repo: sparse, only this piece's paths (publicar.yml, "The channel's Pages repo")
        self.sitio = os.path.join(base, "sitio")
        subprocess.run(["git", "clone", "-q", "--no-checkout", self.remoto, self.sitio], capture_output=True, check=True)
        self.identidad(self.sitio)
        git(self.sitio, "sparse-checkout", "set", "--no-cone", *DISPERSO)
        git(self.sitio, "checkout", "-q", "main")
        # the queue and publicados.csv: sale, invitada and ajena are out on Instagram, pendiente is not
        self.cola = os.path.join(base, "cola")
        for slug, extra in (("sale", ""), ("pendiente", ""), ("invitada", ""), ("ajena", ', "marca": "mercury"')):
            escribir(os.path.join(self.cola, slug, "pieza.json"), ('{"canales": ["reel"]' + extra + "}").encode())
        self.csv = os.path.join(base, "publicados.csv")
        filas = []
        for slug in ("sale", "pendiente", "invitada", "ajena"):
            url = "" if slug == "pendiente" else f"https://www.instagram.com/reel/{slug.upper()}/"
            filas.append(dict({c: "" for c in registro.COLUMNAS}, slug=slug, canal="reel", version="2", aprobado_por="mesa",
                              via="mesa", hash="h", aprobado_utc="2026-12-15T10:00:00Z", url_reel=url))
        registro.escribir(filas, self.csv)

    def tearDown(self):
        self.t.cleanup()

    def identidad(self, d):
        git(d, "config", "user.name", "cpe-publicar")
        git(d, "config", "user.email", "cpe-publicar@users.noreply.github.com")

    def archivar(self, slug, **kw):
        return ar.archivar(slug, self.sitio, cola=self.cola, ruta=self.csv, **kw)

    def arbol(self):
        return set(git(self.remoto, "ls-tree", "-r", "--name-only", "main").split())

    def test_un_reel_que_salio_deja_el_sitio_servido_y_no_se_borra(self):
        r = self.archivar("sale")
        self.assertIn("moved assets/reels/sale.mp4 -> _reels-publicados/sale.mp4 and pushed", r)
        arbol = self.arbol()
        self.assertNotIn("assets/reels/sale.mp4", arbol)
        self.assertEqual(git(self.remoto, "rev-parse", "main:_reels-publicados/sale.mp4").strip(), self.antes)  # same blob
        self.assertTrue({"assets/reels/pendiente.mp4", "_reels-publicados/vieja.mp4", "index.html", "data/invita.json"} <= arbol)
        self.assertEqual(git(self.sitio, "status", "--porcelain", "--untracked-files=no"), "")  # the next pull --rebase works
        self.assertIn("out on Instagram (https://www.instagram.com/reel/SALE/)", git(self.remoto, "log", "-1", "--format=%s", "main"))

    def test_otra_corrida_empujo_antes_y_el_movimiento_igual_sale(self):
        escribir(os.path.join(self.semilla, "data", "semana.json"), b"{}\n")
        git(self.semilla, "add", "-A")
        git(self.semilla, "commit", "-q", "-m", "Refresh page data")
        git(self.semilla, "push", "-q", "origin", "HEAD:main")
        self.assertIn("and pushed", self.archivar("sale"))
        self.assertTrue({"data/semana.json", "_reels-publicados/sale.mp4"} <= self.arbol())

    def test_sin_enlace_de_instagram_no_se_mueve(self):
        antes = self.arbol()
        self.assertIn("has no Instagram link", self.archivar("pendiente"))
        self.assertEqual(self.arbol(), antes)

    def test_un_reel_que_el_sitio_enlaza_se_queda(self):
        r = self.archivar("invitada")
        self.assertIn("the site links assets/reels/invitada.mp4 (data/invita.json); it stays served", r)
        self.assertIn("assets/reels/invitada.mp4", self.arbol())

    def test_seco_dice_que_haria_y_no_cambia_nada(self):
        antes, cabeza = self.arbol(), git(self.sitio, "rev-parse", "HEAD")
        self.assertIn("would move assets/reels/sale.mp4 -> _reels-publicados/sale.mp4", self.archivar("sale", seco=True))
        self.assertEqual((self.arbol(), git(self.sitio, "rev-parse", "HEAD")), (antes, cabeza))

    def test_una_pieza_de_otra_marca_no_toca_el_sitio_de_naos(self):
        self.assertIn("is not the site of mercury", self.archivar("ajena"))
        self.assertIn("assets/reels/ajena.mp4", self.arbol())

    def test_con_nojekyll_la_carpeta_se_serviria_y_no_se_mueve(self):
        escribir(os.path.join(self.semilla, ".nojekyll"), b"")
        git(self.semilla, "add", "-A")
        git(self.semilla, "commit", "-q", "-m", "nojekyll")
        git(self.semilla, "push", "-q", "origin", "HEAD:main")
        self.assertIn(".nojekyll", self.archivar("sale"))
        self.assertIn("assets/reels/sale.mp4", self.arbol())

    def test_una_version_anterior_archivada_con_el_mismo_nombre_se_guarda_aparte(self):
        escribir(os.path.join(self.semilla, "_reels-publicados", "sale.mp4"), b"mp4 de la v1")
        git(self.semilla, "add", "-A")
        git(self.semilla, "commit", "-q", "-m", "v1 archivada")
        git(self.semilla, "push", "-q", "origin", "HEAD:main")
        self.assertIn("-> _reels-publicados/sale-v2.mp4 and pushed", self.archivar("sale"))
        arbol = self.arbol()
        self.assertTrue({"_reels-publicados/sale.mp4", "_reels-publicados/sale-v2.mp4"} <= arbol)
        self.assertNotIn("assets/reels/sale.mp4", arbol)

    def test_dos_veces_no_hace_nada_la_segunda(self):
        self.assertIn("and pushed", self.archivar("sale"))
        self.assertIn("is not in the site; nothing to move", self.archivar("sale"))

    def test_la_orden_sale_0_aunque_no_mueva_nada(self):
        p = subprocess.run([sys.executable, os.path.join(AQUI, "accion_reel.py"), "archivar", "no-existe-prueba-c1", "--sitio",
                            os.path.join(self.t.name, "no-hay")], capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("nothing moved", p.stdout)


if __name__ == "__main__":
    unittest.main()
