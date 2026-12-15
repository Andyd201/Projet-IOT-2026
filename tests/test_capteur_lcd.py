"""Tests du capteur ALIVEcode, de lcd_outil et de distance.py (branche D2ca)."""
import io
import threading
import unittest
from contextlib import redirect_stdout
from unittest import mock

from tests import _stubs

_stubs.install()
import lcd_outil  # noqa: E402
import distance  # noqa: E402

with mock.patch("time.sleep"):
    capteur_app = _stubs.load_file("capteur_app", "capteur/capteur.py")


class FakeSer:
    def __init__(self, lines):
        self.lines = list(lines)
        self.is_open = True

    @property
    def in_waiting(self):
        return len(self.lines)

    def readline(self):
        return self.lines.pop(0)


class LcdOutilTests(unittest.TestCase):
    def read(self, lines):
        with mock.patch.object(lcd_outil, "ser", FakeSer(lines)):
            return lcd_outil.get_distances()

    def test_derniere_mesure(self):
        self.assertEqual(self.read([b"10,20\n", b"33.5,44\n"]), (33.5, 44.0))

    def test_rien_a_lire(self):
        self.assertEqual(self.read([]), (0.0, 0.0))

    def test_ligne_invalide(self):
        self.assertEqual(self.read([b"abc,def\n"]), (0.0, 0.0))
        self.assertEqual(self.read([b"pas de virgule\n"]), (0.0, 0.0))

    def test_sans_port_serie(self):
        with mock.patch.object(lcd_outil, "ser", None):
            self.assertEqual(lcd_outil.get_distances(), (0.0, 0.0))


class DistanceTests(unittest.TestCase):
    def affiche(self, avant, arriere):
        out = io.StringIO()
        with redirect_stdout(out):
            distance.afficher_distances(avant, arriere)
        return out.getvalue()

    def test_alertes(self):
        self.assertIn("AVANT", self.affiche(10, 100))
        self.assertIn("ARRIÈRE", self.affiche(100, 10))
        self.assertNotIn("ALERTE", self.affiche(100, 100))
        self.assertNotIn("ALERTE", self.affiche(0, 0))  # 0 = pas de mesure

    def test_surveillance_s_arrete(self):
        stop = threading.Event()
        stop.wait = mock.MagicMock()

        def lecture():
            stop.set()
            return 12.0, 34.0

        with mock.patch.object(distance.lcd_outil, "get_distances", lecture), \
                redirect_stdout(io.StringIO()) as out:
            distance.surveiller_distance(stop, intervalle=0)
        self.assertIn("12.0 cm", out.getvalue())


class CapteurTests(unittest.TestCase):
    def setUp(self):
        capteur_app.capteur.update_doc.reset_mock()

    def test_allumer_et_eteindre(self):
        with redirect_stdout(io.StringIO()):
            capteur_app.allumer(None)
            capteur_app.capteur.update_doc.assert_called_with(
                {"/doc/led_droite": True, "/doc/led_gauche": True})
            capteur_app.eteindre(None)
            capteur_app.capteur.update_doc.assert_called_with(
                {"/doc/led_droite": False, "/doc/led_gauche": False})

    def test_boucle_filtre_anti_zero(self):
        lectures = iter([(20.0, 30.0), (0.0, 0.0)])

        def fake():
            try:
                return next(lectures)
            except StopIteration:
                raise KeyboardInterrupt

        with mock.patch.object(capteur_app.lcd_outil, "get_distances", fake), \
                mock.patch.object(capteur_app.time, "sleep"):
            capteur_app.start()

        docs = [c.args[0] for c in capteur_app.capteur.update_doc.call_args_list]
        self.assertEqual(len(docs), 2)
        self.assertEqual(docs[1], {"/doc/distance_avant": 20.0, "/doc/distance_arriere": 30.0,
                                   "/doc/lcd_texte": "Av:20cm | Ar:30cm"})

    def test_alerte_distance(self):
        out = io.StringIO()
        with redirect_stdout(out):
            capteur_app.distance_changes({"/doc/distance_avant": 5})
            capteur_app.distance_changes({"/doc/distance_avant": 50})
            capteur_app.distance_changes({})
        self.assertEqual(out.getvalue().count("Alerte"), 1)

    def test_evenements_branches(self):
        self.assertIs(capteur_app.capteur.start_callback, capteur_app.start)
        self.assertIn("allumer_led", capteur_app.capteur.actions)
        self.assertIn("eteindre_led", capteur_app.capteur.actions)
        self.assertEqual(capteur_app.capteur.listeners[0][0], ["/doc/distance_avant"])


if __name__ == "__main__":
    unittest.main()
