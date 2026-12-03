try:
    from .hardware import leds, motors, serial_link, sensors
except ImportError:
    from hardware import leds, motors, serial_link, sensors

PORT = serial_link.port
BAUD_RATE = serial_link.baud_rate
ser = serial_link.connection
etat_led = leds.to_dict()

def envoyer_commande(cmd):
    """Envoie une commande texte à l'Arduino via le port série."""
    serial_link.send(cmd)

# --- MOTOR CONTROL FUNCTIONS ---
def forward():
    motors.forward()
    leds.set_left(True)
    leds.set_right(True)
    etat_led.update(leds.to_dict())

def backward():
    motors.backward()
    leds.all_off()
    etat_led.update(leds.to_dict())

def stop():
    motors.stop()
    leds.all_off()
    etat_led.update(leds.to_dict())

def turn_right():
    motors.turn_right()
    leds.set_left(True)
    leds.set_right(False)
    etat_led.update(leds.to_dict())

def turn_left():
    motors.turn_left()
    leds.set_left(False)
    leds.set_right(True)
    etat_led.update(leds.to_dict())

def backward_turn_right():
    motors.backward_turn_right()
    leds.set_left(True)
    leds.set_right(False)
    etat_led.update(leds.to_dict())

def backward_turn_left():
    motors.backward_turn_left()
    leds.set_left(False)
    leds.set_right(True)
    etat_led.update(leds.to_dict())

# --- FONCTION DE LECTURE DES CAPTEURS ULTRASONS ---
def get_distances():
    """Lit et retourne un tuple (distance_avant, distance_arriere) depuis l'Arduino."""
    return sensors.get_distances()