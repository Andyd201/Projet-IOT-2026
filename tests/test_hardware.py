"""Tests du package SmartCar/hardware (moteurs, LED, capteurs, port série)."""
import unittest
from unittest import mock

from tests import _stubs

_stubs.install()
import sys  # noqa: E402

import hardware.serial_link  # noqa: E402,F401
from hardware.leds import LEDs  # noqa: E402
from hardware.motors import Motors  # noqa: E402
from hardware.serial_link import DEFAULT_PORT, SerialLink  # noqa: E402
from hardware.ultrasonic_sensors import UltrasonicSensors  # noqa: E402


class FakeConnection:
    def __init__(self, lines):
        self.lines = list(lines)
        self.is_open = True

    @property
    def in_waiting(self):
        return len(self.lines)

    def readline(self):
        return self.lines.pop(0)


def link_with(lines):
    link = object.__new__(SerialLink)
    link.port, link.baud_rate = "TEST", 9600
    link.connection = FakeConnection(lines)
    return link


class MotorsTests(unittest.TestCase):
    CASES = {
        "forward": ["G_ON", "D_ON"],
        "backward": ["G_REV", "D_REV"],
        "stop": ["G_OFF", "D_OFF"],
        "turn_right": ["G_ON", "D_REV"],  # les deux moteurs s'aident
        "turn_left": ["G_REV", "D_ON"],
        "backward_turn_right": ["G_REV", "D_OFF"],
        "backward_turn_left": ["G_OFF", "D_REV"],
        "left_forward": ["G_ON"],
        "left_backward": ["G_REV"],
        "right_forward": ["D_ON"],
        "right_backward": ["D_REV"],
    }

    def test_commandes_envoyees_a_l_arduino(self):
        for method, expected in self.CASES.items():
            with self.subTest(method=method):
                link = mock.MagicMock()
                getattr(Motors(link), method)()
                self.assertEqual([c.args[0] for c in link.send.call_args_list], expected)


class LedsTests(unittest.TestCase):
    def test_etat(self):
        leds = LEDs()
        leds.set_left(1)
        self.assertEqual(leds.to_dict(), {"gauche": True, "droite": False})
        leds.set_right(True)
        leds.all_off()
        self.assertFalse(leds.left_on or leds.right_on)


class UltrasonicSensorsTests(unittest.TestCase):
    def read(self, line):
        link = mock.MagicMock()
        link.read_latest_line.return_value = line
        return UltrasonicSensors(link).get_distances()

    def test_lecture_valide(self):
        self.assertEqual(self.read("12.5, 40"), (12.5, 40.0))

    def test_lignes_invalides(self):
        for line in (None, "", "abc", "12;40", "x,y"):
            with self.subTest(line=line):
                self.assertEqual(self.read(line), (0.0, 0.0))


class SerialLinkTests(unittest.TestCase):
    def test_port_par_defaut_selon_le_systeme(self):
        import os

        self.assertEqual(DEFAULT_PORT, "COM4" if os.name == "nt" else "/dev/ttyACM0")

    def test_sans_arduino_rien_ne_plante(self):
        link = SerialLink(port="NOPE", startup_delay=0)
        self.assertFalse(link.is_open)
        self.assertFalse(link.send("G_ON"))
        self.assertIsNone(link.read_latest_line())

    def test_garde_la_derniere_ligne(self):
        link = link_with([b"10,20\n", b"30,40\n", b"\n"])
        self.assertEqual(link.read_latest_line(), "30,40")

    def test_ligne_illisible(self):
        link = link_with([b"\xff\xfe\n"])
        self.assertIsNone(link.read_latest_line())

    def test_envoi(self):
        link = link_with([])
        link.connection.write = mock.MagicMock()
        self.assertTrue(link.send("D_ON"))
        link.connection.write.assert_called_once_with(b"D_ON\n")

    def test_module_utilise_le_faux_serial(self):
        self.assertTrue(getattr(sys.modules["hardware.serial_link"].serial, "_is_stub", False))


if __name__ == "__main__":
    unittest.main()
