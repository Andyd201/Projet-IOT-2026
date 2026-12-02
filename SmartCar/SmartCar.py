# Documentation: https://alivecode.ca/docs/aliot
from aliot.aliot_obj import AliotObj
import time
from utils import (
    avancer as avancer_voiture,
    arret as arreter_voiture,
    reculer as reculer_voiture,
    tourner_droite as tourner_voiture_droite,
    tourner_gauche as tourner_voiture_gauche,
    get_distances
)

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
        print("Avance bloquée : obstacle critique à l'avant.")
        return

    avancer_voiture()
    mouvement_actuel = "avancer"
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
        print("Recul bloqué : obstacle critique à l'arrière.")
        return

    reculer_voiture()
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
    tourner_voiture_droite()
    SmartCar.update_doc({
        "/doc/avancer": False,
        "/doc/reculer": False,
        "/doc/droite": True,
        "/doc/gauche": False,
        "/doc/led_droite": True,
        "/doc/led_gauche": False
    })

def gauche(data):
    tourner_voiture_gauche()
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

# --- BOUCLE PRINCIPALE (CAPTEURS & CLOUD) ---
def start():
    global avant_bloque, arriere_bloque, mouvement_actuel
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

            # Mise à jour de l'état de blocage à partir des mesures actuelles
            avant_bloque = (0 < avant < CRITICAL_DISTANCE)
            arriere_bloque = (0 < arriere < CRITICAL_DISTANCE)
            
            texte_lcd = f"Av:{avant:.0f}cm | Ar:{arriere:.0f}cm"

            # 2. Sécurité anti-collision automatique à l'avant (recul autorisé)
            if avant_bloque and mouvement_actuel in ("avancer",):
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
            if arriere_bloque and mouvement_actuel == "reculer":
                print("Obstacle critique à l'arrière : arrêt du recul (avance autorisée).")
                arreter_voiture()
                mouvement_actuel = "arret"
                SmartCar.update_doc({
                    "/doc/avancer": False,
                    "/doc/reculer": False,
                    "/doc/droite": False,
                    "/doc/gauche": False
                })

            # 4. Envoi des mesures au Cloud Aliot
            SmartCar.update_doc({
                "/doc/distance_avant": avant,
                "/doc/distance_arriere": arriere,
                "/doc/lcd_texte": texte_lcd
            })

            time.sleep(0.5)
            
        except KeyboardInterrupt:
            arreter_voiture()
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

# Connexion de l'objet au serveur ALIVEcode
SmartCar.run()