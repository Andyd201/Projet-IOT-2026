class LEDs:
    """Suit l'état logique des LED gauche et droite."""

    def __init__(self):
        self.left = False
        self.right = False

    @property
    def left_on(self):
        return self.left

    @property
    def right_on(self):
        return self.right

    def set_left(self, state):
        self.left = bool(state)

    def set_right(self, state):
        self.right = bool(state)

    def all_off(self):
        self.left = False
        self.right = False

    def to_dict(self):
        return {
            "gauche": self.left,
            "droite": self.right,
        }
