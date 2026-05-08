from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class Cart(Base):
    __tablename__ = "carts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    cart_id: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    beacon_id: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    x: Mapped[float] = mapped_column(Float, default=0)
    y: Mapped[float] = mapped_column(Float, default=0)
    current_zone: Mapped[str] = mapped_column(String(64), index=True)
    direction: Mapped[str] = mapped_column(String(16), default="idle")
    speed: Mapped[float] = mapped_column(Float, default=0)
    confidence_score: Mapped[float] = mapped_column(Float, default=0)
    signal_quality: Mapped[float] = mapped_column(Float, default=0)
    gateway_assignment: Mapped[str] = mapped_column(String(64), default="")
    status: Mapped[str] = mapped_column(String(32), default="active", index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[DateTime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    history: Mapped[list["CartHistory"]] = relationship(
        back_populates="cart", cascade="all, delete-orphan"
    )


class CartHistory(Base):
    __tablename__ = "cart_history"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    cart_id_ref: Mapped[int] = mapped_column(
        ForeignKey("carts.id", ondelete="CASCADE"), index=True
    )
    x: Mapped[float] = mapped_column(Float)
    y: Mapped[float] = mapped_column(Float)
    zone: Mapped[str] = mapped_column(String(64), index=True)
    confidence: Mapped[float] = mapped_column(Float)
    timestamp: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )

    cart: Mapped["Cart"] = relationship(back_populates="history")


class Alert(Base):
    __tablename__ = "alerts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    alert_type: Mapped[str] = mapped_column(String(64), index=True)
    severity: Mapped[str] = mapped_column(String(16), index=True)
    message: Mapped[str] = mapped_column(Text)
    cart_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    acknowledged: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    created_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )


class Gateway(Base):
    __tablename__ = "gateways"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    gateway_id: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    zone: Mapped[str] = mapped_column(String(64), index=True)
    x: Mapped[float] = mapped_column(Float)
    y: Mapped[float] = mapped_column(Float)
    status: Mapped[str] = mapped_column(String(16), default="online")
    packet_rate: Mapped[float] = mapped_column(Float, default=0)
    signal_range: Mapped[float] = mapped_column(Float, default=12.0)


class GatewayMetric(Base):
    __tablename__ = "gateway_metrics"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    gateway_id: Mapped[str] = mapped_column(String(64), index=True)
    packet_rate: Mapped[float] = mapped_column(Float, default=0)
    signal_quality: Mapped[float] = mapped_column(Float, default=0)
    online: Mapped[bool] = mapped_column(Boolean, default=True)
    recorded_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )


class Zone(Base):
    __tablename__ = "zones"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    x1: Mapped[float] = mapped_column(Float)
    y1: Mapped[float] = mapped_column(Float)
    x2: Mapped[float] = mapped_column(Float)
    y2: Mapped[float] = mapped_column(Float)


class Truck(Base):
    __tablename__ = "trucks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    truck_id: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    plate_number: Mapped[str] = mapped_column(String(32), index=True)
    driver_name: Mapped[str] = mapped_column(String(128), default="")
    cargo_type: Mapped[str] = mapped_column(String(128), default="")

    entry_time: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    exit_time: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    current_status: Mapped[str] = mapped_column(String(32), default="outside", index=True)
    current_location: Mapped[str] = mapped_column(String(128), default="", index=True)
    trip_duration: Mapped[float] = mapped_column(Float, default=0.0)
    assigned_zone: Mapped[str] = mapped_column(String(64), default="", index=True)

    x: Mapped[float] = mapped_column(Float, default=0)
    y: Mapped[float] = mapped_column(Float, default=0)
    speed: Mapped[float] = mapped_column(Float, default=0)
    confidence_score: Mapped[float] = mapped_column(Float, default=0)

    updated_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), index=True
    )

    history: Mapped[list["TruckHistory"]] = relationship(
        back_populates="truck", cascade="all, delete-orphan"
    )


class TruckHistory(Base):
    __tablename__ = "truck_history"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    truck_id_ref: Mapped[int] = mapped_column(
        ForeignKey("trucks.id", ondelete="CASCADE"), index=True
    )
    x: Mapped[float] = mapped_column(Float)
    y: Mapped[float] = mapped_column(Float)
    zone: Mapped[str] = mapped_column(String(64), index=True)
    status: Mapped[str] = mapped_column(String(32), index=True)
    confidence: Mapped[float] = mapped_column(Float, default=0)
    timestamp: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )

    truck: Mapped["Truck"] = relationship(back_populates="history")


class Analytics(Base):
    __tablename__ = "analytics"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    metric: Mapped[str] = mapped_column(String(64), index=True)
    value: Mapped[float] = mapped_column(Float)
    recorded_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )


class MovementEvent(Base):
    __tablename__ = "movement_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    asset_kind: Mapped[str] = mapped_column(String(16), index=True)  # cart|truck
    asset_id: Mapped[str] = mapped_column(String(64), index=True)
    event_type: Mapped[str] = mapped_column(String(64), index=True)  # zone_enter|zone_exit|idle|gate_entry|gate_exit
    from_zone: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    to_zone: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    speed: Mapped[float] = mapped_column(Float, default=0)
    confidence: Mapped[float] = mapped_column(Float, default=0)
    timestamp: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )


class CongestionEvent(Base):
    __tablename__ = "congestion_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    zone: Mapped[str] = mapped_column(String(64), index=True)
    severity: Mapped[str] = mapped_column(String(16), index=True)  # low|medium|high|critical
    cart_count: Mapped[int] = mapped_column(Integer, default=0)
    started_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )
    ended_at: Mapped[DateTime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)


class BeaconSignal(Base):
    __tablename__ = "beacon_signals"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    cart_id_ref: Mapped[int] = mapped_column(
        ForeignKey("carts.id", ondelete="CASCADE"), index=True
    )
    gateway_id: Mapped[str] = mapped_column(String(64), index=True)
    rssi: Mapped[float] = mapped_column(Float)
    noise: Mapped[float] = mapped_column(Float)
    quality: Mapped[float] = mapped_column(Float)
    timestamp: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )


class SystemHealth(Base):
    __tablename__ = "system_health"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    cpu: Mapped[float] = mapped_column(Float, default=10)
    memory: Mapped[float] = mapped_column(Float, default=20)
    ws_clients: Mapped[int] = mapped_column(Integer, default=0)
    active_carts: Mapped[int] = mapped_column(Integer, default=0)
    timestamp: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )

Index("ix_history_cart_ts", CartHistory.cart_id_ref, CartHistory.timestamp)
Index("ix_history_truck_ts", TruckHistory.truck_id_ref, TruckHistory.timestamp)
Index("ix_move_asset_ts", MovementEvent.asset_kind, MovementEvent.asset_id, MovementEvent.timestamp)

