import time
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.auth import create_access_token, require_jwt, require_jwt_or_api_key
from app.config import settings
from app.db import get_db
from app.models import AIResult, Command, Config, Device, Event, Schedule, Telemetry
from app.mqtt_client import DEFAULT_CONFIG, mqtt_service
from app.services.weather import fetch_weather
from app.ws import ws_manager

router = APIRouter(prefix="/api")
VN_TZ = timezone(timedelta(hours=7))


# ---------- Schemas ----------
class LoginRequest(BaseModel):
    username: str
    password: str


class DeviceUpsert(BaseModel):
    id: str = Field(min_length=1, max_length=64)
    name: str = "Chau cay"
    plant_type: str = "ca_phe"
    lat: float | None = None
    lon: float | None = None


class CommandRequest(BaseModel):
    action: str = Field(pattern="^(pump_on|pump_off|set_mode)$")
    duration_s: int | None = Field(default=None, ge=1, le=60)
    mode: str | None = Field(default=None, pattern="^(auto|manual|schedule|ai)$")


class ConfigUpdate(BaseModel):
    data: dict[str, Any]


class ScheduleCreate(BaseModel):
    time: str = Field(pattern=r"^\d{2}:\d{2}$")
    duration_s: int = Field(default=10, ge=1, le=60)
    days: str = "T2,T3,T4,T5,T6,T7,CN"
    enabled: bool = True


class AIResultCreate(BaseModel):
    kind: str = Field(pattern="^(water_plan|anomaly|leaf)$")
    result: dict[str, Any]
    confidence: float | None = None
    ts: int | None = None


# ---------- Auth & Health ----------
@router.get("/health")
def health_check() -> dict[str, str]:
    return {"status": "ok"}


@router.post("/auth/login")
def login(body: LoginRequest) -> dict[str, str]:
    if body.username != settings.admin_username or body.password != settings.admin_password:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Sai tai khoan hoac mat khau")
    token = create_access_token(body.username)
    return {"access_token": token, "token_type": "bearer"}


# ---------- Devices & Telemetry ----------
@router.get("/devices")
def list_devices(db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    devices = db.query(Device).all()
    return [
        {
            "id": d.id,
            "name": d.name,
            "plant_type": d.plant_type,
            "lat": d.lat,
            "lon": d.lon,
            "online": d.online,
            "last_seen": d.last_seen,
        }
        for d in devices
    ]


@router.post("/devices")
def upsert_device(body: DeviceUpsert, db: Session = Depends(get_db), _: str = Depends(require_jwt)) -> dict[str, Any]:
    dev = db.query(Device).filter(Device.id == body.id).first()
    if not dev:
        dev = Device(id=body.id)
        db.add(dev)
    dev.name = body.name
    dev.plant_type = body.plant_type
    dev.lat = body.lat
    dev.lon = body.lon
    db.commit()
    db.refresh(dev)
    return {"id": dev.id, "name": dev.name, "plant_type": dev.plant_type, "lat": dev.lat, "lon": dev.lon}


@router.get("/devices/{device_id}/latest")
def get_latest(device_id: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    row = db.query(Telemetry).filter(Telemetry.device_id == device_id).order_by(desc(Telemetry.ts)).first()
    if not row:
        raise HTTPException(status_code=404, detail="Chua co du lieu telemetry")
    return {
        "device_id": row.device_id,
        "ts": row.ts,
        "soil_raw": row.soil_raw,
        "soil_pct": row.soil_pct,
        "light_pct": row.light_pct,
        "temp": row.temp,
        "hum": row.hum,
        "water_raw": row.water_raw,
        "water_ok": row.water_ok,
        "rain": row.rain,
        "pump": row.pump,
        "mode": row.mode,
    }


@router.get("/devices/{device_id}/telemetry")
def get_telemetry(
    device_id: str,
    from_ts: int | None = Query(default=None, alias="from"),
    to_ts: int | None = Query(default=None, alias="to"),
    step: int | None = Query(default=None, ge=60),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    now = int(time.time())
    start = from_ts if from_ts is not None else now - 86400
    end = to_ts if to_ts is not None else now

    rows = (
        db.query(Telemetry)
        .filter(Telemetry.device_id == device_id, Telemetry.ts >= start, Telemetry.ts <= end)
        .order_by(Telemetry.ts.asc())
        .all()
    )

    if not step:
        return [
            {
                "ts": r.ts,
                "soil_pct": r.soil_pct,
                "light_pct": r.light_pct,
                "temp": r.temp,
                "hum": r.hum,
                "water_ok": r.water_ok,
                "rain": r.rain,
                "pump": r.pump,
                "mode": r.mode,
            }
            for r in rows
        ]

    # Gop trung binh theo khoang step giay (vd 900s = 15 phut, 3600s = 1 gio)
    buckets: dict[int, list[Telemetry]] = {}
    for r in rows:
        b_ts = (r.ts // step) * step
        buckets.setdefault(b_ts, []).append(r)

    def _avg(vals: list[float | None]) -> float | None:
        clean = [v for v in vals if v is not None]
        return round(sum(clean) / len(clean), 2) if clean else None

    result = []
    for b_ts in sorted(buckets):
        items = buckets[b_ts]
        result.append(
            {
                "ts": b_ts,
                "soil_pct": _avg([x.soil_pct for x in items]),
                "light_pct": _avg([x.light_pct for x in items]),
                "temp": _avg([x.temp for x in items]),
                "hum": _avg([x.hum for x in items]),
                "rain": any(bool(x.rain) for x in items),
                "pump": any(bool(x.pump) for x in items),
            }
        )
    return result


@router.get("/devices/{device_id}/events")
def get_events(
    device_id: str,
    limit: int = Query(default=50, ge=1, le=500),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    rows = db.query(Event).filter(Event.device_id == device_id).order_by(desc(Event.ts)).limit(limit).all()
    return [
        {"id": r.id, "device_id": r.device_id, "ts": r.ts, "type": r.type, "reason": r.reason, "data": r.data}
        for r in rows
    ]


# ---------- Commands ----------
@router.post("/devices/{device_id}/commands")
def send_command(
    device_id: str,
    body: CommandRequest,
    db: Session = Depends(get_db),
    _: str = Depends(require_jwt),
) -> dict[str, Any]:
    dev = db.query(Device).filter(Device.id == device_id).first()
    if not dev:
        raise HTTPException(status_code=404, detail="Khong tim thay thiet bi")

    now_ts = int(time.time())
    date_part = datetime.now(VN_TZ).strftime("%Y%m%d")
    cmd_id = f"c-{date_part}-{uuid.uuid4().hex[:6]}"

    params: dict[str, Any] = {}
    if body.action == "pump_on" and body.duration_s is not None:
        params["duration_s"] = body.duration_s
    elif body.action == "set_mode" and body.mode is not None:
        params["mode"] = body.mode

    cmd = Command(
        id=cmd_id,
        device_id=device_id,
        created_at=now_ts,
        action=body.action,
        params=params,
        source="web",
        status="sent",
    )
    db.add(cmd)
    db.commit()

    mqtt_service.publish_command(device_id, cmd_id, body.action, params)
    return {"id": cmd.id, "status": cmd.status}


@router.get("/commands/{cmd_id}")
def get_command(cmd_id: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    cmd = db.query(Command).filter(Command.id == cmd_id).first()
    if not cmd:
        raise HTTPException(status_code=404, detail="Khong tim thay lenh")
    return {
        "id": cmd.id,
        "device_id": cmd.device_id,
        "created_at": cmd.created_at,
        "action": cmd.action,
        "params": cmd.params,
        "source": cmd.source,
        "status": cmd.status,
        "ack_msg": cmd.ack_msg,
    }


# ---------- Config ----------
@router.get("/devices/{device_id}/config")
def get_config(device_id: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    cfg = db.query(Config).filter(Config.device_id == device_id).first()
    if not cfg:
        return {"device_id": device_id, "version": 0, "data": DEFAULT_CONFIG, "updated_at": None}
    return {"device_id": cfg.device_id, "version": cfg.version, "data": cfg.data, "updated_at": cfg.updated_at}


@router.put("/devices/{device_id}/config")
def update_config(
    device_id: str,
    body: ConfigUpdate,
    db: Session = Depends(get_db),
    _: str = Depends(require_jwt),
) -> dict[str, Any]:
    dev = db.query(Device).filter(Device.id == device_id).first()
    if not dev:
        raise HTTPException(status_code=404, detail="Khong tim thay thiet bi")

    now_ts = int(time.time())
    cfg = db.query(Config).filter(Config.device_id == device_id).first()
    if not cfg:
        merged = dict(DEFAULT_CONFIG) | body.data
        cfg = Config(device_id=device_id, version=1, data=merged, updated_at=now_ts)
        db.add(cfg)
    else:
        merged = dict(cfg.data or DEFAULT_CONFIG) | body.data
        cfg.version += 1
        cfg.data = merged
        cfg.updated_at = now_ts

    db.commit()
    db.refresh(cfg)
    mqtt_service.publish_config(device_id, cfg)
    return {"device_id": cfg.device_id, "version": cfg.version, "data": cfg.data, "updated_at": cfg.updated_at}


# ---------- Schedules ----------
@router.get("/devices/{device_id}/schedules")
def list_schedules(device_id: str, db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    rows = db.query(Schedule).filter(Schedule.device_id == device_id).all()
    return [
        {"id": s.id, "device_id": s.device_id, "time": s.time, "duration_s": s.duration_s, "days": s.days, "enabled": s.enabled}
        for s in rows
    ]


@router.post("/devices/{device_id}/schedules")
def create_schedule(
    device_id: str,
    body: ScheduleCreate,
    db: Session = Depends(get_db),
    _: str = Depends(require_jwt),
) -> dict[str, Any]:
    dev = db.query(Device).filter(Device.id == device_id).first()
    if not dev:
        raise HTTPException(status_code=404, detail="Khong tim thay thiet bi")
    sch = Schedule(device_id=device_id, time=body.time, duration_s=body.duration_s, days=body.days, enabled=body.enabled)
    db.add(sch)
    db.commit()
    db.refresh(sch)
    return {"id": sch.id, "device_id": sch.device_id, "time": sch.time, "duration_s": sch.duration_s, "days": sch.days, "enabled": sch.enabled}


@router.delete("/devices/{device_id}/schedules/{schedule_id}")
def delete_schedule(
    device_id: str,
    schedule_id: int,
    db: Session = Depends(get_db),
    _: str = Depends(require_jwt),
) -> dict[str, bool]:
    sch = db.query(Schedule).filter(Schedule.id == schedule_id, Schedule.device_id == device_id).first()
    if not sch:
        raise HTTPException(status_code=404, detail="Khong tim thay lich tuoi")
    db.delete(sch)
    db.commit()
    return {"deleted": True}


# ---------- AI & Weather ----------
@router.get("/devices/{device_id}/ai/water-plan")
def get_water_plan(device_id: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    row = (
        db.query(AIResult)
        .filter(AIResult.device_id == device_id, AIResult.kind == "water_plan")
        .order_by(desc(AIResult.ts))
        .first()
    )
    if not row:
        return {"device_id": device_id, "ts": None, "result": None}
    return {"device_id": row.device_id, "ts": row.ts, "result": row.result, "confidence": row.confidence}


@router.post("/devices/{device_id}/ai/results")
async def save_ai_result(
    device_id: str,
    body: AIResultCreate,
    db: Session = Depends(get_db),
    _: str = Depends(require_jwt_or_api_key),
) -> dict[str, Any]:
    dev = db.query(Device).filter(Device.id == device_id).first()
    if not dev:
        raise HTTPException(status_code=404, detail="Khong tim thay thiet bi")

    now_ts = body.ts or int(time.time())
    row = AIResult(device_id=device_id, ts=now_ts, kind=body.kind, result=body.result, confidence=body.confidence)
    db.add(row)

    # Neu Cloud Function phat hien bat thuong -> ghi them event va day len WebSocket
    if body.kind == "anomaly" and body.result.get("is_anomaly"):
        ev = Event(
            device_id=device_id,
            ts=now_ts,
            type="anomaly_ai",
            reason=str(body.result.get("reason", "isolation_forest")),
            data=body.result,
        )
        db.add(ev)
        await ws_manager.broadcast(
            {"type": "event", "device_id": device_id, "event": {"ts": now_ts, "type": ev.type, "reason": ev.reason, "data": ev.data}}
        )

    db.commit()
    db.refresh(row)
    return {"id": row.id, "device_id": row.device_id, "ts": row.ts, "kind": row.kind}


@router.get("/weather")
async def get_weather(device: str | None = Query(default=None), db: Session = Depends(get_db)) -> dict[str, Any]:
    lat, lon = None, None
    if device:
        dev = db.query(Device).filter(Device.id == device).first()
        if dev:
            lat, lon = dev.lat, dev.lon
    return await fetch_weather(lat, lon)
