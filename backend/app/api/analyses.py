import csv
import io
import uuid
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, File, Form, Query, Response, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from app.api.deps import AdminUser, CurrentUser, Db, PageParams, paginate, search_pattern
from app.api.schemas import ApiModel, Page
from app.core.cache import check_rate_limit
from app.core.config import get_settings
from app.core.errors import AppError, NotFound
from app.db.models import VERDICTS, Analysis, Face, User
from app.ml.detector import load_model_card
from app.services.audit import add_audit_log
from app.services.media import detect_kind

router = APIRouter(tags=["Analyses"])
Verdict = Literal["likely_real", "uncertain", "likely_fake", "no_face"]


class AnalysisRow(ApiModel):
    id: uuid.UUID
    kind: str
    filename: str
    status: str
    error: str | None
    created_at: datetime
    finished_at: datetime | None
    verdict: str | None
    probability: float | None
    feedback: str | None


class FaceOut(ApiModel):
    id: uuid.UUID
    seconds: float
    scene: int
    probability: float
    detection_score: float
    box: list[float]


class AnalysisDetail(AnalysisRow):
    width: int | None
    height: int | None
    duration_seconds: float | None
    frames_checked: int
    file_info: list
    feedback_note: str
    faces: list[FaceOut]
    delete_after: datetime


class FeedbackIn(BaseModel):
    feedback: Literal["correct", "wrong"] | None
    note: Annotated[str, Field(max_length=300)] = ""


def get_analysis(db: Db, user: User, analysis_id: uuid.UUID) -> Analysis:
    """Uploads are private. Others get 404, administrators too."""
    analysis = db.get(Analysis, analysis_id)
    if analysis is None or analysis.user_id != user.id:
        raise NotFound("Analysis not found.")
    return analysis


@router.post("/analyses", response_model=AnalysisRow, status_code=202)
def create_analysis(
    user: CurrentUser,
    db: Db,
    file: Annotated[UploadFile, File()],
    permission: Annotated[bool, Form()] = False,
):
    if not permission:
        raise AppError("Confirm that you may use this file.")
    check_rate_limit(f"analysis:{user.id}", 40, 3600)
    settings = get_settings()
    data = file.file.read(settings.max_video_bytes + 1)
    kind = detect_kind(data)
    if kind is None:
        raise AppError("Use a JPG, PNG or WebP picture, or an MP4, MOV, WebM or AVI video.")
    limit = settings.max_image_bytes if kind == "image" else settings.max_video_bytes
    if len(data) > limit:
        raise AppError(f"This file must be smaller than {limit // 1024 // 1024} MB.")
    analysis = Analysis(
        user_id=user.id, kind=kind, filename=(file.filename or kind)[-200:], upload=data
    )
    db.add(analysis)
    db.commit()
    return analysis


def filter_analyses(user: User, q: str | None, kind: str | None, verdict: str | None):
    query = select(Analysis).where(Analysis.user_id == user.id).order_by(Analysis.created_at.desc())
    if q:
        query = query.where(Analysis.filename.ilike(search_pattern(q)))
    if kind:
        query = query.where(Analysis.kind == kind)
    if verdict:
        query = query.where(Analysis.verdict == verdict)
    return query


@router.get("/analyses", response_model=Page[AnalysisRow])
def list_analyses(
    user: CurrentUser,
    db: Db,
    paging: PageParams,
    q: Annotated[str | None, Query(max_length=100)] = None,
    kind: Literal["image", "video"] | None = None,
    verdict: Verdict | None = None,
):
    return paginate(db, filter_analyses(user, q, kind, verdict), paging)


@router.get("/analyses/export.csv")
def export_csv(user: CurrentUser, db: Db):
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["Date", "File", "Kind", "Verdict", "Probability of fake", "Feedback"])
    for row in db.scalars(filter_analyses(user, None, None, None)):
        # Excel would run a name that starts with = as a formula. The quote stops that.
        name = f"'{row.filename}" if row.filename[:1] in "=+-@" else row.filename
        writer.writerow(
            [row.created_at.isoformat(), name, row.kind, row.verdict or row.status,
             row.probability, row.feedback or ""]
        )  # fmt: skip
    return Response(output.getvalue(), media_type="text/csv")


@router.get("/analyses/{analysis_id}", response_model=AnalysisDetail)
def read_analysis(analysis_id: uuid.UUID, user: CurrentUser, db: Db):
    analysis = get_analysis(db, user, analysis_id)
    analysis.delete_after = analysis.created_at + timedelta(days=get_settings().keep_days)
    return analysis


@router.delete("/analyses/{analysis_id}", status_code=204)
def delete_analysis(analysis_id: uuid.UUID, user: CurrentUser, db: Db) -> None:
    db.delete(get_analysis(db, user, analysis_id))
    add_audit_log(db, user, "analysis.deleted", str(analysis_id))
    db.commit()


@router.put("/analyses/{analysis_id}/feedback", response_model=AnalysisRow)
def give_feedback(analysis_id: uuid.UUID, body: FeedbackIn, user: CurrentUser, db: Db):
    analysis = get_analysis(db, user, analysis_id)
    if analysis.probability is None:
        raise AppError("There is no result to rate.")
    analysis.feedback, analysis.feedback_note = body.feedback, body.note
    db.commit()
    return analysis


def jpeg(data: bytes | None) -> Response:
    if data is None:
        raise NotFound("Picture not found.")
    return Response(
        data, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=3600"}
    )


@router.get("/analyses/{analysis_id}/preview")
def read_preview(analysis_id: uuid.UUID, user: CurrentUser, db: Db):
    return jpeg(get_analysis(db, user, analysis_id).preview)


@router.get("/faces/{face_id}/{picture}")
def read_face(face_id: uuid.UUID, picture: Literal["crop", "heatmap"], user: CurrentUser, db: Db):
    face = db.get(Face, face_id)
    if face is None:
        raise NotFound("Picture not found.")
    get_analysis(db, user, face.analysis_id)
    return jpeg(getattr(face, picture))


@router.get("/dashboard")
def dashboard(user: CurrentUser, db: Db):
    mine = Analysis.user_id == user.id
    verdicts = dict(
        db.execute(
            select(Analysis.verdict, func.count())
            .where(mine, Analysis.status == "completed")
            .group_by(Analysis.verdict)
        ).all()
    )
    first_day = datetime.now(UTC).date() - timedelta(days=13)
    day = func.date(Analysis.created_at)
    per_day = dict(
        db.execute(select(day, func.count()).where(mine, day >= first_day).group_by(day)).all()
    )
    days = [first_day + timedelta(days=i) for i in range(14)]
    recent = db.scalars(filter_analyses(user, None, None, None).limit(6))
    return {
        "verdicts": {name: verdicts.get(name, 0) for name in VERDICTS},
        "total": sum(verdicts.values()),
        "per_day": [{"day": d.isoformat(), "count": per_day.get(d, 0)} for d in days],
        "recent": [AnalysisRow.model_validate(row) for row in recent],
    }


@router.get("/model-card")
def model_card(_: CurrentUser):
    return load_model_card()


@router.get("/admin/overview")
def admin_overview(_: AdminUser, db: Db):
    """Only numbers. Administrators cannot open the pictures of other people."""

    def count_by(column):
        rows = db.execute(select(column, func.count()).where(column.is_not(None)).group_by(column))
        return dict(rows.all())

    seconds = func.extract("epoch", Analysis.finished_at - Analysis.started_at)
    return {
        "users": db.scalar(select(func.count()).select_from(User)),
        "analyses": db.scalar(select(func.count()).select_from(Analysis)),
        "status": count_by(Analysis.status),
        "verdicts": count_by(Analysis.verdict),
        "feedback": count_by(Analysis.feedback),
        "average_seconds": round(float(db.scalar(select(func.avg(seconds))) or 0), 2),
    }
