"""Tests de l'IA des panneaux (politique de décision + post-traitement YOLO)."""
import tempfile
import unittest
from pathlib import Path

import numpy as np

from tests import _stubs

_stubs.install()
from traffic_sign_ai import Detection, TrafficSignDetector, TrafficSignPolicy  # noqa: E402


def det(label, confidence=0.9, box=(0, 0, 10, 10)):
    return Detection(label, confidence, box)


class PolicyTests(unittest.TestCase):
    def test_stop_immediat(self):
        policy = TrafficSignPolicy()
        self.assertEqual(policy.choose_action([det("stop")], 0.0), "stop")

    def test_virage_demande_deux_confirmations(self):
        policy = TrafficSignPolicy(confirmations=2)
        self.assertIsNone(policy.choose_action([det("turn right")], 0.0))
        self.assertEqual(policy.choose_action([det("turn right")], 0.1), "right")

    def test_image_vide_remet_le_compteur_a_zero(self):
        policy = TrafficSignPolicy(confirmations=2)
        policy.choose_action([det("turn left")], 0.0)
        policy.choose_action([], 0.1)
        self.assertIsNone(policy.choose_action([det("turn left")], 0.2))

    def test_changement_de_panneau_remet_le_compteur(self):
        policy = TrafficSignPolicy(confirmations=2)
        policy.choose_action([det("turn left")], 0.0)
        self.assertIsNone(policy.choose_action([det("turn right")], 0.1))
        self.assertEqual(policy.choose_action([det("turn right")], 0.2), "right")

    def test_cooldown(self):
        policy = TrafficSignPolicy(cooldown_seconds=5.0)
        self.assertEqual(policy.choose_action([det("stop")], 0.0), "stop")
        self.assertIsNone(policy.choose_action([det("stop")], 4.9))
        self.assertEqual(policy.choose_action([det("stop")], 5.0), "stop")

    def test_panneau_inconnu(self):
        policy = TrafficSignPolicy()
        self.assertIsNone(policy.choose_action([det("speed limit 30")], 0.0))

    def test_utilise_la_detection_la_plus_sure(self):
        policy = TrafficSignPolicy()
        detections = [det("stop", 0.95), det("turn left", 0.6)]
        self.assertEqual(policy.choose_action(detections, 0.0), "stop")

    def test_ignore_la_personne_qui_tient_le_panneau(self):
        policy = TrafficSignPolicy()
        detections = [det("person", 0.92), det("stop", 0.61)]
        self.assertEqual(policy.choose_action(detections, 0.0), "stop")

    def test_objets_sans_panneau_remettent_le_compteur(self):
        policy = TrafficSignPolicy(confirmations=2)
        policy.choose_action([det("turn left")], 0.0)
        policy.choose_action([det("person"), det("car")], 0.1)
        self.assertIsNone(policy.choose_action([det("turn left")], 0.2))

    def test_normalisation_des_noms(self):
        cas = {"Arrêt": "stop", "Turn_Right": "right", "virage-gauche": "left",
               "  Tout Droit ": "forward", "Panneau_Stop": "stop"}
        for label, attendu in cas.items():
            with self.subTest(label=label):
                policy = TrafficSignPolicy(confirmations=1)
                self.assertEqual(policy.choose_action([det(label)], 0.0), attendu)


def bare_detector(labels=("stop", "turn left", "turn right"), size=320):
    """Détecteur sans modèle TFLite (on teste seulement le post-traitement)."""
    detector = object.__new__(TrafficSignDetector)
    detector.labels = list(labels)
    detector.confidence = 0.5
    detector.iou_threshold = 0.45
    detector.input_width = detector.input_height = size
    detector.nchw = False
    detector.input = {"dtype": np.float32}
    return detector


class DetectorPostProcessingTests(unittest.TestCase):
    def test_lecture_des_labels(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "labels.txt"
            path.write_text("0 stop\n1: turn left\n\n2 turn right\n", encoding="utf-8")
            self.assertEqual(TrafficSignDetector._read_labels(path),
                             ["stop", "turn left", "turn right"])

    def test_fichier_labels_vide(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "labels.txt"
            path.write_text("\n\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                TrafficSignDetector._read_labels(path)

    def test_labels_du_projet(self):
        labels = TrafficSignDetector._read_labels(_stubs.SMARTCAR_DIR / "models" / "traffic_signs.txt")
        self.assertTrue(labels)

    def test_iou(self):
        self.assertEqual(TrafficSignDetector._iou((0, 0, 10, 10), (0, 0, 10, 10)), 1.0)
        self.assertEqual(TrafficSignDetector._iou((0, 0, 10, 10), (20, 20, 30, 30)), 0.0)
        self.assertAlmostEqual(TrafficSignDetector._iou((0, 0, 10, 10), (5, 0, 15, 10)), 50 / 150)

    def test_nms_garde_la_meilleure_boite(self):
        detector = bare_detector()
        detections = [det("stop", 0.6, (0, 0, 10, 10)), det("stop", 0.9, (1, 1, 11, 11)),
                      det("stop", 0.7, (50, 50, 60, 60)), det("turn left", 0.8, (0, 0, 10, 10))]
        result = detector._nms(detections)
        self.assertEqual([d.confidence for d in result], [0.9, 0.8, 0.7])

    def test_format_de_sortie_yolo(self):
        detector = bare_detector()
        rows, has_nms = detector._prediction_rows(np.zeros((1, 7, 2100)))
        self.assertEqual(rows.shape, (2100, 7))
        self.assertFalse(has_nms)
        _, has_nms = detector._prediction_rows(np.zeros((1, 300, 6)))
        self.assertTrue(has_nms)
        with self.assertRaises(ValueError):
            detector._prediction_rows(np.zeros((1, 9, 100)))

    def test_decode_remet_la_boite_a_l_echelle_de_l_image(self):
        detector = bare_detector()
        # Image 640x320 réduite à 320x160, bande grise de 80 px en haut et en bas
        row = np.array([160, 160, 32, 32, 0.1, 0.2, 0.9], dtype=np.float32)
        result = detector._decode([row], False, (320, 640, 3), 0.5, 0, 80)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0].label, "turn right")
        self.assertEqual(result[0].box, (288, 128, 352, 192))

    def test_decode_filtre_les_scores_faibles(self):
        detector = bare_detector()
        row = np.array([160, 160, 32, 32, 0.1, 0.2, 0.3], dtype=np.float32)
        self.assertEqual(detector._decode([row], False, (320, 320, 3), 1.0, 0, 0), [])

    def test_decode_coordonnees_normalisees(self):
        detector = bare_detector()
        row = np.array([0.1, 0.1, 0.2, 0.2, 0.95, 0], dtype=np.float32)
        result = detector._decode([row], True, (320, 320, 3), 1.0, 0, 0)
        self.assertEqual(result[0].box, (32, 32, 64, 64))

    def test_prepare_input_letterbox(self):
        detector = bare_detector(size=64)
        frame = np.zeros((32, 64, 3), dtype=np.uint8)
        tensor, scale, pad_x, pad_y = detector._prepare_input(frame)
        self.assertEqual(tensor.shape, (1, 64, 64, 3))
        self.assertEqual((scale, pad_x, pad_y), (1.0, 0, 16))
        self.assertAlmostEqual(float(tensor[0, 0, 0, 0]), 114 / 255, places=5)

    def test_prepare_input_nchw_et_rgba(self):
        detector = bare_detector(size=64)
        detector.nchw = True
        tensor, *_ = detector._prepare_input(np.zeros((64, 64, 4), dtype=np.uint8))
        self.assertEqual(tensor.shape, (1, 3, 64, 64))

    def test_prepare_input_image_invalide(self):
        with self.assertRaises(ValueError):
            bare_detector()._prepare_input(None)

    def test_quantification_aller_retour(self):
        details = {"dtype": np.uint8, "quantization": (1 / 255, 0)}
        values = np.array([0.0, 0.5, 1.0], dtype=np.float32)
        quantized = TrafficSignDetector._quantize(values, details)
        restored = TrafficSignDetector._dequantize(quantized, details)
        np.testing.assert_allclose(restored, values, atol=1 / 255)


class DecoupageTests(unittest.TestCase):
    def test_grille_couvre_toute_l_image_avec_chevauchement(self):
        tiles = TrafficSignDetector._tiles(2592, 1944, 2, 2, 0.25)
        self.assertEqual(len(tiles), 4)
        self.assertEqual(tiles[0][:2], (0, 0))
        self.assertEqual(tiles[-1][2:], (2592, 1944))
        self.assertGreater(tiles[0][2], tiles[1][0])  # les morceaux se chevauchent

    def test_grille_3x3(self):
        tiles = TrafficSignDetector._tiles(900, 600, 3, 3, 0.25)
        self.assertEqual(len(tiles), 9)
        self.assertEqual(tiles[-1][2:], (900, 600))

    def test_boites_remises_dans_l_image_complete_et_doublons_supprimes(self):
        detector = bare_detector()
        frame = np.zeros((200, 400, 3), dtype=np.uint8)

        def fake_detect(image):
            height, width = image.shape[:2]
            if (height, width) == (200, 400):  # image entière
                return [det("stop", 0.5, (300, 120, 340, 160))]
            # dans chaque morceau, le panneau (s'il y est) est trouvé avec plus de confiance
            return [det("stop", 0.9, (300 - offset[0], 120 - offset[1], 340 - offset[0], 160 - offset[1]))
                    for offset in [current[0]] if offset[0] <= 300 and offset[1] <= 120
                    and 340 <= offset[0] + width and 160 <= offset[1] + height]

        tiles = detector._tiles(400, 200, 2, 2, 0.25)
        current = [None]
        calls = iter([None] + tiles)

        def detect(image):
            tile = next(calls)
            current[0] = tile if tile else (0, 0)
            return fake_detect(image)

        detector.detect = detect
        result = detector.detect_tiled(frame)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0].box, (300, 120, 340, 160))
        self.assertEqual(result[0].confidence, 0.9)

    def test_grille_1x1_image_entiere_seulement(self):
        detector = bare_detector()
        detector.detect = lambda image: [det("stop", 0.7)]
        self.assertEqual(len(detector.detect_tiled(np.zeros((10, 10, 3)), grid=(1, 1))), 1)


class LabelsForModelTests(unittest.TestCase):
    """Le cas du Pi : modèle COCO (1, 84, 2100) avec la liste des 4 panneaux."""

    PANNEAUX = ["stop", "turn_right", "turn_left", "go_straight"]
    COCO = _stubs.SMARTCAR_DIR / "models" / "coco_labels.txt"

    def detector(self, output_shape):
        detector = bare_detector()
        detector.outputs = [{"shape": output_shape}]
        return detector

    def test_liste_correcte_gardee(self):
        detector = self.detector((1, 8, 2100))
        self.assertEqual(detector._labels_for_model(self.PANNEAUX, self.COCO), self.PANNEAUX)

    def test_modele_coco_bascule_sur_les_noms_coco(self):
        for shape in ((1, 84, 2100), (1, 2100, 84)):
            with self.subTest(shape=shape):
                labels = self.detector(shape)._labels_for_model(self.PANNEAUX, self.COCO)
                self.assertEqual(len(labels), 80)
                self.assertIn("stop", labels)

    def test_erreur_claire_sans_fichier_de_secours(self):
        with self.assertRaises(ValueError) as error:
            self.detector((1, 84, 2100))._labels_for_model(self.PANNEAUX, None)
        self.assertIn("80 classes", str(error.exception))

    def test_sortie_nms_non_verifiee(self):
        detector = self.detector((1, 300, 6))
        self.assertEqual(detector._labels_for_model(self.PANNEAUX, None), self.PANNEAUX)

    def test_coco_contient_le_stop_reconnu_par_la_politique(self):
        labels = TrafficSignDetector._read_labels(self.COCO)
        policy = TrafficSignPolicy()
        self.assertEqual(policy.choose_action([det(labels[11])], 0.0), "stop")


if __name__ == "__main__":
    unittest.main()
