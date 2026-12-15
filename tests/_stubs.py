"""Faux modules pour tester le code sans Arduino, sans caméra et sans ALIVEcode.

Chaque fichier de test appelle install() AVANT d'importer le code du projet.
"""
import importlib.util
import sys
import types
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
SMARTCAR_DIR = ROOT / "SmartCar"


class FakeAliotObj:
    """Remplace aliot.aliot_obj.AliotObj : enregistre les appels au lieu de se connecter."""

    def __init__(self, name):
        self.name = name
        self.update_doc = mock.MagicMock()
        self.send_action = mock.MagicMock()
        self.actions = {}
        self.listeners = []
        self.start_callback = None

    def on_start(self, callback):
        self.start_callback = callback

    def on_action_recv(self, action_id, callback):
        self.actions[action_id] = callback

    def listen_doc(self, keys, callback):
        self.listeners.append((keys, callback))

    def run(self):
        pass

    def stop(self):
        pass


class FakeSerialException(Exception):
    pass


def _fake_serial_open(*args, **kwargs):
    raise FakeSerialException("port série simulé : aucun Arduino branché")


def _module(name, **attrs):
    module = types.ModuleType(name)
    module.__dict__.update(attrs)
    module._is_stub = True
    return module


def install():
    if getattr(sys.modules.get("aliot"), "_is_stub", False):
        return

    # ALIVEcode
    aliot_obj = _module("aliot.aliot_obj", AliotObj=FakeAliotObj)
    sys.modules["aliot"] = _module("aliot", aliot_obj=aliot_obj)
    sys.modules["aliot.aliot_obj"] = aliot_obj

    # Port série : toute ouverture échoue proprement (comme sans Arduino)
    sys.modules["serial"] = _module(
        "serial", Serial=_fake_serial_open, SerialException=FakeSerialException
    )

    # Caméras
    sys.modules["picamzero"] = _module("picamzero", Camera=mock.MagicMock())
    sys.modules["picamera2"] = _module("picamera2", Picamera2=mock.MagicMock())

    # MediaPipe (API Tasks)
    vision = _module("mediapipe.tasks.python.vision")
    vision.HandLandmarkerOptions = mock.MagicMock()
    vision.HandLandmarker = mock.MagicMock()
    vision.RunningMode = mock.MagicMock()
    tasks_python = _module("mediapipe.tasks.python", vision=vision, BaseOptions=mock.MagicMock())
    tasks = _module("mediapipe.tasks", python=tasks_python)
    sys.modules["mediapipe"] = _module(
        "mediapipe", tasks=tasks, Image=mock.MagicMock(), ImageFormat=mock.MagicMock()
    )
    sys.modules["mediapipe.tasks"] = tasks
    sys.modules["mediapipe.tasks.python"] = tasks_python
    sys.modules["mediapipe.tasks.python.vision"] = vision

    try:
        import cv2  # noqa: F401
    except ImportError:
        sys.modules["cv2"] = mock.MagicMock()

    for path in (str(SMARTCAR_DIR), str(ROOT)):
        if path not in sys.path:
            sys.path.insert(0, path)


def load_file(module_name, relative_path):
    """Importe un fichier .py du projet sous un nom de module donné."""
    if module_name in sys.modules:
        return sys.modules[module_name]
    spec = importlib.util.spec_from_file_location(module_name, ROOT / relative_path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    return module


class Point:
    """Point de main MediaPipe (x, y normalisés entre 0 et 1)."""

    def __init__(self, x, y):
        self.x = x
        self.y = y

    def __repr__(self):
        return f"Point({self.x}, {self.y})"
