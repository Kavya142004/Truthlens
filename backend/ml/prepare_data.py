"""Makes one list of images with a label and a split, without duplicates across splits.

    python -m ml.prepare_data <openforensics> <stylegan2> <portraits real> <portraits edited>

openforensics: 10,905 faces (256 x 256) with real/ and fake/ from OpenForensics (Le et al., 2021),
    copied from github.com/grchanduvardhan/Ai-Powered-DeepFake-Detection-System (data/images)
stylegan2: 1,240 generated faces, github.com/sejas/ai-StyleGAN2-faces
portraits: 1,081 real and 960 Photoshop faces, CIPLAB "Real and Fake Face Detection"
"""

import sys
from pathlib import Path

import cv2
import numpy as np
import pandas as pd
from sklearn.model_selection import GroupShuffleSplit

from app.ml.faces import crop_face, find_faces

CROPS = Path("ml/crops")


def picture_hash(path: Path) -> int:
    """dHash: is each pixel brighter than its neighbour? Similar pictures get the same hash."""
    small = cv2.resize(
        cv2.imread(str(path), cv2.IMREAD_GRAYSCALE), (9, 8), interpolation=cv2.INTER_AREA
    )
    bits = (small[:, 1:] > small[:, :-1]).flatten()
    return int("".join("1" if bit else "0" for bit in bits), 2)


def find_groups(hashes: np.ndarray, max_different_bits: int = 6) -> np.ndarray:
    """Pictures with almost the same hash get the same group number."""
    group = np.arange(len(hashes))
    for i, value in enumerate(hashes):
        close = np.bitwise_count(hashes[i + 1 :] ^ value) <= max_different_bits
        for j in np.flatnonzero(close) + i + 1:
            group[group == group[j]] = group[i]
    return group


def cut_out_faces(folder: Path, name: str) -> list[str]:
    """Large portraits go through the same face detection as uploads in the application."""
    (CROPS / name).mkdir(parents=True, exist_ok=True)
    paths = []
    for path in sorted(folder.glob("*.jpg")):
        image = cv2.imread(str(path))
        faces = find_faces(image)
        if faces:
            face = crop_face(image, faces[0]["box"])[0]
            paths.append(str(CROPS / name / f"{path.stem}.png"))
            cv2.imwrite(paths[-1], cv2.resize(face, (384, 384), interpolation=cv2.INTER_AREA))
    return paths


def make_rows(source: str, real: list[str], fake: list[str]) -> pd.DataFrame:
    """70% training, 15% validation, 15% test. A group of similar pictures is never divided."""
    data = pd.DataFrame({"path": real + fake, "fake": [0] * len(real) + [1] * len(fake)})
    data["source"] = source
    data["group"] = find_groups(
        np.array([picture_hash(Path(p)) for p in data["path"]], dtype=np.uint64)
    )
    data["split"] = "train"
    first = GroupShuffleSplit(n_splits=1, test_size=0.3, random_state=42)
    _, rest = next(first.split(data, groups=data["group"]))
    second = GroupShuffleSplit(n_splits=1, test_size=0.5, random_state=42)
    validation, test = next(second.split(rest, groups=data["group"].iloc[rest]))
    data.loc[rest[validation], "split"] = "validation"
    data.loc[rest[test], "split"] = "test"
    return data


def main() -> None:
    openforensics, stylegan2, real, edited = (Path(folder) for folder in sys.argv[1:5])
    small = {
        name: [str(p) for p in sorted((openforensics / name).glob("*.jpg"))]
        for name in ("real", "fake")
    }
    data = pd.concat(
        [
            make_rows("openforensics", small["real"], small["fake"]),
            make_rows("stylegan2", [], cut_out_faces(stylegan2, "stylegan2")),
            make_rows("portraits", cut_out_faces(real, "real"), cut_out_faces(edited, "edited")),
        ]
    )
    data.to_csv("ml/images.csv", index=False)
    print(data.groupby(["source", "split", "fake"]).size())


if __name__ == "__main__":
    main()
