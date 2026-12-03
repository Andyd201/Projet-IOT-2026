class UltrasonicSensors:
    """Lit les distances avant et arrière reçues depuis l'Arduino."""

    def __init__(self, serial_link):
        self.serial_link = serial_link

    def read_distances(self):
        line = self.serial_link.read_latest_line()
        if not line or "," not in line:
            return 0.0, 0.0

        try:
            front, rear = line.split(",", 1)
            return float(front.strip()), float(rear.strip())
        except ValueError:
            return 0.0, 0.0

    def get_distances(self):
        return self.read_distances()
