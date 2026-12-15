import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np


@dataclass(frozen=True)
class Detection:
    label: str
    confidence: float
    box: tuple[int, int, int, int]


class TrafficSignDetector:
    """Exécute un modèle YOLO TFLite exporté sans dépendre d'Ultralytics."""

    def __init__(self, model_path, labels_path, confidence=0.55, iou_threshold=0.45,
                 fallback_labels_path=None):
        self.labels = self._read_labels(labels_path)
        self.confidence = confidence
        self.iou_threshold = iou_threshold
        self.interpreter = self._create_interpreter(str(model_path))
        self.interpreter.allocate_tensors()
        self.input = self.interpreter.get_input_details()[0]
        self.outputs = self.interpreter.get_output_details()

        shape = tuple(int(value) for value in self.input["shape"])
        if len(shape) != 4 or shape[0] != 1:
            raise ValueError(f"Entrée TFLite non supportée : {shape}")
        # Format NCHW (1, 3, H, W) produit par les exports LiteRT récents d'Ultralytics
        self.nchw = shape[1] == 3 and shape[3] != 3
        if self.nchw:
            self.input_height, self.input_width = shape[2], shape[3]
        else:
            self.input_height, self.input_width = shape[1], shape[2]

        self.labels = self._labels_for_model(self.labels, fallback_labels_path)

    def _labels_for_model(self, labels, fallback_labels_path=None):
        """Vérifie que le nombre de classes du modèle correspond au fichier de noms.

        Si ce n'est pas le cas (ex. : modèle COCO à 80 classes avec la liste des
        4 panneaux), on essaie le fichier de secours au lieu de planter à chaque image.
        """
        shape = tuple(int(value) for value in self.outputs[0]["shape"])
        if len(shape) != 3 or shape[-1] == 6:
            return labels  # sortie déjà filtrée (NMS) ou format inconnu : on ne peut pas vérifier
        if 4 + len(labels) in shape[1:]:
            return labels

        if fallback_labels_path is not None and Path(fallback_labels_path).exists():
            fallback = self._read_labels(fallback_labels_path)
            if 4 + len(fallback) in shape[1:]:
                print(
                    f"Le modèle a {len(fallback)} classes : utilisation de "
                    f"{Path(fallback_labels_path).name} au lieu de la liste des panneaux."
                )
                return fallback

        classes = min(shape[1:]) - 4  # (1, 4 + classes, boîtes) ou (1, boîtes, 4 + classes)
        raise ValueError(
            f"Le modèle a {classes} classes mais le fichier de noms en contient "
            f"{len(labels)}. Vérifiez TRAFFIC_SIGN_MODEL et TRAFFIC_SIGN_LABELS."
        )

    @staticmethod
    def _create_interpreter(model_path):
        try:
            from tflite_runtime.interpreter import Interpreter
        except ImportError:
            try:
                # Remplaçant de tflite-runtime, installable sur Python 3.12+
                from ai_edge_litert.interpreter import Interpreter
            except ImportError:
                try:
                    from tensorflow.lite import Interpreter
                except ImportError as error:
                    raise RuntimeError(
                        "Installez ai-edge-litert sur le Raspberry Pi pour utiliser l'IA."
                    ) from error
        return Interpreter(model_path=model_path, num_threads=2)

    @staticmethod
    def _read_labels(labels_path):
        labels = []
        with Path(labels_path).open(encoding="utf-8") as label_file:
            for line in label_file:
                label = re.sub(r"^\s*\d+\s*[: ]\s*", "", line).strip()
                if label:
                    labels.append(label)
        if not labels:
            raise ValueError("Le fichier de classes des panneaux est vide.")
        return labels

    def detect(self, frame):
        tensor, scale, pad_x, pad_y = self._prepare_input(frame)
        self.interpreter.set_tensor(self.input["index"], tensor)
        self.interpreter.invoke()

        output = self.interpreter.get_tensor(self.outputs[0]["index"])
        output = self._dequantize(output, self.outputs[0])
        rows, has_nms = self._prediction_rows(output)
        detections = self._decode(rows, has_nms, frame.shape, scale, pad_x, pad_y)
        if has_nms:
            return detections
        return self._nms(detections)

    def detect_tiled(self, frame, grid=(2, 2), overlap=0.25):
        """Détecte aussi les petits panneaux (loin ou sur le côté de l'image).

        Le modèle réduit toute l'image à 320x320 pixels : un panneau à 60 cm
        devient alors trop petit. On analyse donc l'image entière PLUS chaque
        morceau d'une grille (ex. 2x2) : dans un morceau, le panneau est
        environ 2 fois plus grand pour le modèle. Les résultats sont ensuite
        regroupés et les doublons supprimés.
        """
        detections = list(self.detect(frame))
        columns, rows = grid
        if columns > 1 or rows > 1:
            height, width = frame.shape[:2]
            for x1, y1, x2, y2 in self._tiles(width, height, columns, rows, overlap):
                for item in self.detect(frame[y1:y2, x1:x2]):
                    bx1, by1, bx2, by2 = item.box
                    detections.append(
                        Detection(item.label, item.confidence,
                                  (bx1 + x1, by1 + y1, bx2 + x1, by2 + y1))
                    )
        return self._nms(detections)

    @staticmethod
    def _tiles(width, height, columns, rows, overlap):
        """Rectangles (x1, y1, x2, y2) d'une grille qui se chevauche un peu."""
        tile_width = int(width / (columns - (columns - 1) * overlap))
        tile_height = int(height / (rows - (rows - 1) * overlap))
        tiles = []
        for row in range(rows):
            for column in range(columns):
                x1 = 0 if columns == 1 else round(column * (width - tile_width) / (columns - 1))
                y1 = 0 if rows == 1 else round(row * (height - tile_height) / (rows - 1))
                tiles.append((x1, y1, min(width, x1 + tile_width), min(height, y1 + tile_height)))
        return tiles

    def _prepare_input(self, frame):
        if frame is None or frame.ndim != 3:
            raise ValueError("La caméra n'a pas fourni une image couleur valide.")
        if frame.shape[2] == 4:
            frame = frame[:, :, :3]

        source_height, source_width = frame.shape[:2]
        scale = min(self.input_width / source_width, self.input_height / source_height)
        resized_width = round(source_width * scale)
        resized_height = round(source_height * scale)
        resized = cv2.resize(frame, (resized_width, resized_height))

        pad_x = (self.input_width - resized_width) // 2
        pad_y = (self.input_height - resized_height) // 2
        image = np.full((self.input_height, self.input_width, 3), 114, dtype=np.uint8)
        image[pad_y:pad_y + resized_height, pad_x:pad_x + resized_width] = resized

        dtype = self.input["dtype"]
        if np.issubdtype(dtype, np.floating):
            image = image.astype(dtype) / 255.0
        else:
            image = self._quantize(image.astype(np.float32) / 255.0, self.input)
        if self.nchw:
            image = image.transpose(2, 0, 1)  # (H, W, 3) -> (3, H, W)
        return image[np.newaxis, ...], scale, pad_x, pad_y

    @staticmethod
    def _quantize(values, details):
        scale, zero_point = details.get("quantization", (0.0, 0))
        dtype = details["dtype"]
        if not scale:
            return values.astype(dtype)
        limits = np.iinfo(dtype)
        return np.clip(np.rint(values / scale + zero_point), limits.min, limits.max).astype(dtype)

    @staticmethod
    def _dequantize(values, details):
        scale, zero_point = details.get("quantization", (0.0, 0))
        if scale and not np.issubdtype(values.dtype, np.floating):
            return (values.astype(np.float32) - zero_point) * scale
        return values.astype(np.float32)

    def _prediction_rows(self, output):
        prediction = np.squeeze(output)
        if prediction.ndim != 2:
            raise ValueError(f"Sortie YOLO non supportée : {output.shape}")

        channels = 4 + len(self.labels)
        if prediction.shape[0] == channels:
            return prediction.T, False
        if prediction.shape[1] == channels:
            return prediction, False
        if prediction.shape[1] == 6:
            return prediction, True
        raise ValueError(
            f"Sortie YOLO {output.shape} incompatible avec {len(self.labels)} classes."
        )

    def _decode(self, rows, has_nms, frame_shape, scale, pad_x, pad_y):
        frame_height, frame_width = frame_shape[:2]
        detections = []

        for row in rows:
            if has_nms:
                x1, y1, x2, y2, score, class_id = row[:6]
                class_id = int(class_id)
            else:
                class_id = int(np.argmax(row[4:]))
                score = float(row[4 + class_id])
                center_x, center_y, width, height = row[:4]
                x1, y1 = center_x - width / 2, center_y - height / 2
                x2, y2 = center_x + width / 2, center_y + height / 2

            if score < self.confidence or not 0 <= class_id < len(self.labels):
                continue

            if max(abs(x1), abs(y1), abs(x2), abs(y2)) <= 2:
                x1, x2 = x1 * self.input_width, x2 * self.input_width
                y1, y2 = y1 * self.input_height, y2 * self.input_height

            x1 = int(np.clip((x1 - pad_x) / scale, 0, frame_width - 1))
            x2 = int(np.clip((x2 - pad_x) / scale, 0, frame_width - 1))
            y1 = int(np.clip((y1 - pad_y) / scale, 0, frame_height - 1))
            y2 = int(np.clip((y2 - pad_y) / scale, 0, frame_height - 1))
            if x2 > x1 and y2 > y1:
                detections.append(
                    Detection(self.labels[class_id], float(score), (x1, y1, x2, y2))
                )
        return detections

    def _nms(self, detections):
        selected = []
        for label in self.labels:
            candidates = sorted(
                (item for item in detections if item.label == label),
                key=lambda item: item.confidence,
                reverse=True,
            )
            while candidates:
                best = candidates.pop(0)
                selected.append(best)
                candidates = [
                    item for item in candidates
                    if self._iou(best.box, item.box) < self.iou_threshold
                ]
        return sorted(selected, key=lambda item: item.confidence, reverse=True)

    @staticmethod
    def _iou(first, second):
        x1 = max(first[0], second[0])
        y1 = max(first[1], second[1])
        x2 = min(first[2], second[2])
        y2 = min(first[3], second[3])
        intersection = max(0, x2 - x1) * max(0, y2 - y1)
        first_area = (first[2] - first[0]) * (first[3] - first[1])
        second_area = (second[2] - second[0]) * (second[3] - second[1])
        union = first_area + second_area - intersection
        return intersection / union if union else 0.0


class TrafficSignPolicy:
    """Stabilise les détections et les convertit en commandes de conduite."""

    ACTIONS = {
        "stop": "stop",
        "arret": "stop",
        "panneau stop": "stop",
        "turn right": "right",
        "right turn": "right",
        "right curve": "right",
        "virage droite": "right",
        "tourner droite": "right",
        "turn left": "left",
        "left turn": "left",
        "left curve": "left",
        "virage gauche": "left",
        "tourner gauche": "left",
        "go straight": "forward",
        "straight": "forward",
        "tout droit": "forward",
    }

    def __init__(self, confirmations=2, cooldown_seconds=5.0):
        self.confirmations = confirmations
        self.cooldown_seconds = cooldown_seconds
        self._candidate = None
        self._count = 0
        self._last_action_at = {}

    def choose_action(self, detections, now):
        # On ignore les objets qui ne sont pas des panneaux (ex. : la personne qui
        # tient le panneau devant la caméra est souvent détectée avec plus de confiance).
        action = next(
            (
                self.ACTIONS[label]
                for label in (self._normalize(item.label) for item in detections)
                if label in self.ACTIONS
            ),
            None,
        )
        if action is None:
            self._candidate = None
            self._count = 0
            return None

        if action == self._candidate:
            self._count += 1
        else:
            self._candidate = action
            self._count = 1

        required = 1 if action == "stop" else self.confirmations
        if self._count < required:
            return None
        if now - self._last_action_at.get(action, float("-inf")) < self.cooldown_seconds:
            return None

        self._last_action_at[action] = now
        self._candidate = None
        self._count = 0
        return action

    @staticmethod
    def _normalize(label):
        normalized = unicodedata.normalize("NFKD", label)
        normalized = "".join(char for char in normalized if not unicodedata.combining(char))
        return re.sub(r"[_-]+", " ", normalized).strip().lower()
