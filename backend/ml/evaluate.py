"""Sets temperature and limits on the validation pictures and measures the test pictures.

    python -m ml.evaluate first     after ml.train first and ml.export second, only writes ml/first_step.json
    python -m ml.evaluate second    after ml.train second and ml.export second
    python -m ml.evaluate third     after ml.train third and ml.export third
    python -m ml.evaluate           both networks together, writes the model card of the app

The test pictures come from three sources, see ml/prepare_data.py. The portraits and the StyleGAN2
faces went through the same face detection as uploads in the application.
"""

import json
import sys
from datetime import date
from functools import partial
from pathlib import Path

import cv2
import numpy as np
import pandas as pd
from scipy.optimize import minimize_scalar
from sklearn.metrics import (
    accuracy_score,
    log_loss,
    precision_score,
    recall_score,
    roc_auc_score,
    roc_curve,
)

from app.ml.detector import ARTIFACTS, ask_network, run_model, to_probability

STEPS = {"first": 224, "second": 224, "third": 320}


def score_images(images: list[np.ndarray]) -> np.ndarray:
    step = sys.argv[1:]  # without a step: both networks, like in the app
    ask = partial(ask_network, STEPS[step[0]]) if step else run_model
    return np.concatenate([ask(images[i : i + 32])[0] for i in range(0, len(images), 32)])


def score_files(paths: list[str], quality: int | None = None) -> np.ndarray:
    scores = []
    for start in range(0, len(paths), 256):
        images = [cv2.imread(p) for p in paths[start : start + 256]]
        if quality:  # save again as JPEG, like messengers do
            options = [cv2.IMWRITE_JPEG_QUALITY, quality]
            images = [cv2.imdecode(cv2.imencode(".jpg", i, options)[1], 1) for i in images]
        scores.append(score_images(images))
    return np.concatenate(scores)


def find_limits(truth: np.ndarray, probability: np.ndarray, sources: np.ndarray) -> dict:
    """The verdict should be right in 97% of the cases on the validation pictures. A real picture that is
    called fake can hurt a person, so this may happen to at most 7% of the real pictures of each source.
    Everything between the two limits is shown as "not certain"."""
    wanted, most_alarms = 0.97, 0.07
    real_groups = [
        probability[(sources == s) & (truth == 0)] for s in np.unique(sources[truth == 0])
    ]
    fake = real = 0.5
    for limit in np.arange(0.5, 0.991, 0.01):
        alarms = max((group >= limit).mean() for group in real_groups)
        if truth[probability >= limit].mean() >= wanted and alarms <= most_alarms:
            fake = limit
            break
        fake = 0.99
    for limit in np.arange(0.5, 0.009, -0.01):
        if (1 - truth[probability <= limit]).mean() >= wanted:
            real = limit
            break
        real = 0.01
    return {"fake": round(float(fake), 2), "real": round(float(real), 2)}


def measure(truth: np.ndarray, probability: np.ndarray) -> dict:
    said_fake = probability >= 0.5
    return {
        "pictures": len(truth),
        "accuracy": round(accuracy_score(truth, said_fake), 4),
        "precision": round(precision_score(truth, said_fake), 4),
        "recall": round(recall_score(truth, said_fake), 4),
        "roc_auc": round(roc_auc_score(truth, probability), 4),
    }


def share(probability: np.ndarray, limits: dict) -> dict:
    return {
        "pictures": len(probability),
        "likely_fake": round(float((probability >= limits["fake"]).mean()), 4),
        "likely_real": round(float((probability <= limits["real"]).mean()), 4),
        "more_than_half": round(float((probability >= 0.5).mean()), 4),
    }


def main() -> None:
    images = pd.read_csv("ml/images.csv")
    parts = {name: images[images["split"] == name] for name in ("train", "validation", "test")}

    truth = parts["validation"]["fake"].to_numpy()
    scores = score_files(parts["validation"]["path"].tolist())
    best = minimize_scalar(
        lambda t: log_loss(truth, to_probability(scores, t)), bounds=(0.5, 5), method="bounded"
    )
    temperature = round(float(best.x), 3)
    sources = parts["validation"]["source"].to_numpy(str)
    limits = find_limits(truth, to_probability(scores, temperature), sources)

    test = parts["test"]
    truth, paths = test["fake"].to_numpy(), test["path"].tolist()
    probability = to_probability(score_files(paths), temperature)
    kinds = {
        "swapped": (test["source"] == "openforensics") & (test["fake"] == 1),
        "swapped_real": (test["source"] == "openforensics") & (test["fake"] == 0),
        "generated": test["source"] == "stylegan2",
        "edited": (test["source"] == "portraits") & (test["fake"] == 1),
        "portraits_real": (test["source"] == "portraits") & (test["fake"] == 0),
    }
    by_kind = {name: share(probability[rows.to_numpy()], limits) for name, rows in kinds.items()}
    if sys.argv[1:]:
        Path(f"ml/{sys.argv[1]}_step.json").write_text(json.dumps(by_kind, indent=1))
        print(json.dumps(by_kind, indent=1))
        return

    decided = (probability >= limits["fake"]) | (probability <= limits["real"])
    result = measure(truth, probability)
    result["decided"] = round(float(decided.mean()), 4)
    result["accuracy_when_decided"] = round(
        accuracy_score(truth[decided], probability[decided] >= 0.5), 4
    )
    wrong_way, found, _ = roc_curve(truth, probability)
    steps = np.linspace(0, len(found) - 1, 40).astype(int)
    groups = np.array_split(np.argsort(probability), 10)
    card = {
        "version": date.today().isoformat(),
        "temperature": temperature,
        "limits": limits,
        "training_pictures": len(parts["train"]),
        "own_edits": len(pd.read_csv("ml/own_edits.csv")),
        "validation_pictures": len(parts["validation"]),
        "test": result,
        "saved_again": {
            str(q): measure(truth, to_probability(score_files(paths, q), temperature))
            for q in (70, 40)
        },
        "by_kind": by_kind,
        **{f"{step}_step": json.loads(Path(f"ml/{step}_step.json").read_text()) for step in STEPS},
        "roc": [[round(float(wrong_way[i]), 4), round(float(found[i]), 4)] for i in steps],
        "calibration": [
            {
                "predicted": round(float(probability[g].mean()), 4),
                "actual": round(float(truth[g].mean()), 4),
            }
            for g in groups
        ],
    }
    (ARTIFACTS / "model_card.json").write_text(json.dumps(card, indent=2))
    print(json.dumps({k: v for k, v in card.items() if k not in ("roc", "calibration")}, indent=1))


if __name__ == "__main__":
    main()
