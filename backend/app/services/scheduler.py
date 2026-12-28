import logging
import time
import uuid
from datetime import datetime, timedelta, timezone

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from sqlalchemy import desc

from app.config import settings
from app.db import SessionLocal
from app.models import Command, Config, Device, Event, Schedule, Telemetry
from app.mqtt_client import mqtt_service
from app.services.weather import fetch_weather, upcoming_rain_mm
from app.ws import ws_manager

logger = logging.getLogger(__name__)
VN_TZ = timezone(timedelta(hours=7))
DAY_NAMES = ["T2", "T3", "T4", "T5", "T6", "T7", "CN"]

scheduler = AsyncIOScheduler(timezone=VN_TZ)


def _generate_cmd_id() -> str:
    date_part = datetime.now(VN_TZ).strftime("%Y%m%d")
    return f"c-{date_part}-{uuid.uuid4().hex[:6]}"


async def check_command_timeouts() -> None:
    """Danh dau timeout neu lenh qua 10 giay chua co ack tu ESP32."""
    now = int(time.time())
    cutoff = now - settings.command_timeout_sec
    db = SessionLocal()
    try:
        stale = db.query(Command).filter(Command.status == "sent", Command.created_at <= cutoff).all()
        if not stale:
            return
        for cmd in stale:
            cmd.status = "timeout"
            cmd.ack_msg = "timeout"
        db.commit()
        for cmd in stale:
            ws_manager.broadcast_threadsafe(
                {
                    "type": "cmd_ack",
                    "device_id": cmd.device_id,
                    "command": {"id": cmd.id, "status": "timeout", "ack_msg": "timeout"},
                }
            )
    finally:
        db.close()


async def check_offline_devices() -> None:
    """Danh dau offline neu thiet bi mat tin hieu qua nguong cho phep."""
    now = int(time.time())
    cutoff = now - settings.offline_threshold_sec
    db = SessionLocal()
    try:
        devices = db.query(Device).filter(Device.online.is_(True), Device.last_seen.is_not(None), Device.last_seen < cutoff).all()
        for dev in devices:
            dev.online = False
        if devices:
            db.commit()
            for dev in devices:
                ws_manager.broadcast_threadsafe({"type": "status", "device_id": dev.id, "online": False, "ts": now})
    finally:
        db.close()


async def run_schedules() -> None:
    """Kiem tra lich tuoi moi phut; hoan neu sap mua hoac dat dang am."""
    now_dt = datetime.now(VN_TZ)
    hhmm = now_dt.strftime("%H:%M")
    today_code = DAY_NAMES[now_dt.weekday()]
    now_ts = int(now_dt.timestamp())

    db = SessionLocal()
    try:
        due_schedules = db.query(Schedule).filter(Schedule.enabled.is_(True), Schedule.time == hhmm).all()
        for sch in due_schedules:
            days = [d.strip() for d in sch.days.split(",") if d.strip()]
            if days and today_code not in days:
                continue

            cfg = db.query(Config).filter(Config.device_id == sch.device_id).first()
            current_mode = (cfg.data or {}).get("mode", "auto") if cfg else "auto"
            if current_mode != "schedule":
                continue

            dev = db.query(Device).filter(Device.id == sch.device_id).first()
            latest = (
                db.query(Telemetry)
                .filter(Telemetry.device_id == sch.device_id)
                .order_by(desc(Telemetry.ts))
                .first()
            )
            soil_off = (cfg.data or {}).get("soil_off_pct", 60) if cfg else 60
            if latest and latest.soil_pct is not None and latest.soil_pct >= soil_off:
                ev = Event(device_id=sch.device_id, ts=now_ts, type="schedule_skip", reason="dat_du_am", data={"soil_pct": latest.soil_pct})
                db.add(ev)
                db.commit()
                continue

            weather = await fetch_weather(dev.lat if dev else None, dev.lon if dev else None)
            rain_mm = upcoming_rain_mm(weather, hours_ahead=3)
            if rain_mm >= 1.0:
                ev = Event(device_id=sch.device_id, ts=now_ts, type="schedule_skip", reason="sap_mua", data={"rain_mm": rain_mm})
                db.add(ev)
                db.commit()
                continue

            cmd_id = _generate_cmd_id()
            params = {"duration_s": sch.duration_s}
            cmd = Command(
                id=cmd_id,
                device_id=sch.device_id,
                created_at=now_ts,
                action="pump_on",
                params=params,
                source="schedule",
                status="sent",
            )
            db.add(cmd)
            db.commit()
            mqtt_service.publish_command(sch.device_id, cmd_id, "pump_on", params)
    finally:
        db.close()


async def refresh_weather_cache() -> None:
    """Cap nhat du bao thoi tiet moi gio cho tat ca thiet bi."""
    db = SessionLocal()
    try:
        devices = db.query(Device).all()
        if not devices:
            await fetch_weather(None, None)
            return
        for dev in devices:
            await fetch_weather(dev.lat, dev.lon)
    finally:
        db.close()


def start_scheduler() -> None:
    scheduler.add_job(check_command_timeouts, "interval", seconds=5, id="cmd_timeouts", replace_existing=True)
    scheduler.add_job(check_offline_devices, "interval", seconds=60, id="offline_check", replace_existing=True)
    scheduler.add_job(run_schedules, "cron", second=0, id="run_schedules", replace_existing=True)
    scheduler.add_job(refresh_weather_cache, "interval", hours=1, id="refresh_weather", replace_existing=True)
    scheduler.start()
    logger.info("APScheduler started")


def stop_scheduler() -> None:
    if scheduler.running:
        scheduler.shutdown(wait=False)
