class Motors:
    """Contrôle les moteurs gauche et droit de la SmartCar."""

    def __init__(self, serial_link):
        self.serial_link = serial_link

    def forward(self):
        self.serial_link.send("G_ON")
        self.serial_link.send("D_ON")

    def backward(self):
        self.serial_link.send("G_REV")
        self.serial_link.send("D_REV")

    def stop(self):
        self.serial_link.send("G_OFF")
        self.serial_link.send("D_OFF")

    def turn_right(self):
        self.serial_link.send("G_ON")
        self.serial_link.send("D_OFF")

    def turn_left(self):
        self.serial_link.send("G_OFF")
        self.serial_link.send("D_ON")

    def backward_turn_right(self):
        self.serial_link.send("G_REV")
        self.serial_link.send("D_OFF")

    def backward_turn_left(self):
        self.serial_link.send("G_OFF")
        self.serial_link.send("D_REV")

    def left_forward(self):
        self.serial_link.send("G_ON")

    def left_backward(self):
        self.serial_link.send("G_REV")

    def left_stop(self):
        self.serial_link.send("G_OFF")

    def right_forward(self):
        self.serial_link.send("D_ON")

    def right_backward(self):
        self.serial_link.send("D_REV")

    def right_stop(self):
        self.serial_link.send("D_OFF")
