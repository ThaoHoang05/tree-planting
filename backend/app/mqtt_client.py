import json
import logging
import time
from typing import Any

import paho.mqtt.client as mqtt
from sqlalchemy.orm import Session

from app.config import settings
from app.db import SessionLocal
from app.models import Command, Config, Device, Event, Telemetry
from app.rules import check_simple_anomalies, validate_telemetry
from app.ws import ws_manager

logger = logging.getLogger(__name__)

DEFAULT_CONFIG: dict[str, Any] = {
    "version": 1,
    "mode": "auto",
    "soil_dry": 2620,
    "soil_wet": 960,
    "soil_on_pct": 35,
    "soil_off_pct": 60,
    "max_pump_s": 15,
    "soak_s": 60,
    "water_low_raw": 800,
    "telemetry_s": 300,
}


def _ensure_device(db: Session, device_id: str, now_ts: int) -> Device:
    device = db.query(Device).filter(Device.id == device_id).first()
    if not device:
        device = Device(id=device_id, name=device_id, online=True, last_seen=now_ts)
        db.add(device)
        db.commit()
        db.refresh(device)
    return device


class MQTTService:
    """Quan ly ket noi MQTT toi Mosquitto broker: subscribe tuoicay/+/# va publish cmd/config."""

    def __init__(self) -> None:
        self._client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="tuoicay-backend")
        if settings.mqtt_user:
            self._client.username_pw_set(settings.mqtt_user, settings.mqtt_password)
        self._client.on_connect = self._on_connect
        self._client.on_message = self._on_message
        self._client.reconnect_delay_set(min_delay=2, max_delay=30)

    def start(self) -> None:
        try:
            self._client.connect_async(settings.mqtt_host, settings.mqtt_port, keepalive=60)
            self._client.loop_start()
            logger.info("MQTT client started (%s:%s)", settings.mqtt_host, settings.mqtt_port)
        except Exception as exc:
            logger.error("Failed to start MQTT client: %s", exc)

    def stop(self) -> None:
        self._client.loop_stop()
        self._client.disconnect()

    def _on_connect(self, client: mqtt.Client, userdata: Any, flags: Any, reason_code: Any, properties: Any = None) -> None:
        logger.info("MQTT connected (rc=%s)", reason_code)
        client.subscribe("tuoicay/+/#", qos=1)

    def _on_message(self, client: mqtt.Client, userdata: Any, msg: mqtt.MQTTMessage) -> None:
        parts = msg.topic.split("/")
        if len(parts) < 3 or parts[0] != "tuoicay":
            return

        device_id = parts[1]
        subtopic = "/".join(parts[2:])
        raw_text = msg.payload.decode("utf-8", errors="replace").strip()

        db = SessionLocal()
        try:
            now_ts = int(time.time())
            if subtopic == "status":
                self._handle_status(db, device_id, raw_text, now_ts)
                return

            try:
                payload = json.loads(raw_text)
            except json.JSONDecodeError:
                logger.warning("Invalid JSON on %s: %s", msg.topic, raw_text)
                return

            if subtopic == "telemetry":
                self._handle_telemetry(db, device_id, payload, now_ts)
            elif subtopic == "event":
                self._handle_event(db, device_id, payload, now_ts)
            elif subtopic == "cmd/ack":
                self._handle_cmd_ack(db, device_id, payload)
        except Exception as exc:
            logger.exception("Error handling MQTT message on %s: %s", msg.topic, exc)
        finally:
            db.close()

    def _handle_status(self, db: Session, device_id: str, status_text: str, now_ts: int) -> None:
        device = _ensure_device(db, device_id, now_ts)
        is_online = status_text.lower() == "online"
        device.online = is_online
        device.last_seen = now_ts
        db.commit()
        ws_manager.broadcast_threadsafe(
            {"type": "status", "device_id": device_id, "online": is_online, "ts": now_ts}
        )

    def _handle_telemetry(self, db: Session, device_id: str, payload: dict[str, Any], now_ts: int) -> None:
        device = _ensure_device(db, device_id, now_ts)
        ts = int(payload.get("ts") or now_ts)
        device.online = True
        device.last_seen = now_ts

        valid, err_reason = validate_telemetry(payload)
        if not valid:
            ev = Event(device_id=device_id, ts=ts, type="invalid_telemetry", reason=err_reason, data=payload)
            db.add(ev)
            db.commit()
            ws_manager.broadcast_threadsafe(
                {"type": "event", "device_id": device_id, "event": {"ts": ts, "type": ev.type, "reason": ev.reason}}
            )
            return

        row = Telemetry(
            device_id=device_id,
            ts=ts,
            soil_raw=payload.get("soil_raw"),
            soil_pct=payload.get("soil_pct"),
            light_pct=payload.get("light_pct"),
            temp=payload.get("temp"),
            hum=payload.get("hum"),
            water_raw=payload.get("water_raw"),
            water_ok=payload.get("water_ok"),
            rain=payload.get("rain"),
            pump=payload.get("pump"),
            mode=payload.get("mode"),
        )
        db.add(row)
        db.commit()
        db.refresh(row)

        ws_manager.broadcast_threadsafe({"type": "telemetry", "device_id": device_id, "data": payload | {"ts": ts}})

        anomalies = check_simple_anomalies(db, device_id, row)
        for ev in anomalies:
            ws_manager.broadcast_threadsafe(
                {
                    "type": "event",
                    "device_id": device_id,
                    "event": {"ts": ev.ts, "type": ev.type, "reason": ev.reason, "data": ev.data},
                }
            )

    def _handle_event(self, db: Session, device_id: str, payload: dict[str, Any], now_ts: int) -> None:
        _ensure_device(db, device_id, now_ts)
        ts = int(payload.get("ts") or now_ts)
        ev = Event(
            device_id=device_id,
            ts=ts,
            type=str(payload.get("type", "unknown")),
            reason=payload.get("reason"),
            data=payload,
        )
        db.add(ev)
        db.commit()
        ws_manager.broadcast_threadsafe(
            {"type": "event", "device_id": device_id, "event": {"ts": ts, "type": ev.type, "reason": ev.reason, "data": payload}}
        )

    def _handle_cmd_ack(self, db: Session, device_id: str, payload: dict[str, Any]) -> None:
        cmd_id = payload.get("id")
        if not cmd_id:
            return
        cmd = db.query(Command).filter(Command.id == cmd_id, Command.device_id == device_id).first()
        if not cmd:
            return
        ok = bool(payload.get("ok"))
        cmd.status = "ok" if ok else "rejected"
        cmd.ack_msg = payload.get("msg")
        db.commit()
        ws_manager.broadcast_threadsafe(
            {
                "type": "cmd_ack",
                "device_id": device_id,
                "command": {"id": cmd.id, "status": cmd.status, "ack_msg": cmd.ack_msg},
            }
        )

    def publish_command(self, device_id: str, cmd_id: str, action: str, params: dict[str, Any] | None = None) -> None:
        payload: dict[str, Any] = {"id": cmd_id, "action": action}
        if params:
            payload.update(params)
        self._client.publish(f"tuoicay/{device_id}/cmd", json.dumps(payload), qos=1, retain=False)

    def publish_config(self, device_id: str, cfg: Config) -> None:
        payload = dict(cfg.data)
        payload["version"] = cfg.version
        self._client.publish(f"tuoicay/{device_id}/config", json.dumps(payload), qos=1, retain=True)


mqtt_service = MQTTService()
