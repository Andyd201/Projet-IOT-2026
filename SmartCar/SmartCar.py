# Documentation: https://alivecode.ca/docs/aliot
from aliot.aliot_obj import AliotObj
import time
try:
    from .hardware import leds, motors, sensors
except ImportError:
    from hardware import leds, motors, sensors
from utils import (
    forward as avancer_voiture,
    backward as reculer_voiture,
    stop as arreter_voiture,
    turn_right as tourner_voiture_droite,
    turn_left as tourner_voiture_gauche,
    backward_turn_right as tourner_voiture_droite_reculer,
    backward_turn_left as tourner_voiture_gauche_reculer,
    get_distances
)


get_distances = sensors.get_distances

# Création de l'objet à partir du fichier de configuration
SmartCar = AliotObj("SmartCar")

CRITICAL_DISTANCE = 15  # Distance de sécurité en cm

avant_bloque = False
arriere_bloque = False
mouvement_actuel = "arret"

# --- ACTIONS REÇUES DU CLOUD ---
def avancer(data):
    global mouvement_actuel
    if avant_bloque:
        print("Obstacle devant")
        arret(data)
        return
    motors.forward()

    #avancer_voiture()
    mouvement_actuel = "avancer"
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
    global mouvement_actuel
    if arriere_bloque:
        print("Obstacle derrier")
        arret(data)
        return

    motors.backward()

    
    leds.all_off()
   #reculer_voiture()
    mouvement_actuel = "reculer"
    SmartCar.update_doc({
        "/doc/avancer": False,
        "/doc/reculer": True,
        "/doc/droite": False,
        "/doc/gauche": False,
        "/doc/led_droite": False,
        "/doc/led_gauche": False
    })

def droite(data):
    global mouvement_actuel
    if avant_bloque:
        print("Obstacle devant")
        arret(data)
        return
    motors.turn_right()
    leds.set_left(True)
    leds.set_right(False)
    mouvement_actuel = "droite"
    SmartCar.update_doc({
        "/doc/avancer": False,
        "/doc/reculer": False,
        "/doc/droite": True,
        "/doc/gauche": False,
        "/doc/led_droite": True,
        "/doc/led_gauche": False
    })

def gauche(data):
    global mouvement_actuel
    if avant_bloque:
        print("Obstacle devant")
        arret(data)
        return
    motors.turn_left()
    leds.set_left(False)
    leds.set_right(True)
    mouvement_actuel = "gauche"
    SmartCar.update_doc({
        "/doc/avancer": False,
        "/doc/reculer": False,
        "/doc/droite": False,
        "/doc/gauche": True,
        "/doc/led_droite": False,
        "/doc/led_gauche": True
    })

def arret(data):
    global mouvement_actuel
    motors.stop()
    leds.all_off()
    mouvement_actuel = "arret"
    SmartCar.update_doc({
        "/doc/avancer": False,
        "/doc/reculer": False,
        "/doc/droite": False,
        "/doc/gauche": False,
        "/doc/led_droite": False,
        "/doc/led_gauche": False
    })

def reculer_droite(data):
    global mouvement_actuel
    if arriere_bloque:
        print("Obstacle derrier")
        arret(data)
        return
    motors.backward_turn_right()
    leds.set_left(True)
    leds.set_right(False)
    mouvement_actuel = "reculer_a_droite"
    SmartCar.update_doc({
        "/doc/avancer": False,
        "/doc/reculer": True,
        "/doc/droite": False,
        "/doc/gauche": True,
        "/doc/led_droite": False,
        "/doc/led_gauche": True
    })

def reculer_gauche(data):
    global mouvement_actuel
    if arriere_bloque:
        print("Obstacle derrier")
        arret(data)
        return
    motors.backward_turn_left()
    leds.set_left(False)
    leds.set_right(True)
    mouvement_actuel = "reculer_a_gauche"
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
    global avant_bloque,arriere_bloque,mouvement_actuel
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

            avant_bloque = (0 < avant < CRITICAL_DISTANCE)
            arriere_bloque = (0 < arriere < CRITICAL_DISTANCE)
            
            
            texte_lcd = f"Av:{avant:.0f}cm | Ar:{arriere:.0f}cm"

            # 2. Sécurité anti-collision automatique à l'avant
            if avant_bloque and mouvement_actuel in ("avancer","droite","gauche"):
                print(" Obstacle détecté à l'avant ! Arrêt d'urgence.")
                arreter_voiture()
                mouvement_actuel = "arret"
                SmartCar.update_doc({
                    "/doc/avancer": False,
                    "/doc/reculer": False,
                    "/doc/droite": False,
                    "/doc/gauche": False,
                    "/doc/led_droite": False,
                    "/doc/led_gauche": False
                })
            # 3. Sécurité anti-collision automatique à l'arrière (avance autorisée)
            if arriere_bloque and mouvement_actuel in ("reculer","reculer_a_droite","reculer_a_gauche"):
                print("Obstacle critique à l'arrière : arrêt du recul (avance autorisée).")
                arreter_voiture()
                mouvement_actuel = "arret"
                SmartCar.update_doc({
                    "/doc/avancer": False,
                    "/doc/reculer": False,
                    "/doc/droite": False,
                    "/doc/gauche": False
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
            mouvement_actuel = "arret"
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
# Action envoyée par le projet ALIVEcode : éteint les LEDs (sans update_doc pour éviter une boucle)
SmartCar.on_action_recv(action_id="eteindre_led", callback=lambda data: leds.all_off())


# Connexion de l'objet au serveur ALIVEcode
SmartCar.run()
