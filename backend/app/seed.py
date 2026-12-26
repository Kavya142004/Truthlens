"""Demo data. The results are real: every file goes through the same steps as an upload.

The generated faces were made by StyleGAN2, so they are not real people. The astronaut
photo (Eileen Collins) is a public domain picture from NASA.
"""

import tempfile
from datetime import UTC, datetime, timedelta
from pathlib import Path

import cv2
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.db.models import Analysis, User
from app.services.analyzer import run_analysis

DEMO = Path(__file__).parent / "demo"


def make_video(names: list[str]) -> bytes:
    """A short video that slowly moves closer to each picture."""
    with tempfile.NamedTemporaryFile(suffix=".mp4") as file:
        writer = cv2.VideoWriter(file.name, cv2.VideoWriter_fourcc(*"mp4v"), 12, (480, 480))
        for name in names:
            picture = cv2.imread(str(DEMO / name))
            size = min(picture.shape[:2])
            for step in range(18):
                edge = step * size // 200
                part = picture[edge : size - edge, edge : size - edge]
                writer.write(cv2.resize(part, (480, 480)))
        writer.release()
        return Path(file.name).read_bytes()


def run(db: Session, password: str) -> list[str]:
    password_hash = hash_password(password)
    user = User(email="user@example.com", full_name="Meera User", role="user")
    admin = User(email="admin@example.com", full_name="Ravi Admin", role="admin")
    for account in (user, admin):
        account.password_hash = password_hash
        db.add(account)
    db.flush()

    pictures = sorted(path.name for path in DEMO.glob("*.jpg"))
    files = [("image", name, (DEMO / name).read_bytes()) for name in pictures]
    files.append(("video", "slideshow.mp4", make_video(pictures)))
    for number, (kind, name, data) in enumerate(files):
        time = datetime.now(UTC) - timedelta(days=(len(files) - number) * 1.6)
        analysis = Analysis(
            user_id=user.id, kind=kind, filename=name, upload=data, created_at=time, started_at=time
        )
        db.add(analysis)
        db.flush()
        run_analysis(db, analysis)
        analysis.finished_at = time + timedelta(seconds=1)
    db.commit()
    return [user.email, admin.email]
