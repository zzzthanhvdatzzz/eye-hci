"""Local 128-D face recognition embedding powered by OpenCV SFace."""
import math
from pathlib import Path

EMBEDDING_SIZE = 128
FACE_EMBEDDING_THRESHOLD = 0.48
FACE_EMBEDDING_L2_MAX = 1.02
SAME_PERSON_SCAN_THRESHOLD = 0.30
MAX_POSE_EMBEDDINGS = 8
SFACE_MODEL_NAME = 'face_recognition_sface_2021dec.onnx'


def _valid_single_embedding(values):
    if not isinstance(values, (list, tuple)) or len(values) != EMBEDDING_SIZE:
        return False
    if not all(type(v) in (int, float) and math.isfinite(v) for v in values):
        return False
    norm = math.sqrt(sum(v * v for v in values))
    return norm > 1e-6


def valid_embedding(values):
    if _valid_single_embedding(values):
        return True
    return (isinstance(values, (list, tuple)) and 1 <= len(values) <= MAX_POSE_EMBEDDINGS
            and all(_valid_single_embedding(item) for item in values))


def canonical_embeddings(values):
    if _valid_single_embedding(values):
        return (tuple(float(v) for v in values),)
    if valid_embedding(values):
        return tuple(tuple(float(v) for v in item) for item in values)
    return ()


def normalize_embedding(values):
    norm = math.sqrt(sum(v * v for v in values))
    if not math.isfinite(norm) or norm <= 1e-6:
        return None
    return tuple(float(v) / norm for v in values)


def average_embedding(embeddings):
    valid = [e for e in embeddings if valid_embedding(e)]
    if not valid:
        return None
    mean = [sum(vals) / len(valid) for vals in zip(*valid)]
    return normalize_embedding(mean)


def cosine_similarity(reference, observed):
    if not _valid_single_embedding(reference) or not _valid_single_embedding(observed):
        return -1.0
    dot = sum(a * b for a, b in zip(reference, observed))
    norm_a = math.sqrt(sum(a * a for a in reference))
    norm_b = math.sqrt(sum(b * b for b in observed))
    if norm_a <= 1e-6 or norm_b <= 1e-6:
        return -1.0
    return dot / (norm_a * norm_b)


def l2_distance(reference, observed):
    if not _valid_single_embedding(reference) or not _valid_single_embedding(observed):
        return math.inf
    return math.sqrt(sum((a - b) ** 2 for a, b in zip(reference, observed)))


def best_similarity(reference, observed):
    if not _valid_single_embedding(observed):
        return -1.0
    refs = canonical_embeddings(reference)
    if not refs:
        return -1.0
    return max(cosine_similarity(ref, observed) for ref in refs)


def matches_embedding(reference, observed, threshold=FACE_EMBEDDING_THRESHOLD, l2_max=FACE_EMBEDDING_L2_MAX):
    if not _valid_single_embedding(observed):
        return False
    refs = canonical_embeddings(reference)
    if not refs:
        return False
    return any(cosine_similarity(ref, observed) >= threshold and l2_distance(ref, observed) <= l2_max
               for ref in refs)


def head_pose(landmarks, width, height):
    """Estimate normalized (yaw, pitch) from mirrored MediaPipe landmarks.

    Negative yaw = turned left on screen, positive yaw = turned right.
    Negative pitch = tilted up, positive pitch = tilted down.
    """
    left_x, right_x = landmarks[234].x * width, landmarks[454].x * width
    top_y, bottom_y = landmarks[10].y * height, landmarks[152].y * height
    span_x = abs(right_x - left_x)
    span_y = abs(bottom_y - top_y)
    if span_x < 20 or span_y < 20:
        return None
    nose_x, nose_y = landmarks[1].x * width, landmarks[1].y * height
    yaw = (nose_x - (left_x + right_x) / 2) / span_x
    pitch = (nose_y - (top_y + bottom_y) / 2) / span_y
    if not (math.isfinite(yaw) and math.isfinite(pitch)):
        return None
    return (yaw, pitch)


def _point_mean(landmarks, indices, width, height):
    xs = [landmarks[i].x * width for i in indices]
    ys = [landmarks[i].y * height for i in indices]
    return sum(xs) / len(xs), sum(ys) / len(ys)


def build_sface_box(landmarks, width, height):
    """Build YuNet-format 15-element face box from MediaPipe FaceLandmarker points."""
    import numpy as np

    xs = [q.x * width for q in landmarks]
    ys = [q.y * height for q in landmarks]
    x_min, x_max = max(0.0, min(xs)), min(float(width), max(xs))
    y_min, y_max = max(0.0, min(ys)), min(float(height), max(ys))
    bw, bh = x_max - x_min, y_max - y_min
    if bw < 20 or bh < 20:
        return None

    # Image is horizontally mirrored: viewer-left eye has smaller x, viewer-right eye has larger x.
    eye_a = _point_mean(landmarks, (33, 133), width, height)
    eye_b = _point_mean(landmarks, (362, 263), width, height)
    left_img_eye, right_img_eye = (eye_a, eye_b) if eye_a[0] <= eye_b[0] else (eye_b, eye_a)

    nose = (landmarks[1].x * width, landmarks[1].y * height)

    mouth_a = (landmarks[61].x * width, landmarks[61].y * height)
    mouth_b = (landmarks[291].x * width, landmarks[291].y * height)
    left_img_mouth, right_img_mouth = (mouth_a, mouth_b) if mouth_a[0] <= mouth_b[0] else (mouth_b, mouth_a)

    return np.array([
        x_min, y_min, bw, bh,
        left_img_eye[0], left_img_eye[1],
        right_img_eye[0], right_img_eye[1],
        nose[0], nose[1],
        left_img_mouth[0], left_img_mouth[1],
        right_img_mouth[0], right_img_mouth[1],
        1.0,
    ], dtype=np.float32)


class FaceRecognizer:
    """Thin wrapper around cv2.FaceRecognizerSF for local CPU face verification."""

    def __init__(self, model_path):
        import cv2

        path = Path(model_path)
        if not path.exists():
            raise FileNotFoundError(f'Thiếu {path.name}.')
        self._recognizer = cv2.FaceRecognizerSF.create(str(path), '')

    def extract(self, frame_bgr, landmarks):
        if frame_bgr is None or not landmarks:
            return None
        height, width = frame_bgr.shape[:2]
        face_box = build_sface_box(landmarks, width, height)
        if face_box is None:
            return None
        aligned = self._recognizer.alignCrop(frame_bgr, face_box)
        if aligned is None or aligned.size == 0:
            return None
        feature = self._recognizer.feature(aligned)
        if feature is None or feature.size != EMBEDDING_SIZE:
            return None
        return normalize_embedding(feature.reshape(-1).tolist())
