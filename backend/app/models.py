from sqlalchemy import BigInteger, Boolean, Column, Float, ForeignKey, Index, Integer, JSON, String
from app.db import Base


class Device(Base):
    """Danh sach chau cay, trang thai ket noi va toa do goi thoi tiet."""

    __tablename__ = "devices"

    id = Column(String(64), primary_key=True)
    name = Column(String(128), nullable=False, default="Chau cay")
    plant_type = Column(String(64), nullable=False, default="ca_phe")
    lat = Column(Float, nullable=True)
    lon = Column(Float, nullable=True)
    online = Column(Boolean, nullable=False, default=False)
    last_seen = Column(BigInteger, nullable=True)


class Telemetry(Base):
    """Du lieu cam bien gui tu ESP32 moi 5 phut hoac khi bom bat/tat."""

    __tablename__ = "telemetry"
    __table_args__ = (Index("ix_telemetry_device_ts", "device_id", "ts"),)

    id = Column(Integer, primary_key=True, autoincrement=True)
    device_id = Column(String(64), ForeignKey("devices.id", ondelete="CASCADE"), nullable=False)
    ts = Column(BigInteger, nullable=False)
    soil_raw = Column(Integer, nullable=True)
    soil_pct = Column(Float, nullable=True)
    light_pct = Column(Float, nullable=True)
    temp = Column(Float, nullable=True)
    hum = Column(Float, nullable=True)
    water_raw = Column(Integer, nullable=True)
    water_ok = Column(Boolean, nullable=True)
    rain = Column(Boolean, nullable=True)
    pump = Column(Boolean, nullable=True)
    mode = Column(String(32), nullable=True)


class Event(Base):
    """Nhat ky bom, canh bao het nuoc, loi cam bien, bat thuong AI."""

    __tablename__ = "events"
    __table_args__ = (Index("ix_events_device_ts", "device_id", "ts"),)

    id = Column(Integer, primary_key=True, autoincrement=True)
    device_id = Column(String(64), ForeignKey("devices.id", ondelete="CASCADE"), nullable=False)
    ts = Column(BigInteger, nullable=False)
    type = Column(String(64), nullable=False)
    reason = Column(String(256), nullable=True)
    data = Column(JSON, nullable=True)


class Command(Base):
    """Theo doi tung lenh da gui xuong ESP32 va ket qua ack."""

    __tablename__ = "commands"

    id = Column(String(64), primary_key=True)
    device_id = Column(String(64), ForeignKey("devices.id", ondelete="CASCADE"), nullable=False)
    created_at = Column(BigInteger, nullable=False)
    action = Column(String(32), nullable=False)
    params = Column(JSON, nullable=True)
    source = Column(String(32), nullable=False, default="web")  # web | schedule | ai
    status = Column(String(32), nullable=False, default="sent")  # sent | ok | rejected | timeout
    ack_msg = Column(String(256), nullable=True)


class Config(Base):
    """Nguong tuoi, hieu chuan, che do hien tai (gui retained xuong ESP32)."""

    __tablename__ = "configs"

    device_id = Column(String(64), ForeignKey("devices.id", ondelete="CASCADE"), primary_key=True)
    version = Column(Integer, nullable=False, default=1)
    data = Column(JSON, nullable=False)
    updated_at = Column(BigInteger, nullable=False)


class Schedule(Base):
    """Lich tuoi cho che do hen gio."""

    __tablename__ = "schedules"

    id = Column(Integer, primary_key=True, autoincrement=True)
    device_id = Column(String(64), ForeignKey("devices.id", ondelete="CASCADE"), nullable=False)
    time = Column(String(5), nullable=False)  # HH:MM
    duration_s = Column(Integer, nullable=False, default=10)
    days = Column(String(32), nullable=False, default="T2,T3,T4,T5,T6,T7,CN")
    enabled = Column(Boolean, nullable=False, default=True)


class AIResult(Base):
    """Ket qua du doan luong nuoc, bat thuong, nhan dien benh la."""

    __tablename__ = "ai_results"
    __table_args__ = (Index("ix_ai_results_device_ts", "device_id", "ts"),)

    id = Column(Integer, primary_key=True, autoincrement=True)
    device_id = Column(String(64), ForeignKey("devices.id", ondelete="CASCADE"), nullable=False)
    ts = Column(BigInteger, nullable=False)
    kind = Column(String(32), nullable=False)  # water_plan | anomaly | leaf
    result = Column(JSON, nullable=False)
    confidence = Column(Float, nullable=True)
