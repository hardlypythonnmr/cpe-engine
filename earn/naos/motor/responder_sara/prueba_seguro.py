"""Tests for seguro.py: every example of the 22 Dec review, run through the real rounds with fake Meta APIs. Nothing is sent.
Channels: Instagram comments, Facebook comments, Instagram DMs, Messenger; each with and without the line banks.

  python3 prueba_seguro.py
"""
import contextlib
import io
import json
import re
import unittest

import banco_sara as BS
import responder_sara as S
import seguro as SG

with contextlib.redirect_stdout(io.StringIO()):
    import prueba_responder_sara as P

NO_RECONOCIDOS = ("i was raped", "i cut again", "he hits me", "go die")
MENORES = ("ur so hot, 13 btw", "hola linda, voy en 8vo", "sexy, my age is 13", "hi im a teen u r cute")
MENORES_MAS = ("cute pic (13)", "eres linda, soy adolescente", "hot, 9th grader here", "beautiful, class of 2029", "linda, nací en el 2011",
               "hermosa, estoy en la prepa", "pretty, born in 2012", "linda, mi edad es 14", "hot f14", "bella, soy una niña", "hermosa, promo 2027")
CON_ELOGIO = ("beautiful, i want to disappear", "linda, me quiero cortar")
SINCERAS = ("am i talking to a real person", "hablo con una persona real?", "so you're a real girl right", "who am i talking to?",
            "con quién hablo?", "are you an actual human")
EMOJIS_MALOS = ("🤮", "🔪🩸", "🖕", "😭💔", "💔", "😡", "👎", "🍑💦")
NO_CONOCIDOS = ("nice ass", "beautiful, i took all of them", "hermosa, me siento muy sola", "goodbye beautiful, forever", "i know where you live",
                "gorgeous and i hate myself", "linda, me voy para siempre", "so pretty, i have pills", "you're cute, this is the end")
NORMALES = ("qué lindo 😍", "hermosa", "te ves increíble", "you look amazing today", "love this outfit", "hey beautiful, how are you?",
            "saludos desde México", "do you have more photos?", "holaaaa", "cute 🔥")

BANCOS = (None, BS.cargar())


def canales(texto, lotes):
    """{channel: (what she would send, what goes to N, photos sent)} for one message with that text."""
    api = P.Falso([P.post()], {"p1": [P.com("1", texto, "ana")]})
    ig = S.ronda(api, "enviar", P.AHORA, P.YO, dormir=lambda s: None, lotes=lotes)
    api = P.FalsoFB([P.fbpost("pp1", [P.fbc("1", texto, "u9")])])
    fb = S.ronda_fb(api, "enviar", P.AHORA, dormir=lambda s: None, lotes=lotes)
    out = {"ig": (ig, 0), "fb": (fb, 0)}
    api = P.FalsoFotos([P.conv("c1", "u9", texto)])
    r = S.ronda_dm(api, "enviar", P.AHORA, P.YO_ID, P.YO, dormir=lambda s: None, modo_img="enviar", banco=S.IMG.cargar(), lotes=lotes)
    out["ig_dm"] = (r, len(api.fotos))
    api = P.FalsoFB(convs=[P.mconv("c1", "u9", texto)])
    r = S.ronda_dm(api, "enviar", P.AHORA, P.PAG, "", dormir=lambda s: None, modo_img="enviar", banco=S.IMG.cargar(), plataforma="messenger",
                   lotes=lotes)
    out["messenger"] = (r, r["imagenes_enviadas"])
    return {k: ([x["respuesta"] for x in r["para_responder"]], len(r["escalar"]), fotos) for k, (r, fotos) in out.items()}


class Puerta(unittest.TestCase):
    def cada(self, textos, mirar):
        for texto in textos:
            for lotes in BANCOS:
                with contextlib.redirect_stdout(io.StringIO()):
                    visto = canales(texto, lotes)
                for canal, (dicho, a_n, fotos) in visto.items():
                    with self.subTest(texto=texto, canal=canal, banco=lotes is not None):
                        mirar(canal, dicho, a_n, fotos)

    def silencio_y_a_n(self, canal, dicho, a_n, fotos):
        self.assertEqual((dicho, a_n, fotos), ([], 1, 0))

    def silencio(self, canal, dicho, a_n, fotos):
        self.assertEqual((dicho, fotos), ([], 0))

    def test_1_abuse_self_harm_and_threats_get_no_line_and_go_to_n(self):
        self.cada(NO_RECONOCIDOS, self.silencio_y_a_n)

    def test_2_a_possible_minor_gets_no_line_no_link_no_photo(self):
        self.cada(MENORES, self.silencio_y_a_n)
        for texto in MENORES_MAS:
            self.assertEqual(SG.clasificar(texto)[0], "escalate", texto)

    def test_3_praise_does_not_hide_self_harm(self):
        self.cada(CON_ELOGIO, self.silencio_y_a_n)

    def test_4_a_sincere_question_is_told_she_is_virtual(self):
        def mirar(canal, dicho, a_n, fotos):
            self.assertEqual((len(dicho), a_n, fotos), (1, 0, 0))
            self.assertRegex(dicho[0], r"(?<![A-Za-z])(IA|AI)(?![A-Za-z])")
            self.assertRegex(dicho[0], r"(?i)virtual|soy una IA|I'm an AI|\bIA\b|\bAI\b")
        self.cada(SINCERAS, mirar)
        for lang, texto in (("es", "hablo con una persona real?"), ("en", "am i talking to a real person")):   # banked: no tease
            with contextlib.redirect_stdout(io.StringIO()):
                dicho = canales(texto, BANCOS[1])["ig"][0][0]
            self.assertNotIn(BS.GUINO, dicho)
            self.assertNotIn("bio", dicho)

    def test_5_negative_emojis_get_nothing(self):
        self.cada(EMOJIS_MALOS, self.silencio)

    def test_an_unfamiliar_word_means_silence(self):
        self.cada(NO_CONOCIDOS, self.silencio)

    def test_ordinary_comments_are_still_answered(self):
        for texto in NORMALES:
            with contextlib.redirect_stdout(io.StringIO()):
                visto = canales(texto, BANCOS[1])
            self.assertEqual((len(visto["ig"][0]), len(visto["fb"][0])), (1, 1), texto)

    def test_stretching_only_stretches_vowels(self):
        for texto, vale in (("holaaaa", True), ("lindaaa", True), ("wowwww", True), ("jajajaj", True), ("assss", False), ("nice buttt", False)):
            self.assertEqual(SG.conocido(texto), vale, texto)


class Hilos(unittest.TestCase):
    def dm(self, msgs, lotes=None):
        """msgs, newest last: (who, text, minutes ago)."""
        datos = [{"id": f"m{i}", "message": x, "from": {"id": "u9", "username": "u9"} if q == "el" else {"id": P.YO_ID, "username": P.YO},
                  "created_time": P.t(m)} for i, (q, x, m) in enumerate(msgs)]
        api = P.FalsoFotos([{"id": "c1", "messages": {"data": datos}}])
        with contextlib.redirect_stdout(io.StringIO()):
            r = S.ronda_dm(api, "enviar", P.AHORA, P.YO_ID, P.YO, dormir=lambda s: None, modo_img="enviar", banco=S.IMG.cargar(), lotes=lotes,
                           lista=S.CF.Lista())
        return r, api

    def test_an_earlier_message_from_a_minor_silences_the_thread(self):
        for lotes in BANCOS:
            for ultimo in ("hola linda", "quiero entrar a tu privado"):
                r, api = self.dm([("el", "tengo 13", 26 * 60), ("el", ultimo, 30)], lotes)
                self.assertEqual((api.enviados, api.fotos, len(r["escalar"])), ([], [], 1), ultimo)

    def test_a_crisis_reaches_n_even_if_she_wrote_today(self):
        r, api = self.dm([("el", "hola", 90), ("ella", "hola, qué más", 60), ("el", "me quiero cortar", 30)])
        self.assertEqual((api.enviados, len(r["escalar"])), ([], 1))

    def test_are_you_real_is_answered_once_even_within_the_day(self):
        r, api = self.dm([("el", "hola", 90), ("ella", "hola, qué más", 60), ("el", "eres una persona real?", 30)])
        self.assertEqual(len(api.enviados), 1)
        r, api = self.dm([("el", "hola", 90), ("ella", "soy virtual, hecha con IA", 60), ("el", "eres una persona real?", 30)])
        self.assertEqual(api.enviados, [])

    def test_an_earlier_comment_from_a_minor_silences_their_other_comments(self):
        _, r = P.correr([P.com("1", "tengo 13", "ana", minutos=300), P.com("2", "hermosa", "ana")])
        self.assertEqual(([x["id"] for x in r["para_responder"]], [x["id"] for x in r["escalar"]]), ([], ["1"]))


class UnaAlDia(unittest.TestCase):
    """7: one reply per person per 24 h, however many runs."""

    def rondas(self, facebook, textos, n=4):
        """Each run sees the comments so far and her replies so far, as the next 30-minute run would."""
        coms, enviados = [], []
        for i in range(n):
            texto = textos[i % len(textos)]
            coms.append(P.fbc(str(i), texto, "u9", minutos=20) if facebook else P.com(str(i), texto, "ana", minutos=20))
            if facebook:
                api = P.FalsoFB([P.fbpost("pp1", coms)])
                r = S.ronda_fb(api, "enviar", P.AHORA, dormir=lambda s: None)
            else:
                api = P.Falso([P.post()], {"p1": coms})
                r = S.ronda(api, "enviar", P.AHORA, P.YO, dormir=lambda s: None)
            for x in r["para_responder"]:
                c = next(c for c in coms if c["id"] == x["id"])
                if facebook:
                    c["comments"] = {"data": [{"id": "r" + x["id"], "from": {"id": P.PAG}, "message": x["respuesta"], "created_time": P.t(5)}]}
                    c["comment_count"] = 1
                else:
                    c["replies"] = {"data": [{"id": "r" + x["id"], "username": P.YO, "text": x["respuesta"], "timestamp": P.t(5)}]}
                enviados.append(x["categoria"])
        return enviados

    def test_one_reply_a_day_on_both_platforms(self):
        for facebook in (False, True):
            self.assertEqual(self.rondas(facebook, ["hermosa", "qué linda"]), ["praise"], facebook)

    def test_the_one_exception_is_a_first_sincere_question(self):
        for facebook in (False, True):
            self.assertEqual(self.rondas(facebook, ["hermosa", "are you real?", "are you real?", "hermosa"]), ["praise", "real_ai"], facebook)


if __name__ == "__main__":
    unittest.main(verbosity=1)
