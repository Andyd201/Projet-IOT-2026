import time

import cv2
import mediapipe as mp

from aliot.aliot_obj import AliotObj

hand_controller = AliotObj("HandController")

SMART_CAR_ID = "99d9b337-c504-4d22-9007-4d2cf6d5543f"
FINGER_TIPS = [8, 12, 16, 20]
COMMAND_DELAY = 0.4

mp_draw = mp.solutions.drawing_utils
mp_hands = mp.solutions.hands


def detect_fingers(hand_landmarks, handedness):
    landmarks = hand_landmarks.landmark

    if handedness == "Right":
        thumb_open = landmarks[4].x < landmarks[3].x
    else:
        thumb_open = landmarks[4].x > landmarks[3].x

    fingers = [1 if thumb_open else 0]

    for tip_id in FINGER_TIPS:
        finger_open = landmarks[tip_id].y < landmarks[tip_id - 2].y
        fingers.append(1 if finger_open else 0)

    return fingers


def landmark_distance(first, second):
    return ((first.x - second.x) ** 2 + (first.y - second.y) ** 2) ** 0.5


def recognize_donut(hand_landmarks):
    if "Left" not in hand_landmarks or "Right" not in hand_landmarks:
        return False

    left = hand_landmarks["Left"].landmark
    right = hand_landmarks["Right"].landmark
    palm_size = (
        landmark_distance(left[5], left[17])
        + landmark_distance(right[5], right[17])
    ) / 2

    if palm_size == 0:
        return False

    index_contact = landmark_distance(left[8], right[8])
    thumb_contact = landmark_distance(left[4], right[4])
    left_side = landmark_distance(left[8], left[4])
    right_side = landmark_distance(right[8], right[4])
    gesture_center_x = (left[8].x + right[8].x + left[4].x + right[4].x) / 4
    wrists_on_opposite_sides = (
        (left[0].x - gesture_center_x) * (right[0].x - gesture_center_x) < 0
    )

    return (
        index_contact <= palm_size * 0.45
        and thumb_contact <= palm_size * 0.45
        and left[8].y < left[4].y
        and right[8].y < right[4].y
        and left_side >= palm_size * 0.5
        and right_side >= palm_size * 0.5
        and landmark_distance(left[0], right[0]) >= palm_size
        and wrists_on_opposite_sides
    )


def recognize_command(hands, hand_landmarks):
    if recognize_donut(hand_landmarks):
        return "donut"

    if "Left" not in hands or "Right" not in hands:
        return None

    left = hands["Left"]
    right = hands["Right"]

    open_hand = [1, 1, 1, 1, 1]
    closed_hand = [0, 0, 0, 0, 0]
    index_only = [0, 1, 0, 0, 0]

    if left == open_hand and right == open_hand:
        return "arret"
    if left == closed_hand and right == closed_hand:
        return "avancer"
    if left == closed_hand and right == open_hand:
        return "droite"
    if left == open_hand and right == closed_hand:
        return "gauche"
    if left == index_only and right == index_only:
        return "reculer"
    if left == index_only and right == closed_hand:
        return "reculer_droite"
    if left == closed_hand and right == index_only:
        return "reculer_gauche"

    return None


def start():
    cap = cv2.VideoCapture(0)
    last_command = None
    pending_command = None
    pending_since = 0.0

    if not cap.isOpened():
        print("Impossible d'ouvrir la caméra.")
        hand_controller.stop()
        return

    print("HandController connecté. Appuyez sur q pour quitter.")

    with mp_hands.Hands(
        max_num_hands=2,
        min_detection_confidence=0.5,
        min_tracking_confidence=0.5,
    ) as hands_detector:
        while True:
            success, image = cap.read()
            if not success:
                print("Impossible de lire la caméra.")
                break

            image = cv2.flip(image, 1)
            rgb_image = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
            rgb_image.flags.writeable = False
            results = hands_detector.process(rgb_image)
            rgb_image.flags.writeable = True

            detected_hands = {}
            detected_landmarks = {}

            if results.multi_hand_landmarks and results.multi_handedness:
                for hand_landmarks, handedness_info in zip(
                    results.multi_hand_landmarks,
                    results.multi_handedness,
                ):
                    handedness = handedness_info.classification[0].label
                    detected_landmarks[handedness] = hand_landmarks
                    detected_hands[handedness] = detect_fingers(
                        hand_landmarks,
                        handedness,
                    )
                    mp_draw.draw_landmarks(
                        image,
                        hand_landmarks,
                        mp_hands.HAND_CONNECTIONS,
                    )

            command = recognize_command(detected_hands, detected_landmarks)
            now = time.monotonic()

            if command != pending_command:
                pending_command = command
                pending_since = now
            elif (
                command is not None
                and command != last_command
                and now - pending_since >= COMMAND_DELAY
            ):
                hand_controller.send_action(
                    target_id=SMART_CAR_ID,
                    action_id=command,
                )
                print(command)
                last_command = command

            if command is None:
                last_command = None

            display_command = command or "geste non reconnu"
            cv2.putText(
                image,
                display_command,
                (30, 50),
                cv2.FONT_HERSHEY_SIMPLEX,
                1,
                (0, 255, 255),
                2,
                cv2.LINE_AA,
            )
            cv2.imshow("HandController", image)

            if cv2.waitKey(1) & 0xFF == ord("q"):
                break

    cap.release()
    cv2.destroyAllWindows()
    hand_controller.stop()


hand_controller.on_start(callback=start)
hand_controller.run()
