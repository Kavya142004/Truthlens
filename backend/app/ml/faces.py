"""Finds faces with BlazeFace (MediaPipe, short range model) converted to ONNX.

The model looks at 896 fixed places ("anchors") on a 128 x 128 picture. For each one it
returns a score and a box relative to the anchor.
"""

from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np
import onnxruntime

MODEL = Path(__file__).parent / "artifacts" / "face_detector.onnx"
INPUT_SIZE = 128
MIN_SCORE = 0.6
# The training pictures show the face with some space around it: the detected box covers
# about 42% of the width. The same space is used here, so the model sees what it knows.
FACE_SHARE = 0.42


@lru_cache
def load_model() -> onnxruntime.InferenceSession:
    return onnxruntime.InferenceSession(MODEL, providers=["CPUExecutionProvider"])


def make_anchors() -> np.ndarray:
    """Centers of the 896 anchors: a 16 x 16 grid with 2 per cell and an 8 x 8 grid with 6."""
    anchors = []
    for grid, per_cell in ((16, 2), (8, 6)):
        for y in range(grid):
            for x in range(grid):
                anchors += [((x + 0.5) / grid, (y + 0.5) / grid)] * per_cell
    return np.array(anchors, dtype=np.float32)


ANCHORS = make_anchors()


def find_faces_in_square(square: np.ndarray) -> list[tuple[list[float], float]]:
    """Boxes [x, y, width, height] in pixels of the square picture, with their score."""
    size = square.shape[0]
    small = cv2.resize(square, (INPUT_SIZE, INPUT_SIZE), interpolation=cv2.INTER_AREA)
    values = cv2.cvtColor(small, cv2.COLOR_BGR2RGB).astype(np.float32) / 127.5 - 1
    boxes, scores = load_model().run(None, {"input": values[None]})
    scores = 1 / (1 + np.exp(-np.clip(scores[0, :, 0], -50, 50)))
    result = []
    for i in np.flatnonzero(scores >= MIN_SCORE):
        x, y, width, height = boxes[0, i, :4] / INPUT_SIZE
        left = (ANCHORS[i, 0] + x - width / 2) * size
        top = (ANCHORS[i, 1] + y - height / 2) * size
        result.append(([left, top, width * size, height * size], float(scores[i])))
    return result


def find_faces(image: np.ndarray, max_faces: int = 6) -> list[dict]:
    """Faces from large to small. ``image`` is a BGR picture from OpenCV."""
    height, width = image.shape[:2]
    size = max(height, width)
    squares = [(0, 0, size)]
    if size > 400:
        # Small faces disappear at 128 pixels, so also look at overlapping parts.
        part = size // 2
        for top in range(0, max(height - part // 2, 1), part // 2):
            for left in range(0, max(width - part // 2, 1), part // 2):
                squares.append((left, top, part))
    boxes, scores = [], []
    for left, top, side in squares:
        square = np.zeros((side, side, 3), np.uint8)
        cut = image[top : top + side, left : left + side]
        square[: cut.shape[0], : cut.shape[1]] = cut
        for box, score in find_faces_in_square(square):
            boxes.append([box[0] + left, box[1] + top, box[2], box[3]])
            scores.append(score)
    # Several anchors find the same face. Keep the best box of each group.
    keep = cv2.dnn.NMSBoxes(boxes, scores, MIN_SCORE, 0.3) if boxes else []
    faces = [
        {"box": [round(float(v), 1) for v in boxes[i]], "score": round(scores[i], 3)}
        for i in np.array(keep).flatten()
    ]
    faces.sort(key=lambda face: -face["box"][2])
    return faces[:max_faces]


def find_landmarks(face: np.ndarray) -> np.ndarray | None:
    """Left eye, right eye, nose, mouth and both ears of the largest face, in pixels of a square picture."""
    size = face.shape[0]
    small = cv2.resize(face, (INPUT_SIZE, INPUT_SIZE), interpolation=cv2.INTER_AREA)
    values = cv2.cvtColor(small, cv2.COLOR_BGR2RGB).astype(np.float32) / 127.5 - 1
    boxes, scores = load_model().run(None, {"input": values[None]})
    best = int(scores[0, :, 0].argmax())
    if scores[0, best, 0] < 0.5:
        return None
    points = boxes[0, best, 4:16].reshape(6, 2) / INPUT_SIZE + ANCHORS[best]
    return (points * size).astype(np.float32)


def crop_face(image: np.ndarray, box: list[float]) -> tuple[np.ndarray, list[int]]:
    """Square cut around the face with the same space around it as in the training data."""
    x, y, width, height = box
    side = int(min(max(width, height) / FACE_SHARE, *image.shape[:2]))
    left = int(np.clip(x + width / 2 - side / 2, 0, image.shape[1] - side))
    top = int(np.clip(y + height / 2 - side / 2, 0, image.shape[0] - side))
    return image[top : top + side, left : left + side], [left, top, side, side]
