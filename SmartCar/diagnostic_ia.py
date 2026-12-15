"""Diagnostic de l'IA des panneaux : affiche ce que la caméra voit, sans bouger la voiture.

Sur le Raspberry Pi :
    python3 SmartCar/diagnostic_ia.py

Montre le panneau à la caméra. Chaque ligne affiche les 3 objets les plus sûrs.
La dernière image est enregistrée dans SmartCar/diagnostic_camera.jpg
(et diagnostic_camera_couleurs_inversees.jpg) pour vérifier cadrage, sens et couleurs.
Ctrl+C pour quitter.
"""
import os
import time
from pathlib import Path

import cv2

from traffic_sign_ai import TrafficSignDetector, TrafficSignPolicy

BASE_DIR = Path(__file__).resolve().parent
MODELS_DIR = BASE_DIR / "models"
CONFIANCE_MIN = 0.40  # même seuil que SmartCar.py


def choisir_modele():
    if os.getenv("TRAFFIC_SIGN_MODEL"):
        return Path(os.environ["TRAFFIC_SIGN_MODEL"])
    modele_panneaux = MODELS_DIR / "traffic_signs.tflite"
    return modele_panneaux if modele_panneaux.exists() else MODELS_DIR / "yolov8n.tflite"


def top(detector, frame):
    return ", ".join(f"{d.label} {d.confidence:.0%}" for d in detector.detect(frame)[:3]) or "rien"


def main():
    from picamzero import Camera

    model = choisir_modele()
    labels = Path(os.getenv("TRAFFIC_SIGN_LABELS", MODELS_DIR / "traffic_signs.txt"))
    print(f"Modèle : {model.name}")
    # Seuil bas pour voir aussi les détections faibles (la voiture utilise CONFIANCE_MIN)
    detector = TrafficSignDetector(
        model, labels, confidence=0.15, fallback_labels_path=MODELS_DIR / "coco_labels.txt"
    )
    policy = TrafficSignPolicy()
    cam = Camera()
    time.sleep(1)

    try:
        while True:
            frame = cam.capture_array()
            couleurs_inversees = frame[:, :, 2::-1].copy()
            detections = [d for d in detector.detect(frame) if d.confidence >= CONFIANCE_MIN]
            action = policy.choose_action(detections, time.monotonic())

            print(
                f"image {frame.shape} | normal : {top(detector, frame)}"
                f" | couleurs inversées : {top(detector, couleurs_inversees)}"
                + (f"  -> ACTION : {action}" if action else "")
            )
            cv2.imwrite(str(BASE_DIR / "diagnostic_camera.jpg"), frame[:, :, :3])
            cv2.imwrite(str(BASE_DIR / "diagnostic_camera_couleurs_inversees.jpg"),
                        couleurs_inversees)
            time.sleep(0.5)
    except KeyboardInterrupt:
        pass
    finally:
        close = getattr(cam, "close", None)
        if close is not None:
            close()


if __name__ == "__main__":
    main()
