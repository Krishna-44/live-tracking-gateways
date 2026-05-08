"""Production-extension SQLAlchemy models.

Kept in a separate module so they can be added without touching
``models.py`` (the original is still the source of truth for the legacy
schema). All new tables are migration-safe and Timescale-ready (designed
around a single ``ts``/``recorded_at`` column for hypertable conversion later).
"""

from __future__ import annotations

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.models import Base


class FusedPosition(Base):
    """Camera-BLE sensor-fusion output, one row per accepted fix."""

    __tablename__ = "fused_positions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    cart_id: Mapped[str] = mapped_column(String(64), index=True)
    x: Mapped[float] = mapped_column(Float)
    y: Mapped[float] = mapped_column(Float)
    zone: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    source: Mapped[str] = mapped_column(String(16), default="ble", index=True)
    confidence: Mapped[float] = mapped_column(Float, default=0.0)
    camera_channel: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    tag_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    ble_x: Mapped[float | None] = mapped_column(Float, nullable=True)
    ble_y: Mapped[float | None] = mapped_column(Float, nullable=True)
    ble_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    cam_x: Mapped[float | None] = mapped_column(Float, nullable=True)
    cam_y: Mapped[float | None] = mapped_column(Float, nullable=True)
    cam_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    ts: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )


class CameraDetectionRow(Base):
    __tablename__ = "camera_detections"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    channel: Mapped[str] = mapped_column(String(64), index=True)
    tag_family: Mapped[str] = mapped_column(String(32))
    tag_id: Mapped[int] = mapped_column(Integer, index=True)
    cart_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    px: Mapped[float] = mapped_column(Float)
    py: Mapped[float] = mapped_column(Float)
    world_x: Mapped[float] = mapped_column(Float)
    world_y: Mapped[float] = mapped_column(Float)
    confidence: Mapped[float] = mapped_column(Float)
    ts: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )


class FusionMetric(Base):
    __tablename__ = "fusion_metrics"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    cart_id: Mapped[str] = mapped_column(String(64), index=True)
    ble_only: Mapped[int] = mapped_column(Integer, default=0)
    fused: Mapped[int] = mapped_column(Integer, default=0)
    camera_overrides: Mapped[int] = mapped_column(Integer, default=0)
    rejected_stale: Mapped[int] = mapped_column(Integer, default=0)
    avg_confidence: Mapped[float] = mapped_column(Float, default=0.0)
    recorded_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )


class CameraRecord(Base):
    """Full camera registry — provisioning, IP, calibration, status."""

    __tablename__ = "cameras_registry"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    channel: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    rtsp_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    ip_address: Mapped[str | None] = mapped_column(String(45), nullable=True)
    onvif_port: Mapped[int | None] = mapped_column(Integer, nullable=True)
    username: Mapped[str | None] = mapped_column(String(64), nullable=True)
    password: Mapped[str | None] = mapped_column(String(128), nullable=True)
    zone: Mapped[str | None] = mapped_column(String(64), index=True, nullable=True)
    gateway_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    floor_x: Mapped[float] = mapped_column(Float, default=0.0)
    floor_y: Mapped[float] = mapped_column(Float, default=0.0)
    floor_w: Mapped[float] = mapped_column(Float, default=20.0)
    floor_h: Mapped[float] = mapped_column(Float, default=20.0)
    pixel_w: Mapped[int] = mapped_column(Integer, default=1280)
    pixel_h: Mapped[int] = mapped_column(Integer, default=720)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    online: Mapped[bool] = mapped_column(Boolean, default=False)
    last_frame_at: Mapped[DateTime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, index=True
    )
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    group_name: Mapped[str | None] = mapped_column(String(64), nullable=True)
    calibration: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class TagAssignment(Base):
    __tablename__ = "tag_assignments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tag_family: Mapped[str] = mapped_column(String(32), index=True)
    tag_id: Mapped[int] = mapped_column(Integer, index=True)
    cart_id: Mapped[str] = mapped_column(String(64), index=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class GeoFence(Base):
    __tablename__ = "geofences"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(128))
    zone_id: Mapped[str] = mapped_column(String(64), index=True)
    severity: Mapped[str] = mapped_column(String(16), default="medium")
    message: Mapped[str | None] = mapped_column(Text, nullable=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class GatewayScanResult(Base):
    """Aggregated RF scan rows: which gateway saw which beacon at which RSSI."""

    __tablename__ = "gateway_scans"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    gateway_id: Mapped[str] = mapped_column(String(64), index=True)
    beacon_mac: Mapped[str] = mapped_column(String(32), index=True)
    rssi: Mapped[float] = mapped_column(Float)
    rssi_smooth: Mapped[float] = mapped_column(Float, default=0.0)
    samples: Mapped[int] = mapped_column(Integer, default=1)
    last_seen: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )


class RfCalibrationSnapshot(Base):
    __tablename__ = "rf_calibration"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(128), index=True)
    summary: Mapped[dict] = mapped_column(JSON)
    coverage_grid: Mapped[dict] = mapped_column(JSON)
    recommendations: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )


class GeometryBlueprint(Base):
    __tablename__ = "geometry_blueprints"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(128), index=True)
    width: Mapped[float] = mapped_column(Float, default=60.0)
    height: Mapped[float] = mapped_column(Float, default=40.0)
    polygons: Mapped[dict] = mapped_column(JSON)
    obstacles: Mapped[dict] = mapped_column(JSON)
    walls: Mapped[dict] = mapped_column(JSON)
    lanes: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )


Index("ix_fused_positions_cart_ts", FusedPosition.cart_id, FusedPosition.ts)
Index("ix_camera_detections_cart_ts", CameraDetectionRow.cart_id, CameraDetectionRow.ts)
Index("ix_gateway_scans_pair", GatewayScanResult.gateway_id, GatewayScanResult.beacon_mac)
