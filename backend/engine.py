import logging
from pathlib import Path
from time import monotonic_ns

import mediapipe as mp
from mediapipe.tasks.python import vision


LOG = logging.getLogger("motionlab.vision")


class VisionEngine:
    """Hold one MediaPipe VIDEO tracker per enabled feature for a camera session."""

    def __init__(self, model_dir: Path):
        self.model_dir = model_dir
        self.face = None
        self.hand = None
        self.last_timestamp = 0

    def detect(self, rgb, track_face: bool, track_hands: bool):
        if not (track_face or track_hands):
            return {"face": None, "hands": []}

        # VIDEO tasks require strictly increasing timestamps, even across rapid requests.
        timestamp = max(monotonic_ns() // 1_000_000, self.last_timestamp + 1)
        self.last_timestamp = timestamp
        image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
        face_points = None
        hand_points = []

        if track_face:
            if self.face is None:
                LOG.info("Initializing MediaPipe face tracker")
                self.face = vision.FaceLandmarker.create_from_options(
                    vision.FaceLandmarkerOptions(
                        base_options=mp.tasks.BaseOptions(
                            model_asset_buffer=(self.model_dir / "face_landmarker.task").read_bytes()
                        ),
                        running_mode=vision.RunningMode.VIDEO,
                        num_faces=1,
                        min_face_detection_confidence=0.55,
                        min_face_presence_confidence=0.55,
                    )
                )
                LOG.info("MediaPipe face tracker ready")
            faces = self.face.detect_for_video(image, timestamp).face_landmarks
            if faces:
                face_points = self._serialize(faces[0])

        if track_hands:
            if self.hand is None:
                LOG.info("Initializing MediaPipe hand tracker")
                self.hand = vision.HandLandmarker.create_from_options(
                    vision.HandLandmarkerOptions(
                        base_options=mp.tasks.BaseOptions(
                            model_asset_buffer=(self.model_dir / "hand_landmarker.task").read_bytes()
                        ),
                        running_mode=vision.RunningMode.VIDEO,
                        num_hands=2,
                        min_hand_detection_confidence=0.55,
                        min_hand_presence_confidence=0.55,
                    )
                )
                LOG.info("MediaPipe hand tracker ready")
            hands = self.hand.detect_for_video(image, timestamp).hand_landmarks
            hand_points = [self._serialize(hand) for hand in hands]

        return {"face": face_points, "hands": hand_points}

    @staticmethod
    def _serialize(landmarks):
        return [[round(p.x, 5), round(p.y, 5), round(p.z, 5)] for p in landmarks]

    def close(self):
        face, hand = self.face, self.hand
        self.face = self.hand = None
        try:
            if face is not None:
                face.close()
        finally:
            if hand is not None:
                hand.close()