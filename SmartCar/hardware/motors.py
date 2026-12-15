import threading


class Motors:
    """Contrôle les moteurs gauche et droit de la SmartCar."""

    def __init__(self, serial_link):
        self.serial_link = serial_link
        self._lock = threading.RLock()

    def _send_commands(self, *commands):
        with self._lock:
            for command in commands:
                self.serial_link.send(command)

    def forward(self):
        self._send_commands("G_ON", "D_ON")

    def backward(self):
        self._send_commands("G_REV", "D_REV")

    def stop(self):
        self._send_commands("G_OFF", "D_OFF")

    def turn_right(self):
        # Les deux moteurs s'aident : la roue gauche avance, la droite recule
        # -> la voiture pivote sur place vers la droite (comme la télécommande IR)
        self._send_commands("G_ON", "D_REV")

    def turn_left(self):
        # La roue gauche recule, la droite avance -> pivote sur place vers la gauche
        self._send_commands("G_REV", "D_ON")

    def backward_turn_right(self):
        self._send_commands("G_REV", "D_OFF")

    def backward_turn_left(self):
        self._send_commands("G_OFF", "D_REV")

    def left_forward(self):
        self._send_commands("G_ON")

    def left_backward(self):
        self._send_commands("G_REV")

    def left_stop(self):
        self._send_commands("G_OFF")

    def right_forward(self):
        self._send_commands("D_ON")

    def right_backward(self):
        self._send_commands("D_REV")

    def right_stop(self):
        self._send_commands("D_OFF")
