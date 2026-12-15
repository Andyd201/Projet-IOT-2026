"""Tests des actions de la SmartCar (cloud, sécurité obstacles, donut, panneaux IA)."""
import unittest
from unittest import mock

from tests import _stubs

_stubs.install()
car = _stubs.load_file("smartcar_app", "SmartCar/SmartCar.py")

MOUVEMENTS = ["avancer", "reculer", "droite", "gauche", "reculer_droite", "reculer_gauche", "donut"]


class SmartCarTestCase(unittest.TestCase):
    def setUp(self):
        self.motors = mock.MagicMock()
        self.leds = mock.MagicMock()
        patches = [
            mock.patch.object(car, "motors", self.motors),
            mock.patch.object(car, "leds", self.leds),
            mock.patch.object(car, "avant_bloque", False),
            mock.patch.object(car, "arriere_bloque", False),
            mock.patch.object(car, "mouvement_actuel", "arret"),
            mock.patch.object(car, "action_jusqua", 0.0),
        ]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)
        car.SmartCar.update_doc.reset_mock()

    def last_doc(self):
        return car.SmartCar.update_doc.call_args[0][0]


class ActionsTests(SmartCarTestCase):
    def test_avancer(self):
        self.assertTrue(car.avancer(None))
        self.motors.forward.assert_called_once()
        self.assertEqual(car.mouvement_actuel, "avancer")
        self.assertTrue(self.last_doc()["/doc/avancer"])

    def test_reculer(self):
        self.assertTrue(car.reculer(None))
        self.motors.backward.assert_called_once()
        self.assertEqual(car.mouvement_actuel, "reculer")
        self.assertTrue(self.last_doc()["/doc/reculer"])

    def test_droite_et_gauche(self):
        car.droite(None)
        self.motors.turn_right.assert_called_once()
        self.assertTrue(self.last_doc()["/doc/droite"])
        car.gauche(None)
        self.motors.turn_left.assert_called_once()
        self.assertTrue(self.last_doc()["/doc/gauche"])

    def test_reculer_en_tournant(self):
        car.reculer_droite(None)
        self.motors.backward_turn_right.assert_called_once()
        self.assertEqual(car.mouvement_actuel, "reculer_a_droite")
        car.reculer_gauche(None)
        self.motors.backward_turn_left.assert_called_once()
        self.assertEqual(car.mouvement_actuel, "reculer_a_gauche")

    def test_arret(self):
        car.avancer(None)
        car.arret(None)
        self.motors.stop.assert_called()
        self.leds.all_off.assert_called()
        self.assertEqual(car.mouvement_actuel, "arret")
        self.assertFalse(any(self.last_doc().values()))

    def test_donut_fait_tourner_les_roues_en_sens_inverse(self):
        self.assertTrue(car.donut(None))
        self.motors.right_forward.assert_called_once()
        self.motors.left_backward.assert_called_once()
        self.assertEqual(car.mouvement_actuel, "donut")


class ObstacleTests(SmartCarTestCase):
    def test_avancer_bloque_par_obstacle_devant(self):
        car.avant_bloque = True
        for action in (car.avancer, car.droite, car.gauche):
            with self.subTest(action=action.__name__):
                self.motors.reset_mock()
                self.assertFalse(action(None))
                self.motors.stop.assert_called_once()
                self.assertEqual(car.mouvement_actuel, "arret")

    def test_reculer_autorise_avec_obstacle_devant(self):
        car.avant_bloque = True
        self.assertTrue(car.reculer(None))

    def test_reculer_bloque_par_obstacle_derriere(self):
        car.arriere_bloque = True
        for action in (car.reculer, car.reculer_droite, car.reculer_gauche):
            with self.subTest(action=action.__name__):
                self.motors.reset_mock()
                self.assertFalse(action(None))
                self.motors.stop.assert_called_once()

    def test_avancer_autorise_avec_obstacle_derriere(self):
        car.arriere_bloque = True
        self.assertTrue(car.avancer(None))

    def test_donut_bloque_si_obstacle_d_un_cote(self):
        for devant, derriere in ((True, False), (False, True)):
            with self.subTest(devant=devant, derriere=derriere):
                car.avant_bloque, car.arriere_bloque = devant, derriere
                self.motors.reset_mock()
                self.assertFalse(car.donut(None))
                self.motors.right_forward.assert_not_called()


class CommandeCloudAnnuleIaTests(SmartCarTestCase):
    def test_commande_manuelle_annule_l_action_ia(self):
        car.action_jusqua = 123.0
        generation = car.commande_generation
        car.avancer(None)
        self.assertEqual(car.action_jusqua, 0.0)
        self.assertEqual(car.commande_generation, generation + 1)

    def test_commande_ia_n_incremente_pas_la_generation(self):
        generation = car.commande_generation
        car.avancer(None, annuler_ia=False)
        self.assertEqual(car.commande_generation, generation)


class PanneauxTests(SmartCarTestCase):
    def test_panneau_stop(self):
        car.mouvement_actuel = "avancer"
        car.executer_action_panneau("stop", 10.0, car.commande_generation)
        self.motors.stop.assert_called()
        self.assertEqual(car.action_jusqua, 10.0 + car.STOP_DURATION)

    def test_panneau_droite_et_gauche(self):
        car.executer_action_panneau("right", 5.0, car.commande_generation)
        self.motors.turn_right.assert_called_once()
        self.assertEqual(car.action_jusqua, 5.0 + car.TURN_DURATION)
        car.executer_action_panneau("left", 6.0, car.commande_generation)
        self.motors.turn_left.assert_called_once()

    def test_panneau_tout_droit(self):
        car.executer_action_panneau("forward", 5.0, car.commande_generation)
        self.motors.forward.assert_called_once()
        self.assertEqual(car.action_jusqua, 0.0)

    def test_panneau_ignore_si_commande_manuelle_entre_temps(self):
        generation = car.commande_generation
        car.arret(None)  # commande du cloud pendant l'inférence
        car.executer_action_panneau("right", 5.0, generation)
        self.motors.turn_right.assert_not_called()

    def test_virage_bloque_par_obstacle_ne_programme_pas_de_reprise(self):
        car.avant_bloque = True
        car.executer_action_panneau("right", 5.0, car.commande_generation)
        self.assertEqual(car.action_jusqua, 0.0)

    def test_action_inconnue(self):
        car.executer_action_panneau("u-turn", 5.0, car.commande_generation)
        self.motors.assert_not_called()


class StartLoopTests(SmartCarTestCase):
    def run_loop(self, distances, mouvement):
        car.mouvement_actuel = mouvement
        lectures = iter(distances)

        def fake_distances():
            try:
                return next(lectures)
            except StopIteration:
                raise KeyboardInterrupt

        detector = mock.MagicMock()
        detector.detect.return_value = []
        with mock.patch.object(car, "get_distances", fake_distances), \
                mock.patch.object(car, "TrafficSignDetector", return_value=detector), \
                mock.patch.object(car.time, "sleep"):
            car.start()

    def test_arret_d_urgence_devant(self):
        self.run_loop([(10.0, 100.0)], "avancer")
        self.motors.stop.assert_called()
        self.assertEqual(car.mouvement_actuel, "arret")

    def test_arret_d_urgence_derriere(self):
        self.run_loop([(100.0, 5.0)], "reculer")
        self.motors.stop.assert_called()

    def test_filtre_anti_zero_garde_la_derniere_valeur(self):
        self.run_loop([(50.0, 60.0), (0.0, 0.0)], "arret")
        docs = [c[0][0] for c in car.SmartCar.update_doc.call_args_list
                if "/doc/distance_avant" in c[0][0]]
        self.assertEqual(docs[-1]["/doc/distance_avant"], 50.0)
        self.assertEqual(docs[-1]["/doc/distance_arriere"], 60.0)
        self.assertEqual(docs[-1]["/doc/lcd_texte"], "Av:50cm | Ar:60cm")

    def test_pas_d_arret_si_la_route_est_libre(self):
        self.run_loop([(100.0, 100.0)], "avancer")
        # Seul l'arrêt du "finally" en sortie de boucle
        self.assertEqual(self.motors.stop.call_count, 1)


class LiaisonCloudTests(unittest.TestCase):
    def test_toutes_les_actions_sont_branchees(self):
        attendues = MOUVEMENTS + ["arret", "allumer_led", "eteindre_led"]
        for action in attendues:
            with self.subTest(action=action):
                self.assertIn(action, car.SmartCar.actions)
        self.assertIs(car.SmartCar.actions["donut"], car.donut)
        self.assertIs(car.SmartCar.start_callback, car.start)

    def test_actions_led_ignorees(self):
        car.SmartCar.update_doc.reset_mock()
        self.assertIsNone(car.ignorer_action({"x": 1}))
        car.SmartCar.update_doc.assert_not_called()


class SeuilTests(unittest.TestCase):
    def test_stop_dessine_a_50_pourcent_accepte(self):
        self.assertLessEqual(car.CONFIANCE_MIN, 0.48)

    def test_detecteur_cree_avec_le_seuil(self):
        detector = mock.MagicMock()
        detector.detect.return_value = []
        with mock.patch.object(car, "TrafficSignDetector", return_value=detector) as cls, \
                mock.patch.object(car, "get_distances", side_effect=KeyboardInterrupt), \
                mock.patch.object(car, "motors"), mock.patch.object(car, "leds"):
            car.start()
        self.assertEqual(cls.call_args.kwargs["confidence"], car.CONFIANCE_MIN)


class ChoixModeleTests(unittest.TestCase):
    def test_variable_d_environnement_prioritaire(self):
        with mock.patch.dict(car.os.environ, {"TRAFFIC_SIGN_MODEL": "/tmp/x.tflite"}):
            self.assertEqual(str(car.choisir_modele()).replace("\\", "/"), "/tmp/x.tflite")

    def test_sans_modele_de_panneaux_utilise_yolov8n(self):
        with mock.patch.dict(car.os.environ, {}, clear=True), \
                mock.patch.object(car.Path, "exists", return_value=False):
            self.assertEqual(car.choisir_modele().name, "yolov8n.tflite")

    def test_modele_de_panneaux_si_present(self):
        with mock.patch.dict(car.os.environ, {}, clear=True), \
                mock.patch.object(car.Path, "exists", return_value=True):
            self.assertEqual(car.choisir_modele().name, "traffic_signs.tflite")


if __name__ == "__main__":
    unittest.main()
