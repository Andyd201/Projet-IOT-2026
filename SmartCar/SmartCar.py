# Documentation: https://alivecode.ca/docs/aliot
import atexit
import os
from pathlib import Path
import threading
import time

from aliot.aliot_obj import AliotObj
from picamzero import Camera

try:
    from .hardware import leds, motors, sensors
    from .traffic_sign_ai import TrafficSignDetector, TrafficSignPolicy
except ImportError:
    from hardware import leds, motors, sensors
    from traffic_sign_ai import TrafficSignDetector, TrafficSignPolicy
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

cam = Camera()

get_distances = sensors.get_distances

BASE_DIR = Path(__file__).resolve().parent
MODELS_DIR = BASE_DIR / "models"
COCO_LABELS_PATH = MODELS_DIR / "coco_labels.txt"


def choisir_modele():
    """Modèle des panneaux s'il existe, sinon le modèle COCO (reconnaît seulement le stop)."""
    if os.getenv("TRAFFIC_SIGN_MODEL"):
        return Path(os.environ["TRAFFIC_SIGN_MODEL"])
    modele_panneaux = MODELS_DIR / "traffic_signs.tflite"
    if modele_panneaux.exists():
        return modele_panneaux
    print("traffic_signs.tflite introuvable : utilisation de yolov8n.tflite (panneau stop seulement).")
    return MODELS_DIR / "yolov8n.tflite"


MODEL_PATH = choisir_modele()
LABELS_PATH = Path(os.getenv("TRAFFIC_SIGN_LABELS", MODELS_DIR / "traffic_signs.txt"))
INFERENCE_INTERVAL = 0.25
# ALIVEcode coupe la connexion au-delà de ~20 messages/seconde : on envoie les distances 2 fois par seconde
ENVOI_CLOUD_INTERVAL = 0.5
TURN_DURATION = 1.0
STOP_DURATION = 3.0
# Confiance minimale pour réagir à un panneau (le stop dessiné à la main donne ~50-60 %)
CONFIANCE_MIN = 0.40
# Découpage de l'image pour voir les panneaux loin ou sur le côté (colonnes, lignes).
# (1, 1) = image entière seulement (rapide) ; (2, 2) = bon compromis ; (3, 3) = voit plus loin mais plus lent.
DECOUPAGE_IMAGE = (2, 2)

# Création de l'objet à partir du fichier de configuration
SmartCar = AliotObj("SmartCar")

CRITICAL_DISTANCE = 15  # Distance de sécurité en cm

avant_bloque = False
arriere_bloque = False
mouvement_actuel = "arret"
action_jusqua = 0.0
commande_generation = 0
conduite_lock = threading.RLock()
camera_lock = threading.Lock()
# Empêche de lancer 2 boucles quand ALIVEcode se reconnecte (il rappelle start())
boucle_active = threading.Lock()


def annuler_action_ia():
    global action_jusqua, commande_generation
    with conduite_lock:
        action_jusqua = 0.0
        commande_generation += 1

# --- ACTIONS REÇUES DU CLOUD ---
def avancer(data, annuler_ia=True):
    global mouvement_actuel
    with conduite_lock:
        if annuler_ia:
            annuler_action_ia()
        if avant_bloque:
            print("Obstacle devant")
            arret(data, annuler_ia=False)
            return False
        motors.forward()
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
        return True


def reculer(data, annuler_ia=True):
    global mouvement_actuel
    with conduite_lock:
        if annuler_ia:
            annuler_action_ia()
        if arriere_bloque:
            print("Obstacle derrière")
            arret(data, annuler_ia=False)
            return False
        motors.backward()
        leds.all_off()
        mouvement_actuel = "reculer"
        SmartCar.update_doc({
            "/doc/avancer": False,
            "/doc/reculer": True,
            "/doc/droite": False,
            "/doc/gauche": False,
            "/doc/led_droite": False,
            "/doc/led_gauche": False
        })
        return True


def droite(data, annuler_ia=True):
    global mouvement_actuel
    with conduite_lock:
        if annuler_ia:
            annuler_action_ia()
        if avant_bloque:
            print("Obstacle devant")
            arret(data, annuler_ia=False)
            return False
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
        return True


def gauche(data, annuler_ia=True):
    global mouvement_actuel
    with conduite_lock:
        if annuler_ia:
            annuler_action_ia()
        if avant_bloque:
            print("Obstacle devant")
            arret(data, annuler_ia=False)
            return False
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
        return True


def arret(data, annuler_ia=True):
    global mouvement_actuel, action_jusqua
    with conduite_lock:
        if annuler_ia:
            annuler_action_ia()
        else:
            action_jusqua = 0.0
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
        return True


def reculer_droite(data, annuler_ia=True):
    global mouvement_actuel
    with conduite_lock:
        if annuler_ia:
            annuler_action_ia()
        if arriere_bloque:
            print("Obstacle derrière")
            arret(data, annuler_ia=False)
            return False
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
        return True


def reculer_gauche(data, annuler_ia=True):
    global mouvement_actuel
    with conduite_lock:
        if annuler_ia:
            annuler_action_ia()
        if arriere_bloque:
            print("Obstacle derrière")
            arret(data, annuler_ia=False)
            return False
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
        return True


def donut(data, annuler_ia=True):
    global mouvement_actuel
    with conduite_lock:
        if annuler_ia:
            annuler_action_ia()
        if avant_bloque or arriere_bloque:
            print("Obstacle détecté : impossible de lancer le donut.")
            arret(data, annuler_ia=False)
            return False
        motors.right_forward()
        motors.left_backward()
        leds.all_off()
        mouvement_actuel = "donut"
        SmartCar.update_doc({
            "/doc/avancer": False,
            "/doc/reculer": False,
            "/doc/droite": True,
            "/doc/gauche": True,
            "/doc/led_droite": False,
            "/doc/led_gauche": False
        })
        return True


def executer_action_panneau(action, maintenant, generation):
    global action_jusqua
    with conduite_lock:
        if generation != commande_generation:
            return

        if action == "stop":
            print("Panneau STOP détecté : arrêt automatique.")
            etait_en_mouvement = mouvement_actuel != "arret"
            reussie = arret(None, annuler_ia=False)
            # Voiture déjà arrêtée : elle ne doit pas démarrer toute seule après le stop
            duree = STOP_DURATION if etait_en_mouvement else 0.0
        elif action == "right":
            print("Panneau virage à droite détecté.")
            reussie = droite(None, annuler_ia=False)
            duree = TURN_DURATION
        elif action == "left":
            print("Panneau virage à gauche détecté.")
            reussie = gauche(None, annuler_ia=False)
            duree = TURN_DURATION
        elif action == "forward":
            print("Panneau tout droit détecté.")
            reussie = avancer(None, annuler_ia=False)
            duree = 0.0
        else:
            return

        action_jusqua = maintenant + duree if reussie and duree else 0.0

def boucle_panneaux(detector, politique_panneaux, arreter):
    """Reconnaissance des panneaux dans son propre thread.

    L'analyse d'une image découpée peut prendre plus d'une seconde sur le Pi :
    la faire ici évite de bloquer la boucle des capteurs (arrêt d'urgence).
    """
    while not arreter.is_set():
        debut = time.monotonic()
        try:
            with conduite_lock:
                generation_inference = commande_generation
            with camera_lock:
                image = cam.capture_array()
            detections = detector.detect_tiled(image, grid=DECOUPAGE_IMAGE)
            maintenant = time.monotonic()
            action = politique_panneaux.choose_action(detections, maintenant)
            if action is not None:
                executer_action_panneau(action, maintenant, generation_inference)
        except Exception as error:
            print(f"Erreur dans la reconnaissance des panneaux : {type(error).__name__} {error}")
            arreter.wait(1)
        arreter.wait(max(0.0, INFERENCE_INTERVAL - (time.monotonic() - debut)))


# --- BOUCLE PRINCIPALE (CAPTEURS & CLOUD) ---
def start():
    """Appelé par ALIVEcode à chaque connexion (et reconnexion)."""
    if not boucle_active.acquire(blocking=False):
        print("Reconnexion à ALIVEcode : la boucle de la voiture tourne déjà.")
        return
    try:
        boucle_voiture()
    finally:
        boucle_active.release()


def boucle_voiture():
    global avant_bloque, arriere_bloque, mouvement_actuel, action_jusqua
    derniere_avant = 0
    derniere_arriere = 0
    prochain_envoi_cloud = 0.0
    with conduite_lock:
        action_jusqua = 0.0

    try:
        detector = TrafficSignDetector(
            MODEL_PATH, LABELS_PATH, confidence=CONFIANCE_MIN,
            fallback_labels_path=COCO_LABELS_PATH
        )
        politique_panneaux = TrafficSignPolicy()
    except (OSError, RuntimeError, ValueError) as error:
        motors.stop()
        leds.all_off()
        close = getattr(cam, "close", None)
        if close is not None:
            close()
        raise RuntimeError(f"Impossible de démarrer la reconnaissance des panneaux : {error}") from error

    print("SmartCar connectée au cloud et reconnaissance des panneaux active !")

    arreter_ia = threading.Event()
    thread_ia = threading.Thread(
        target=boucle_panneaux,
        args=(detector, politique_panneaux, arreter_ia),
        name="panneaux",
        daemon=True,
    )
    thread_ia.start()

    try:
        while True:
            try:
                # 1. Lecture des distances via le port série
                avant_brut, arriere_brut = get_distances()

                # Filtre anti-zéro (garde la dernière valeur valide si le capteur renvoie 0)
                avant = avant_brut if avant_brut > 0 else derniere_avant
                if avant_brut > 0:
                    derniere_avant = avant_brut

                arriere = arriere_brut if arriere_brut > 0 else derniere_arriere
                if arriere_brut > 0:
                    derniere_arriere = arriere_brut

                with conduite_lock:
                    avant_bloque = (0 < avant < CRITICAL_DISTANCE)
                    arriere_bloque = (0 < arriere < CRITICAL_DISTANCE)
                    if avant_bloque and mouvement_actuel in ("avancer", "droite", "gauche"):
                        print("Obstacle détecté à l'avant ! Arrêt d'urgence.")
                        arret(None)
                    if arriere_bloque and mouvement_actuel in (
                        "reculer", "reculer_a_droite", "reculer_a_gauche"
                    ):
                        print("Obstacle critique à l'arrière : arrêt du recul.")
                        arret(None)
                    if (avant_bloque or arriere_bloque) and mouvement_actuel == "donut":
                        print("Obstacle détecté pendant le donut : arrêt d'urgence.")
                        arret(None)
                texte_lcd = f"Av:{avant:.0f}cm | Ar:{arriere:.0f}cm"

                # 3. Les panneaux sont analysés dans le thread "panneaux" (boucle_panneaux).
                maintenant = time.monotonic()

                # Les virages et arrêts temporisés ne bloquent pas la sécurité capteur.
                with conduite_lock:
                    if action_jusqua and maintenant >= action_jusqua:
                        if mouvement_actuel in ("arret", "droite", "gauche") and not avant_bloque:
                            avancer(None, annuler_ia=False)
                        action_jusqua = 0.0

                # Les capteurs sont vérifiés toutes les 0,05 s, mais envoyés au cloud
                # seulement toutes les ENVOI_CLOUD_INTERVAL secondes (limite ALIVEcode).
                if maintenant >= prochain_envoi_cloud:
                    SmartCar.update_doc({
                        "/doc/distance_avant": avant,
                        "/doc/distance_arriere": arriere,
                        "/doc/lcd_texte": texte_lcd
                    })
                    prochain_envoi_cloud = maintenant + ENVOI_CLOUD_INTERVAL
                time.sleep(0.05)

            except KeyboardInterrupt:
                break
            except Exception as error:
                print(f"Erreur dans la boucle principale : {error}")
                arret(None)
                time.sleep(1)
    finally:
        arreter_ia.set()
        thread_ia.join(timeout=5)
        motors.stop()
        leds.all_off()
        mouvement_actuel = "arret"
        # La caméra reste ouverte : start() peut être rappelé après une reconnexion.
        # Elle est fermée à la fin du programme (atexit plus bas).


def fermer_camera():
    close = getattr(cam, "close", None)
    if close is not None:
        close()


atexit.register(fermer_camera)

# --- LIAISON DES ÉVÉNEMENTS ---
SmartCar.on_start(callback=start)

SmartCar.on_action_recv(action_id="avancer", callback=avancer)
SmartCar.on_action_recv(action_id="reculer", callback=reculer)
SmartCar.on_action_recv(action_id="droite", callback=droite)
SmartCar.on_action_recv(action_id="gauche", callback=gauche)
SmartCar.on_action_recv(action_id="arret", callback=arret)
SmartCar.on_action_recv(action_id="reculer_droite", callback=reculer_droite)
SmartCar.on_action_recv(action_id="reculer_gauche", callback=reculer_gauche)
SmartCar.on_action_recv(action_id="donut", callback=donut)

# Les LED sont gérées par l'Arduino (clignotant quand la voiture tourne).
# L'interface ALIVEcode envoie quand même ces actions : on les accepte sans rien faire
# pour éviter l'erreur "protocol ... is not implemented".
def ignorer_action(data):
    pass

SmartCar.on_action_recv(action_id="allumer_led", callback=ignorer_action)
SmartCar.on_action_recv(action_id="eteindre_led", callback=ignorer_action)

# Connexion de l'objet au serveur ALIVEcode
SmartCar.run()
