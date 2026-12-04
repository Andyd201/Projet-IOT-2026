# Projet-IOT-2026
Voiture intelligente sur Raspberry Pi capable de conduire de façon autonome et de se stationner seule. Elle utilise une caméra et des capteurs à ultrasons pour détecter les obstacles, et transmet ses données en temps réel

## Reconnaissance des panneaux

Le programme `SmartCar/SmartCar.py` utilise la caméra Picamzero et un modèle YOLO exporté au format TensorFlow Lite. Les classes prévues dans `SmartCar/models/traffic_signs.txt` sont, dans l'ordre : `stop`, `turn_right`, `turn_left` et `go_straight`.

1. Entraîner un modèle YOLO avec exactement ces quatre classes, puis l'exporter en TFLite (de préférence quantifié pour le Raspberry Pi).
2. Copier le fichier obtenu vers `SmartCar/models/traffic_signs.tflite`.
3. Sur le Raspberry Pi, installer les dépendances avec `python -m pip install -r requirements.txt`.
4. Lancer `python SmartCar/SmartCar.py`.

Un autre modèle ou fichier de classes peut être sélectionné avec les variables `TRAFFIC_SIGN_MODEL` et `TRAFFIC_SIGN_LABELS`. Les capteurs à ultrasons restent prioritaires : un obstacle provoque toujours un arrêt, même pendant une action décidée par l'IA.
