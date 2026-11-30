from __future__ import annotations

import enum
import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    create_engine,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship, sessionmaker


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class SessionStatus(str, enum.Enum):
    CREATED = "created"
    ALIGNING = "aligning"
    CHALLENGE_ACTIVE = "challenge_active"
    CHALLENGE_FAILED = "challenge_failed"
    VERIFIED = "verified"
    CAPTURED = "captured"
    CONFIRMED = "confirmed"
    EXPIRED = "expired"


class ChallengeType(str, enum.Enum):
    BLINK = "blink"
    BLINK_TWICE = "blinkTwice"
    NOD = "nod"
    LOOK_UP = "lookUp"
    TURN_LEFT = "turnLeft"
    TURN_RIGHT = "turnRight"
    SMILE = "smile"
    MOUTH_OPEN = "mouthOpen"


class Verdict(str, enum.Enum):
    PENDING = "pending"
    PASSED = "passed"
    FAILED = "failed"


class LivenessSession(Base):
    __tablename__ = "sessions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    status: Mapped[str] = mapped_column(String(32), default=SessionStatus.CREATED.value)
    challenge_order: Mapped[str] = mapped_column(Text, default="[]")  # JSON list
    active_index: Mapped[int] = mapped_column(Integer, default=0)
    passed_challenges: Mapped[str] = mapped_column(Text, default="[]")  # JSON list
    deadline_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    align_since_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    spoof_score: Mapped[float] = mapped_column(Float, default=0.0)
    quality_ok: Mapped[bool] = mapped_column(Boolean, default=False)
    face_present: Mapped[bool] = mapped_column(Boolean, default=False)
    instruction: Mapped[str] = mapped_column(Text, default="")
    seconds_left: Mapped[int] = mapped_column(Integer, default=0)
    verdict: Mapped[str] = mapped_column(String(16), default=Verdict.PENDING.value)
    portrait_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    motion_state: Mapped[str] = mapped_column(Text, default="{}")  # JSON
    last_frame_at_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )

    events: Mapped[list[ChallengeEvent]] = relationship(back_populates="session")
    frames: Mapped[list[FrameEvent]] = relationship(back_populates="session")


class ChallengeEvent(Base):
    __tablename__ = "challenge_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(ForeignKey("sessions.id"), index=True)
    event_type: Mapped[str] = mapped_column(String(64))
    challenge: Mapped[str | None] = mapped_column(String(32), nullable=True)
    detail: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    session: Mapped[LivenessSession] = relationship(back_populates="events")


class FrameEvent(Base):
    __tablename__ = "frame_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(ForeignKey("sessions.id"), index=True)
    face_count: Mapped[int] = mapped_column(Integer, default=0)
    quality_ok: Mapped[bool] = mapped_column(Boolean, default=False)
    spoof_score: Mapped[float] = mapped_column(Float, default=0.0)
    luminance: Mapped[float] = mapped_column(Float, default=0.0)
    blur_var: Mapped[float] = mapped_column(Float, default=0.0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    session: Mapped[LivenessSession] = relationship(back_populates="frames")


class Artifact(Base):
    __tablename__ = "artifacts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(ForeignKey("sessions.id"), index=True)
    kind: Mapped[str] = mapped_column(String(32))
    path: Mapped[str] = mapped_column(String(512))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


_engine = None
_SessionLocal = None


def init_db(database_url: str):
    global _engine, _SessionLocal
    connect_args = {}
    if database_url.startswith("sqlite"):
        connect_args = {"check_same_thread": False, "timeout": 30}
    _engine = create_engine(
        database_url,
        connect_args=connect_args,
        pool_pre_ping=True,
    )
    _SessionLocal = sessionmaker(bind=_engine, autoflush=False, autocommit=False)
    Base.metadata.create_all(bind=_engine)
    return _engine


def get_session_factory():
    if _SessionLocal is None:
        raise RuntimeError("Database not initialized")
    return _SessionLocal
