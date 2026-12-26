"""Makes our own manipulated faces, because the real Photoshop pictures are only a few hundred.

    python -m ml.make_edits

Only real faces of the training part are used, so the test stays honest. Two kinds:
- swap: eyes, nose or mouth come from another person, like in the Photoshop pictures
- blend: a face is moved a little, changed in color and put back over itself. Every face swap has such an edge,
  so the model learns the trace of the method and not of one program ("self-blended images", Shiohara 2022).
"""

import sys
from pathlib import Path

import cv2
import numpy as np
import pandas as pd

from app.ml.faces import find_landmarks

OUT = Path("ml/crops/own")
SIZE = 384
PARTS = {"eyes": [0, 1], "left eye": [0], "right eye": [1], "nose": [2], "mouth": [3]}
luck = np.random.default_rng(1)


def soft_mask(shape: tuple, center: np.ndarray, axes: tuple, angle: float) -> np.ndarray:
    mask = np.zeros(shape[:2], np.float32)
    cv2.ellipse(
        mask, (center.astype(int).tolist()), (int(axes[0]), int(axes[1])), angle, 0, 360, 1, -1
    )
    return mask


def paste(target: np.ndarray, source: np.ndarray, mask: np.ndarray) -> np.ndarray:
    """Half of the pictures with Poisson blending (like the healing brush), the others with a soft edge."""
    if luck.random() < 0.5:
        ys, xs = np.nonzero(mask)
        middle = (int(xs.min() + xs.max()) // 2, int(ys.min() + ys.max()) // 2)
        return cv2.seamlessClone(
            source, target, (mask * 255).astype(np.uint8), middle, cv2.NORMAL_CLONE
        )
    size = int(luck.integers(2, 12)) * 2 + 1
    soft = cv2.GaussianBlur(mask, (size, size), 0)[..., None] * luck.uniform(0.75, 1)
    return (source * soft + target * (1 - soft)).astype(np.uint8)


def match_color(source: np.ndarray, target: np.ndarray, mask: np.ndarray) -> np.ndarray:
    """The pasted part gets the average color and contrast of the place where it comes to."""
    inside = mask > 0
    a, b = source[inside].astype(np.float32), target[inside].astype(np.float32)
    factor = np.clip(b.std(0) / (a.std(0) + 1), 0.6, 1.6)
    return np.clip((source - a.mean(0)) * factor + b.mean(0), 0, 255).astype(np.uint8)


def swap_part(target: np.ndarray, points: np.ndarray, other: np.ndarray, other_points: np.ndarray):
    """Puts one to three parts of another face on the same places of this face."""
    move, _ = cv2.estimateAffinePartial2D(other_points[:4], points[:4])
    if move is None or not 0.4 < np.hypot(*move[0, :2]) < 2.5:
        return None
    other = cv2.warpAffine(other, move, (SIZE, SIZE), borderMode=cv2.BORDER_REFLECT)
    eyes = np.linalg.norm(points[0] - points[1])
    angle = np.degrees(np.arctan2(*(points[1] - points[0])[::-1]))
    result = target
    for name in luck.choice(list(PARTS), luck.integers(1, 4), replace=False):
        mask = np.zeros(target.shape[:2], np.float32)
        for i in PARTS[name]:
            width, height = {2: (0.32, 0.42), 3: (0.5, 0.28)}.get(i, (0.38, 0.24))
            center = points[i] - ([0, 0.12 * eyes] if i == 2 else [0, 0])
            scale = eyes * luck.uniform(0.85, 1.25)
            mask = np.maximum(
                mask, soft_mask(target.shape, center, (width * scale, height * scale), angle)
            )
        if (
            mask[0].any()
            or mask[-1].any()
            or mask[:, 0].any()
            or mask[:, -1].any()
            or not mask.any()
        ):
            return None
        result = paste(result, match_color(other, result, mask), mask)
    return result


def blend_with_itself(face: np.ndarray, points: np.ndarray):
    center = points[:4].mean(0)
    eyes = np.linalg.norm(points[0] - points[1])
    move = cv2.getRotationMatrix2D(center.tolist(), luck.uniform(-3, 3), luck.uniform(0.95, 1.05))
    move[:, 2] += luck.uniform(-0.05, 0.05, 2) * eyes
    other = cv2.warpAffine(face, move, (SIZE, SIZE), borderMode=cv2.BORDER_REFLECT).astype(
        np.float32
    )
    other = other * luck.uniform(0.92, 1.08, 3) + luck.uniform(-8, 8, 3)
    if luck.random() < 0.5:  # generated faces are often a little too soft
        other = cv2.GaussianBlur(other, (0, 0), luck.uniform(0.4, 1.4))
    axes = eyes * luck.uniform(0.85, 1.15), eyes * luck.uniform(1.05, 1.5)
    mask = soft_mask(face.shape, center, axes, luck.uniform(-8, 8))
    size = int(luck.integers(2, 16)) * 2 + 1
    soft = cv2.GaussianBlur(mask, (size, size), 0)[..., None] * luck.uniform(0.6, 1)
    return np.clip(other * soft + face * (1 - soft), 0, 255).astype(np.uint8)


def main(count: int) -> None:
    images = pd.read_csv("ml/images.csv")
    real = images[(images["split"] == "train") & (images["fake"] == 0)]
    faces = []
    for source, rows in real.groupby("source"):
        for path in rows["path"].sample(min(len(rows), count // 2), random_state=1):
            face = cv2.resize(cv2.imread(path), (SIZE, SIZE), interpolation=cv2.INTER_AREA)
            points = find_landmarks(face)
            if points is not None:
                faces.append(
                    (source, face, points, cv2.cvtColor(face, cv2.COLOR_BGR2LAB).mean((0, 1)))
                )
    print(len(faces), "faces with landmarks")
    OUT.mkdir(parents=True, exist_ok=True)
    by_source = {s: [i for i, f in enumerate(faces) if f[0] == s] for s in {f[0] for f in faces}}
    rows = []
    for number in range(count):
        source = ["portraits", "openforensics"][number % 2]
        name, face, points, color = faces[luck.choice(by_source[source])]
        if number % 3 == 0:
            result = blend_with_itself(face, points)
        else:  # from the most similar of 30 other people
            others = [faces[i] for i in luck.choice(by_source[source], 30)]
            other = min(others, key=lambda f: np.linalg.norm(f[3] - color) + 1e6 * (f[1] is face))
            result = swap_part(face, points, other[1], other[2])
        if result is None:
            continue
        path = OUT / f"{number}.png"
        size = SIZE if source == "portraits" else 256
        cv2.imwrite(str(path), cv2.resize(result, (size, size), interpolation=cv2.INTER_AREA))
        rows.append({"path": path, "fake": 1, "source": "own_edits", "group": -1, "split": "train"})
    pd.DataFrame(rows).to_csv("ml/own_edits.csv", index=False)
    print(len(rows), "own edits")


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 3600)
