"""Tests des gestes du HandController (doigts, commandes et geste du donut)."""
import unittest

from tests import _stubs
from tests._stubs import Point

_stubs.install()
hc = _stubs.load_file("hand_controller_app", "HandController/HandController.py")


def make_hand(handedness, thumb_open, fingers_open):
    """Construit 21 points pour une main.

    fingers_open : 4 booléens (index, majeur, annulaire, auriculaire).
    """
    points = [Point(0.5, 0.5) for _ in range(21)]
    # Pouce : la main droite (après miroir) ouvre vers la gauche (x plus petit)
    points[3] = Point(0.5, 0.5)
    if handedness == "Right":
        points[4] = Point(0.4 if thumb_open else 0.6, 0.5)
    else:
        points[4] = Point(0.6 if thumb_open else 0.4, 0.5)
    for tip, is_open in zip(hc.FINGER_TIPS, fingers_open):
        points[tip - 2] = Point(0.5, 0.5)
        points[tip] = Point(0.5, 0.3 if is_open else 0.7)
    return points


OPEN = [1, 1, 1, 1, 1]
CLOSED = [0, 0, 0, 0, 0]
INDEX = [0, 1, 0, 0, 0]


def donut_hands():
    """Les deux mains forment un cercle : index qui se touchent en haut, pouces en bas."""
    left = [Point(0.5, 0.5) for _ in range(21)]
    right = [Point(0.5, 0.5) for _ in range(21)]
    # Paume : largeur 0.2 pour chaque main
    left[5], left[17] = Point(0.30, 0.60), Point(0.10, 0.60)
    right[5], right[17] = Point(0.70, 0.60), Point(0.90, 0.60)
    # Poignets de chaque côté du cercle
    left[0] = Point(0.20, 0.80)
    right[0] = Point(0.80, 0.80)
    # Bouts des index qui se touchent en haut, pouces qui se touchent en bas
    left[8], right[8] = Point(0.49, 0.30), Point(0.51, 0.30)
    left[4], right[4] = Point(0.49, 0.50), Point(0.51, 0.50)
    return {"Left": left, "Right": right}


class DetectFingersTests(unittest.TestCase):
    def test_main_droite_ouverte(self):
        hand = make_hand("Right", True, [True] * 4)
        self.assertEqual(hc.detect_fingers(hand, "Right"), OPEN)

    def test_main_gauche_fermee(self):
        hand = make_hand("Left", False, [False] * 4)
        self.assertEqual(hc.detect_fingers(hand, "Left"), CLOSED)

    def test_index_seulement(self):
        hand = make_hand("Left", False, [True, False, False, False])
        self.assertEqual(hc.detect_fingers(hand, "Left"), INDEX)

    def test_pouce_inverse_selon_la_main(self):
        right_hand = make_hand("Right", True, [False] * 4)
        # Les mêmes points vus comme une main gauche : le pouce est considéré fermé
        self.assertEqual(hc.detect_fingers(right_hand, "Right")[0], 1)
        self.assertEqual(hc.detect_fingers(right_hand, "Left")[0], 0)


class RecognizeCommandTests(unittest.TestCase):
    CASES = [
        (OPEN, OPEN, "arret"),
        (CLOSED, CLOSED, "avancer"),
        (CLOSED, OPEN, "droite"),
        (OPEN, CLOSED, "gauche"),
        (INDEX, INDEX, "reculer"),
        (INDEX, CLOSED, "reculer_droite"),
        (CLOSED, INDEX, "reculer_gauche"),
    ]

    def test_tous_les_gestes(self):
        for left, right, expected in self.CASES:
            with self.subTest(expected=expected):
                hands = {"Left": left, "Right": right}
                self.assertEqual(hc.recognize_command(hands, {}), expected)

    def test_une_seule_main(self):
        self.assertIsNone(hc.recognize_command({"Left": OPEN}, {}))
        self.assertIsNone(hc.recognize_command({}, {}))

    def test_geste_inconnu(self):
        hands = {"Left": [1, 0, 1, 0, 1], "Right": OPEN}
        self.assertIsNone(hc.recognize_command(hands, {}))

    def test_donut_prioritaire(self):
        # Même si les doigts donnent "arret", le cercle des deux mains gagne
        hands = {"Left": OPEN, "Right": OPEN}
        self.assertEqual(hc.recognize_command(hands, donut_hands()), "donut")


class RecognizeDonutTests(unittest.TestCase):
    def test_cercle_reconnu(self):
        self.assertTrue(hc.recognize_donut(donut_hands()))

    def test_une_seule_main(self):
        self.assertFalse(hc.recognize_donut({"Left": donut_hands()["Left"]}))

    def test_index_trop_loin(self):
        hands = donut_hands()
        hands["Left"][8] = Point(0.20, 0.30)
        self.assertFalse(hc.recognize_donut(hands))

    def test_pouces_au_dessus_des_index(self):
        hands = donut_hands()
        for hand in hands.values():
            hand[4], hand[8] = hand[8], hand[4]
        self.assertFalse(hc.recognize_donut(hands))

    def test_poignets_du_meme_cote(self):
        hands = donut_hands()
        hands["Right"][0] = Point(0.15, 0.80)
        self.assertFalse(hc.recognize_donut(hands))

    def test_paume_de_taille_nulle(self):
        hands = {"Left": [Point(0.5, 0.5)] * 21, "Right": [Point(0.5, 0.5)] * 21}
        self.assertFalse(hc.recognize_donut(hands))

    def test_accepte_les_points_de_l_api_tasks(self):
        # L'API MediaPipe Tasks donne une simple liste de points (pas .landmark)
        hands = donut_hands()
        self.assertIsInstance(hands["Left"], list)
        self.assertTrue(hc.recognize_donut(hands))


class LandmarkDistanceTests(unittest.TestCase):
    def test_distance(self):
        self.assertAlmostEqual(hc.landmark_distance(Point(0, 0), Point(3, 4)), 5.0)


class ConfigTests(unittest.TestCase):
    def test_id_de_la_voiture_lu_dans_config(self):
        import configparser

        config = configparser.ConfigParser()
        config.read(_stubs.ROOT / "config.ini")
        self.assertEqual(hc.SMART_CAR_ID, config["SmartCar"]["obj_id"])


if __name__ == "__main__":
    unittest.main()
