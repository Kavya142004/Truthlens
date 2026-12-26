"""Gives a face a probability of being fake and shows which parts led to it."""

import json
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np
import onnxruntime

ARTIFACTS = Path(__file__).parent / "artifacts"
# Two networks look at every face. The small pictures are better for swapped faces in photos, the large
# ones for small edits. The average of both was better than each of them (ml/evaluate.py).
SIZES = (224, 320)
MAP = 10  # cells of the heatmap


@lru_cache
def load_model(size: int) -> onnxruntime.InferenceSession:
    return onnxruntime.InferenceSession(
        ARTIFACTS / f"deepfake_{size}.onnx", providers=["CPUExecutionProvider"]
    )


@lru_cache
def load_model_card() -> dict:
    return json.loads((ARTIFACTS / "model_card.json").read_text())


def ask_network(size: int, crops: list[np.ndarray]) -> tuple[np.ndarray, np.ndarray]:
    """Returns the raw scores and one small map per face. Positive means fake."""
    batch = [cv2.resize(c, (size, size), interpolation=cv2.INTER_LINEAR) for c in crops]
    batch = np.stack([cv2.cvtColor(c, cv2.COLOR_BGR2RGB) for c in batch]).astype(np.float32)
    session = load_model(size)
    scores, maps = session.run(None, {session.get_inputs()[0].name: batch})
    return scores[:, 0], np.stack([cv2.resize(m[:, :, 0], (MAP, MAP)) for m in maps])


def run_model(crops: list[np.ndarray]) -> tuple[np.ndarray, np.ndarray]:
    """The average of both networks."""
    scores, maps = zip(*[ask_network(size, crops) for size in SIZES], strict=True)
    return np.mean(scores, axis=0), np.mean(maps, axis=0)


def to_probability(scores: np.ndarray, temperature: float) -> np.ndarray:
    """Neural networks are often too sure. Dividing by a temperature corrects that."""
    return 1 / (1 + np.exp(-scores / temperature))


def predict(crops: list[np.ndarray]) -> tuple[np.ndarray, np.ndarray]:
    scores, maps = run_model(crops)
    return to_probability(scores, load_model_card()["temperature"]), maps


def get_verdict(probability: float) -> str:
    """Between the two limits the model is wrong too often, so we do not decide."""
    limits = load_model_card()["limits"]
    if probability >= limits["fake"]:
        return "likely_fake"
    return "likely_real" if probability <= limits["real"] else "uncertain"


def draw_heatmap(crop: np.ndarray, heat: np.ndarray) -> np.ndarray:
    """Orange parts raise the score for fake, blue parts lower it."""
    height, width = crop.shape[:2]
    heat = cv2.resize(heat, (width, height), interpolation=cv2.INTER_CUBIC)
    strength = np.clip(np.abs(heat) / max(float(np.abs(heat).max()), 1.0), 0, 1)[..., None]
    fake, real = np.array([40, 110, 240]), np.array([220, 120, 40])  # BGR
    color = np.where(heat[..., None] > 0, fake, real)
    gray = cv2.cvtColor(cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY), cv2.COLOR_GRAY2BGR)
    return (gray * (1 - 0.65 * strength) + color * 0.65 * strength).astype(np.uint8)
