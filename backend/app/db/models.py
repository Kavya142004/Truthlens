import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    LargeBinary,
    MetaData,
    String,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

ROLES = ("user", "admin")
STATUSES = ("queued", "running", "completed", "failed")
VERDICTS = ("likely_real", "uncertain", "likely_fake", "no_face")


class Base(DeclarativeBase):
    metadata = MetaData(
        naming_convention={
            "ix": "ix_%(column_0_label)s",
            "uq": "uq_%(table_name)s_%(column_0_name)s",
            "ck": "ck_%(table_name)s_%(constraint_name)s",
            "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
            "pk": "pk_%(table_name)s",
        }
    )
    type_annotation_map = {datetime: DateTime(timezone=True)}


def uuid_pk() -> Mapped[uuid.UUID]:
    return mapped_column(primary_key=True, default=uuid.uuid4)


def created() -> Mapped[datetime]:
    return mapped_column(server_default=func.now())


def fk(target: str, *, ondelete: str = "CASCADE", **kwargs) -> Mapped:
    return mapped_column(ForeignKey(target, ondelete=ondelete), **kwargs)


def one_of(column: str, values: tuple[str, ...]) -> CheckConstraint:
    allowed = ", ".join(f"'{v}'" for v in values)
    return CheckConstraint(f"{column} IN ({allowed})", name=column)


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        one_of("role", ROLES),
        one_of("theme", ("system", "light", "dark")),
        CheckConstraint("email = lower(email)", name="email_lowercase"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    email: Mapped[str] = mapped_column(String(254), unique=True)
    full_name: Mapped[str] = mapped_column(String(100))
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(20), default=ROLES[0])
    is_active: Mapped[bool] = mapped_column(default=True)
    theme: Mapped[str] = mapped_column(String(10), default="system")
    notifications_enabled: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = created()
    last_login_at: Mapped[datetime | None]


class RefreshToken(Base):
    __tablename__ = "refresh_tokens"

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = fk("users.id", index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime]
    revoked_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = created()

    user: Mapped[User] = relationship()


class Notification(Base):
    __tablename__ = "notifications"
    __table_args__ = (Index("ix_notifications_user_created", "user_id", text("created_at DESC")),)

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = fk("users.id")
    title: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(String(500))
    link: Mapped[str | None] = mapped_column(String(300))
    read_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = created()


class AuditLog(Base):
    __tablename__ = "audit_logs"
    __table_args__ = (Index("ix_audit_logs_created", text("created_at DESC")),)

    id: Mapped[int] = mapped_column(primary_key=True)
    actor_id: Mapped[uuid.UUID | None] = fk("users.id", ondelete="SET NULL")
    action: Mapped[str] = mapped_column(String(50))
    target: Mapped[str] = mapped_column(String(200))
    detail: Mapped[dict] = mapped_column(JSONB, default=dict)
    created_at: Mapped[datetime] = created()

    actor: Mapped[User | None] = relationship()


class Analysis(Base):
    """One uploaded photo or video. The table is also the queue for the background worker."""

    __tablename__ = "analyses"
    __table_args__ = (
        one_of("kind", ("image", "video")),
        one_of("status", STATUSES),
        one_of("verdict", VERDICTS),
        one_of("feedback", ("correct", "wrong")),
        Index("ix_analyses_user_created", "user_id", text("created_at DESC")),
        Index("ix_analyses_status_created", "status", "created_at"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = fk("users.id")
    kind: Mapped[str] = mapped_column(String(5))
    filename: Mapped[str] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(10), default="queued")
    error: Mapped[str | None] = mapped_column(String(300))
    # The uploaded file. Deleted as soon as the analysis is finished.
    upload: Mapped[bytes | None] = mapped_column(LargeBinary, deferred=True)
    # A smaller copy to show on the result page.
    preview: Mapped[bytes | None] = mapped_column(LargeBinary, deferred=True)
    created_at: Mapped[datetime] = created()
    started_at: Mapped[datetime | None]
    finished_at: Mapped[datetime | None]

    verdict: Mapped[str | None] = mapped_column(String(12))
    probability: Mapped[float | None]
    width: Mapped[int | None]
    height: Mapped[int | None]
    duration_seconds: Mapped[float | None]
    frames_checked: Mapped[int] = mapped_column(default=0)
    # What the file itself says: format, camera, editing software.
    file_info: Mapped[list] = mapped_column(JSONB, default=list)
    feedback: Mapped[str | None] = mapped_column(String(7))
    feedback_note: Mapped[str] = mapped_column(String(300), default="")

    faces: Mapped[list["Face"]] = relationship(
        order_by="Face.seconds, Face.probability.desc()", passive_deletes=True
    )


class Face(Base):
    """One face in a photo, or in one frame of a video."""

    __tablename__ = "faces"

    id: Mapped[uuid.UUID] = uuid_pk()
    analysis_id: Mapped[uuid.UUID] = fk("analyses.id", index=True)
    seconds: Mapped[float] = mapped_column(default=0)
    scene: Mapped[int] = mapped_column(default=0, server_default="0")
    probability: Mapped[float]
    detection_score: Mapped[float]
    # Position in the picture: x, y, width and height between 0 and 1.
    box: Mapped[list] = mapped_column(JSONB)
    crop: Mapped[bytes] = mapped_column(LargeBinary, deferred=True)
    heatmap: Mapped[bytes] = mapped_column(LargeBinary, deferred=True)
