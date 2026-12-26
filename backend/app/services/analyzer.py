"""Runs an analysis: open the file, find the faces, ask the model and save the result."""

import logging
from datetime import UTC, datetime, timedelta

import numpy as np
from sqlalchemy import delete, or_, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import Analysis, Face, User
from app.ml.detector import draw_heatmap, get_verdict, predict
from app.ml.faces import crop_face, find_faces
from app.services.media import MediaError, make_smaller, open_image, open_video, to_jpeg
from app.services.notifications import notify

logger = logging.getLogger(__name__)
STUCK_AFTER = timedelta(minutes=10)
VERDICT_TEXT = {
    "likely_fake": "Likely fake",
    "likely_real": "No signs of manipulation found",
    "uncertain": "Not certain",
    "no_face": "No face found",
}


def combine(faces: list[Face]) -> float:
    """One number for the whole file.

    A photo is as suspicious as its most suspicious face. In a video one bad frame is not
    enough, so we take the highest face of every frame and then the average of each scene.
    The most suspicious scene counts, because often only a part of a video is manipulated."""
    scenes: dict[int, dict[float, float]] = {}
    for face in faces:
        frames = scenes.setdefault(face.scene, {})
        frames[face.seconds] = max(frames.get(face.seconds, 0), face.probability)
    return max(float(np.mean(list(frames.values()))) for frames in scenes.values())


def run_analysis(db: Session, analysis: Analysis) -> None:
    is_video = analysis.kind == "video"
    media = open_video(analysis.upload) if is_video else open_image(analysis.upload)
    faces: list[Face] = []
    for seconds, picture, scene in media.frames:
        height, width = picture.shape[:2]
        found = find_faces(picture, max_faces=2 if is_video else 6)
        if not found:
            continue
        crops, places = zip(*(crop_face(picture, face["box"]) for face in found), strict=True)
        probabilities, maps = predict(list(crops))
        for face, crop, place, probability, heat in zip(
            found, crops, places, probabilities, maps, strict=True
        ):
            small = make_smaller(crop, 320)
            box = [place[0] / width, place[1] / height, place[2] / width, place[3] / height]
            faces.append(
                Face(
                    analysis_id=analysis.id,
                    seconds=seconds,
                    scene=scene,
                    probability=round(float(probability), 4),
                    detection_score=face["score"],
                    box=[round(v, 4) for v in box],
                    crop=to_jpeg(small),
                    heatmap=to_jpeg(draw_heatmap(small, heat)),
                )
            )
    db.add_all(faces)
    analysis.width, analysis.height = media.width, media.height
    analysis.duration_seconds = media.duration
    analysis.frames_checked = len(media.frames)
    analysis.file_info = media.info
    analysis.preview = to_jpeg(make_smaller(media.frames[0][1], 1280))
    if faces:
        analysis.probability = round(combine(faces), 4)
        analysis.verdict = get_verdict(analysis.probability)
    else:
        analysis.verdict = "no_face"
    analysis.status, analysis.upload = "completed", None
    analysis.finished_at = datetime.now(UTC)


def claim_next(db: Session) -> Analysis | None:
    """Take the oldest waiting row. SKIP LOCKED means that two workers never get the same
    one. Rows that got stuck because the server stopped are taken again."""
    now = datetime.now(UTC)
    stuck = (Analysis.status == "running") & (Analysis.started_at < now - STUCK_AFTER)
    analysis = db.scalar(
        select(Analysis)
        .where(or_(Analysis.status == "queued", stuck))
        .order_by(Analysis.created_at)
        .limit(1)
        .with_for_update(skip_locked=True)
    )
    if analysis:
        analysis.status, analysis.started_at = "running", now
        db.commit()
    return analysis


def process_next(db: Session) -> bool:
    """Run one waiting analysis. Returns False when there is nothing to do."""
    analysis = claim_next(db)
    if analysis is None:
        return False
    analysis_id = analysis.id
    try:
        run_analysis(db, analysis)
        db.commit()
    except Exception as error:
        db.rollback()
        analysis = db.get(Analysis, analysis_id)
        if analysis is None:  # deleted by the user while we were working
            return True
        analysis.status, analysis.upload = "failed", None
        analysis.finished_at = datetime.now(UTC)
        if isinstance(error, MediaError):
            analysis.error = str(error)
        else:
            logger.exception("Analysis %s failed", analysis_id)
            analysis.error = "The analysis failed. Please try again."
        db.commit()
    user = db.get(User, analysis.user_id)
    title = VERDICT_TEXT.get(analysis.verdict, "Analysis failed")
    notify(db, user, title, analysis.filename, f"/app/analyses/{analysis.id}")
    db.commit()
    return True


def delete_old(db: Session) -> int:
    limit = datetime.now(UTC) - timedelta(days=get_settings().keep_days)
    result = db.execute(delete(Analysis).where(Analysis.created_at < limit))
    db.commit()
    return result.rowcount
