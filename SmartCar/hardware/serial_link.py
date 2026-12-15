import os
import time

import serial

# COM4 sur Windows, /dev/ttyACM0 sur le Raspberry Pi (vérifier avec : ls /dev/ttyACM*)
DEFAULT_PORT = "COM4" if os.name == "nt" else "/dev/ttyACM0"


class SerialLink:
    """Gère la connexion série unique avec l'Arduino."""

    def __init__(self, port=DEFAULT_PORT, baud_rate=9600, timeout=1, startup_delay=2):
        self.port = port
        self.baud_rate = baud_rate
        self.connection = None

        try:
            self.connection = serial.Serial(port, baud_rate, timeout=timeout)
            time.sleep(startup_delay)
            print(f"Connexion série établie sur {port}")
        except Exception as error:
            print(f"Erreur de connexion série : {error}")

    @property
    def is_open(self):
        return bool(
            self.connection
            and getattr(self.connection, "is_open", False)
        )

    def send(self, command):
        """Envoie une commande textuelle terminée par un saut de ligne."""
        if not self.is_open:
            return False

        self.connection.write((command + "\n").encode("ascii"))
        return True

    def read_latest_line(self, encoding="utf-8"):
        """Lit la dernière ligne disponible et ignore les lignes incomplètes."""
        if not self.is_open:
            return None

        latest_line = None
        try:
            while self.connection.in_waiting > 0:
                raw_line = self.connection.readline()
                line = raw_line.decode(encoding).strip()
                if line:
                    latest_line = line
        except (UnicodeDecodeError, serial.SerialException):
            return None

        return latest_line

    def close(self):
        if self.connection and getattr(self.connection, "is_open", False):
            self.connection.close()
