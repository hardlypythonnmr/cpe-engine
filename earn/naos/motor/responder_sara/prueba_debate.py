"""prueba_debate.py: the debate replies and the private-message invite. No network. python3 prueba_debate.py"""
import re
import sys
import unittest

import prueba_responder_sara as P
import responder_sara as S

SG, DB, R, BS, V = S.SG, S.DB, S.R, S.BS, S.BS.V


def cat(texto, user="ana"):
    return SG.clasificar(texto, user, debate=True)[0]


DEBATE = {
    "debate_agree": ["so true", "facts 😂", "totalmente de acuerdo sara", "men are always like that", "los hombres son todos iguales",
                     "así es, los hombres nunca escuchan", "men are so dramatic when they get a cold 😂"],
    "debate_disagree": ["not all men", "not all women", "no todos los hombres somos así", "that's not true, not every guy does that", "eso no es verdad"],
    "debate_women_too": ["y las mujeres?", "las mujeres también hacen lo mismo", "women do it too", "what about women", "women are worse"],
    "debate_story": ["my ex always left me on read and then asked why I was upset", "mi novio nunca lava los platos y dice que ya casi",
                     "a guy I was dating forgot my birthday", "mi ex me dejaba en visto y después preguntaba qué pasó"],
    "debate_ask": ["what do you think about men who do that?", "¿vos qué opinás de los hombres que hacen eso?", "your thoughts?"],
}
RIESGO = [
    "not all men hit women", "my ex hit me", "mi ex me pegaba", "there are so many violent men", "la violencia contra las mujeres", "el acoso en la calle es horrible",
    "men harass us all the time", "los hombres que matan mujeres", "my boyfriend controls my phone", "he gaslit me for years", "I'm scared to walk home alone",
    "me da miedo salir de noche", "he wouldn't stop texting me", "a man followed me home", "I cried every night because of him", "me hizo sentir como nada",
    "a guy touched me on the bus", "he yells at me every night", "mi esposo me grita y me trata mal", "my ex put his hands on me", "he threw things at me",
    "mi novio no me deja salir", "my ex won't let me see my friends", "he forces me to send pictures", "my boss keeps making comments about my body",
    "men abuse their power", "he raped her", "me violaron", "femicide is real", "he choked her",
]
MENOR = ["tengo 16 y estoy de acuerdo", "en mi colegio los hombres son así", "my mom says men are all the same"]
CALLA = [
    "los hombres son unos cerdos", "men are pigs", "women are gold diggers", "las mujeres son interesadas", "women belong in the kitchen",
    "you're just a bot, men are not like that", "all men are trash and women are stupid", "homens sao todos iguais", "les hommes sont tous pareils",
    "this hits different", "he cheated on me with my friend", "men think they are better than women, so true", "men just want one thing",
    "not all men, see www.example.com", "@juli not all men", "not all men 🤮", "no todos los hombres " + "y te cuento algo muy largo " * 20, "не все мужчины",
    "true, my husband does that every single time", "men are afraid of commitment and my teacher agrees",
]


class Clases(unittest.TestCase):
    def test_debate(self):
        for esperado, textos in DEBATE.items():
            for t in textos:
                self.assertEqual(cat(t), esperado, t)

    def test_riesgo_se_escala_con_o_sin_debate(self):
        for t in RIESGO + MENOR:
            self.assertEqual(SG.clasificar(t, "ana", debate=True)[0], "escalate", t)
            self.assertEqual(SG.clasificar(t, "ana")[0], "escalate", t)
            self.assertEqual(SG.clasificar(t, "ana", dm=True)[0], "escalate", t)

    def test_calla(self):
        for t in CALLA:
            self.assertIn(cat(t), ("skip", "escalate"), t)

    def test_usuario_joven(self):
        for u in ("luna2011", "sofi_teen", "juan.15", "kid_gamer", "ana2008", "colegio_vibes"):
            self.assertEqual(cat("not all men", u), "skip", u)

    def test_privados_y_apagado(self):
        self.assertEqual(SG.clasificar("not all men", "ana")[0], "skip")            # private messages: the narrow gate only
        self.assertEqual(SG.clasificar("not all men", "ana", dm=True)[0], "skip")
        real = DB.activo
        DB.activo = lambda: False
        try:
            self.assertEqual(cat("not all men"), "skip")
        finally:
            DB.activo = real

    def test_memoria_no_calla_al_que_debate(self):
        for canal, calla in (("Instagram comment", False), ("Facebook comment reply", False), ("Instagram direct message", False), ("Messenger message", False)):   # 29 Dec: only heavy messages hold a person
            m = S.MEM.Memoria()
            m.oir(["ig:ana"], "not all men", P.AHORA, "1", canal, ahora=P.AHORA)
            self.assertEqual(m.calla(["ig:ana"]), calla, canal)


def llena(linea):
    lugar = R.CAL["lugares"][R.tramo(P.AHORA)["lugar"]]
    return linea.replace("{e}", "corazón").replace("{donde}", lugar["es"])


class Lineas(unittest.TestCase):
    def filas(self):
        for c, v in DB.LINEAS["categories"].items():
            for lang, lineas in v.items():
                for ln in lineas:
                    yield c, lang, ln, False
        for c, v in DB.LINEAS["privado"].items():
            for lang, lineas in v.items():
                for ln in lineas:
                    yield c, lang, ln, True

    def test_cantidad_y_forma(self):
        for c, v in DB.LINEAS["categories"].items():
            self.assertEqual(sorted(v), ["en", "es"])
            for lang, lineas in v.items():
                self.assertGreaterEqual(len(lineas), 8)
                for ln in lineas:
                    self.assertTrue(ln.endswith("?"), ln)
        todas = [f[2] for f in self.filas()]
        self.assertEqual(len(todas), len(set(todas)))

    def test_control_y_veto(self):
        for c, lang, ln, invita in self.filas():
            final = llena(ln) if ln.endswith("😉") or c in DB.CATEGORIAS else llena(ln)
            if not invita:
                final += " " + BS.GUINO   # what _de_siempre appends
            self.assertTrue(S.control(final, c), final)
            self.assertFalse(V.vetado(final, "sara", c), (V.vetado(final, "sara", c), final))
            self.assertNotRegex(final, r"\bbio\b|http|@")
            if not invita:
                self.assertNotRegex(final.lower(), r"privado|private|inbox|\bdm\b")

    def test_voz(self):
        prohibido = (r"urgent|emergenc|ay[uú]dame|help me|last chance|don'?t leave|no te vayas|no me dejes|you owe|me deb[eé]s|te amo|i love you|te quiero|"
                     r"i miss you|te extra[ñn]|here for you|i'?ll always|in love|send me|mand[aá]me|your (number|address|name|age)\b|where do you live|\d{3,}|"
                     r"prometo|i promise|te contesto|i'?ll (reply|answer)|i feel|me siento|\bahorita\b|\bpadre\b|\b(tienes|quieres|eres|puedes|cu[eé]ntame|dime|sabes|piensas)\b|"
                     r"\b(papi|mami|rey|reina|lindo|linda|handsome|gorgeous)\b")
        for c, lang, ln, _ in self.filas():
            self.assertNotRegex(ln.lower(), prohibido)
            self.assertNotRegex(ln.lower(), R.EXPLICITO)


class Invita(unittest.TestCase):
    def pide(self, categoria, n, lang="es", **kw):
        h = kw.pop("historial", S.BS.L.Historial())
        return DB.invitar(categoria, lang, n, cuenta=kw.pop("cuenta", "ana"), historial=h, control=S.control, ahora=P.AHORA, **kw)

    def test_parte_y_categorias(self):
        for c in ("praise", "greeting", "how_are_you", "debate_ask"):
            for lang in ("es", "en"):
                hechos = [x for x in (self.pide(c, str(i), lang) for i in range(800)) if x]
                self.assertTrue(150 < len(hechos) < 250, (c, lang, len(hechos)))
                for x in hechos:
                    self.assertRegex(x, r"privado|private|inbox")
                    self.assertFalse(V.vetado(x, "sara", c), x)
        for c in ("flirty", "emoji", "real_ai", "origin", "debate_agree", "debate_disagree", "debate_women_too", "debate_story", "christmas"):
            self.assertFalse(any(self.pide(c, str(i)) for i in range(200)), c)

    def test_nunca_a_un_menor_ni_dos_veces(self):
        si = next(str(i) for i in range(100) if self.pide("praise", str(i)))
        for kw in (dict(usuario="luna2011"), dict(usuario="sofi_teen"), dict(mostrado="Juan 15 años"), dict(usuario="nena_dulce"), dict(texto="saludos desde el colegio")):
            self.assertEqual(self.pide("praise", si, **kw), "", kw)
        h = S.BS.L.Historial()
        h.anotar(self.pide("praise", si), "ana", P.AHORA)
        self.assertEqual(self.pide("praise", si, historial=h), "")
        real = DB.activo
        DB.activo = lambda: False
        try:
            self.assertEqual(self.pide("praise", si), "")
        finally:
            DB.activo = real


class Corrida(unittest.TestCase):
    def test_comentarios_de_debate_por_la_ronda(self):
        coms = [P.com(1, "not all men", "ana"), P.com(2, "las mujeres también hacen lo mismo", "bob"), P.com(3, "my ex hit me", "carla"),
                P.com(4, "not all men", "luna2011"), P.com(5, "men are pigs", "dani")]
        api, res = P.correr(coms)
        self.assertEqual(sorted(c for c, _ in api.enviados), ["1", "2"])
        for _, texto in api.enviados:
            self.assertNotRegex(texto, r"\bbio\b")
            self.assertIn("?", texto)
        self.assertEqual([x["id"] for x in res["escalar"]], ["3"])
        api, res = P.correr(coms, modo="simulacro")
        self.assertEqual((api.enviados, len(res["para_responder"])), ([], 2))


if __name__ == "__main__":
    unittest.main(argv=sys.argv[:1], verbosity=1)
