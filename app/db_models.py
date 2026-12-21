from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class Base(DeclarativeBase):
    pass


class Inspection(Base):
    __tablename__ = "inspections"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    original_filename: Mapped[str] = mapped_column(String(255))
    stored_filename: Mapped[str] = mapped_column(String(255))
    annotated_filename: Mapped[str] = mapped_column(String(255))

    image_width: Mapped[int] = mapped_column(Integer)
    image_height: Mapped[int] = mapped_column(Integer)

    weather_condition: Mapped[str] = mapped_column(String(20), default="unknown", index=True)
    road_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    media_type: Mapped[str] = mapped_column(String(20), default="image", index=True)
    sampled_frames: Mapped[int] = mapped_column(Integer, default=1)
    positive_frames: Mapped[int] = mapped_column(Integer, default=0)
    representative_timestamp_sec: Mapped[float] = mapped_column(Float, default=0.0)
    frames_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    pothole_count: Mapped[int] = mapped_column(Integer, default=0)
    model_pothole_count: Mapped[int] = mapped_column(Integer, default=0)
    risk_level: Mapped[str] = mapped_column(String(20), default="none", index=True)
    review_status: Mapped[str] = mapped_column(String(20), default="pending", index=True)
    review_note: Mapped[str | None] = mapped_column(String(1000), nullable=True)

    model_name: Mapped[str] = mapped_column(String(100))
    model_version: Mapped[str] = mapped_column(String(50))
    created_at: Mapped[str] = mapped_column(String(40), default=utc_now_iso)

    detections: Mapped[list[Detection]] = relationship(
        back_populates="inspection",
        cascade="all, delete-orphan",
    )


class Detection(Base):
    __tablename__ = "detections"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    inspection_id: Mapped[str] = mapped_column(
        ForeignKey("inspections.id", ondelete="CASCADE"),
        index=True,
    )

    class_name: Mapped[str] = mapped_column(String(50), default="pothole")
    source: Mapped[str] = mapped_column(String(20), default="model")
    confidence: Mapped[float] = mapped_column(Float)

    x1: Mapped[float] = mapped_column(Float)
    y1: Mapped[float] = mapped_column(Float)
    x2: Mapped[float] = mapped_column(Float)
    y2: Mapped[float] = mapped_column(Float)

    area_ratio: Mapped[float] = mapped_column(Float)
    risk_score: Mapped[int] = mapped_column(Integer)
    risk_level: Mapped[str] = mapped_column(String(20))
    created_at: Mapped[str] = mapped_column(String(40), default=utc_now_iso)

    inspection: Mapped[Inspection] = relationship(back_populates="detections")
