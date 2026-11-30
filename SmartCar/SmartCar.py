# Documentation: https://alivecode.ca/docs/aliot
from aliot.aliot_obj import AliotObj
import time
try:
    from .hardware import leds, motors, sensors
except ImportError:
    from hardware import leds, motors, sensors


get_distances = sensors.get_distances

# Création de l'objet à partir du fichier de configuration
SmartCar = AliotObj("SmartCar")

CRITICAL_DISTANCE = 0  # Distance de sécurité en cm

# --- ACTIONS REÇUES DU CLOUD ---
def avancer(data):
    motors.forward()
    leds.set_left(True)
    leds.set_right(True)
    SmartCar.update_doc({
        "/doc/avancer": True,
        "/doc/reculer": False,
        "/doc/droite": False,
        "/doc/gauche": False,
        "/doc/led_droite": False,
        "/doc/led_gauche": False
    })

def reculer(data):
    motors.backward()
    leds.all_off()
    SmartCar.update_doc({
        "/doc/avancer": False,
        "/doc/reculer": True,
        "/doc/droite": False,
        "/doc/gauche": False,
        "/doc/led_droite": False,
        "/doc/led_gauche": False
    })

def droite(data):
    motors.turn_right()
    leds.set_left(True)
    leds.set_right(False)
    SmartCar.update_doc({
        "/doc/avancer": False,
        "/doc/reculer": False,
        "/doc/droite": True,
        "/doc/gauche": False,
        "/doc/led_droite": True,
        "/doc/led_gauche": False
    })

def gauche(data):
    motors.turn_left()
    leds.set_left(False)
    leds.set_right(True)
    SmartCar.update_doc({
        "/doc/avancer": False,
        "/doc/reculer": False,
        "/doc/droite": False,
        "/doc/gauche": True,
        "/doc/led_droite": False,
        "/doc/led_gauche": True
    })

def arret(data):
    motors.stop()
    leds.all_off()
    SmartCar.update_doc({
        "/doc/avancer": False,
        "/doc/reculer": False,
        "/doc/droite": False,
        "/doc/gauche": False,
        "/doc/led_droite": False,
        "/doc/led_gauche": False
    })

def reculer_droite(data):
    motors.backward_turn_right()
    leds.set_left(True)
    leds.set_right(False)
    SmartCar.update_doc({
        "/doc/avancer": False,
        "/doc/reculer": True,
        "/doc/droite": False,
        "/doc/gauche": True,
        "/doc/led_droite": False,
        "/doc/led_gauche": True
    })

def reculer_gauche(data):
    motors.backward_turn_left()
    leds.set_left(False)
    leds.set_right(True)
    SmartCar.update_doc({
        "/doc/avancer": False,
        "/doc/reculer": True,
        "/doc/droite": True,
        "/doc/gauche": False,
        "/doc/led_droite": True,
        "/doc/led_gauche": False
    })

# --- BOUCLE PRINCIPALE (CAPTEURS & CLOUD) ---
def start():
    derniere_avant = 0
    derniere_arriere = 0

    print("SmartCar connectée au cloud et prête !")
    
    while True:
        try:
            # 1. Lecture des distances via le port série
            avant_brut, arriere_brut = get_distances()
            
            # Filtre anti-zéro (garde la dernière valeur valide si le capteur renvoie 0)
            avant = avant_brut if avant_brut > 0 else derniere_avant
            if avant_brut > 0: derniere_avant = avant_brut

            arriere = arriere_brut if arriere_brut > 0 else derniere_arriere
            if arriere_brut > 0: derniere_arriere = arriere_brut
            
            texte_lcd = f"Av:{avant:.0f}cm | Ar:{arriere:.0f}cm"

            # 2. Sécurité anti-collision automatique à l'avant
            if avant < CRITICAL_DISTANCE and avant > 0:
                print(" Obstacle détecté à l'avant ! Arrêt d'urgence.")
                motors.stop()
                leds.all_off()
                SmartCar.update_doc({
                    "/doc/avancer": False,
                    "/doc/reculer": False,
                    "/doc/droite": False,
                    "/doc/gauche": False,
                    "/doc/led_droite": False,
                    "/doc/led_gauche": False
                })

            # 3. Envoi des mesures au Cloud Aliot
            SmartCar.update_doc({
                "/doc/distance_avant": avant,
                "/doc/distance_arriere": arriere,
                "/doc/lcd_texte": texte_lcd
            })

            time.sleep(0.5)
            
        except KeyboardInterrupt:
            motors.stop()
            break
        except Exception as e:
            print(f"Erreur dans la boucle principale : {e}")
            time.sleep(1)

# --- LIAISON DES ÉVÉNEMENTS ---
SmartCar.on_start(callback=start)

SmartCar.on_action_recv(action_id="avancer", callback=avancer)
SmartCar.on_action_recv(action_id="reculer", callback=reculer)
SmartCar.on_action_recv(action_id="droite", callback=droite)
SmartCar.on_action_recv(action_id="gauche", callback=gauche)
SmartCar.on_action_recv(action_id="arret", callback=arret)
SmartCar.on_action_recv(action_id="reculer_droite", callback=reculer_droite)
SmartCar.on_action_recv(action_id="reculer_gauche", callback=reculer_gauche)

# Connexion de l'objet au serveur ALIVEcode
SmartCar.run()