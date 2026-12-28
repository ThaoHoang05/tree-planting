from typing import Any
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.models import Event, Telemetry


def validate_telemetry(payload: dict[str, Any]) -> tuple[bool, str | None]:
    """Loai ban ghi co gia tri vo ly (do am ngoai 0-100%, nhiet do ngoai -10..60C)."""
    for field in ("soil_pct", "light_pct", "hum"):
        val = payload.get(field)
        if val is not None and not (0 <= float(val) <= 100):
            return False, f"{field}_out_of_range:{val}"

    temp = payload.get("temp")
    if temp is not None and not (-10 <= float(temp) <= 60):
        return False, f"temp_out_of_range:{temp}"

    return True, None


def check_simple_anomalies(db: Session, device_id: str, current: Telemetry) -> list[Event]:
    """Kiem tra luat bat thuong don gian ngay khi nhan ban ghi telemetry moi."""
    created_events: list[Event] = []

    if current.water_ok is False:
        ev = Event(
            device_id=device_id,
            ts=current.ts,
            type="water_low",
            reason="het_nuoc",
            data={"water_raw": current.water_raw},
        )
        db.add(ev)
        created_events.append(ev)

    prev = (
        db.query(Telemetry)
        .filter(Telemetry.device_id == device_id, Telemetry.id < current.id)
        .order_by(desc(Telemetry.ts))
        .first()
    )
    if (
        prev
        and prev.pump is True
        and current.soil_pct is not None
        and prev.soil_pct is not None
        and current.soil_pct <= prev.soil_pct
    ):
        ev = Event(
            device_id=device_id,
            ts=current.ts,
            type="anomaly_rule",
            reason="pump_no_soil_increase",
            data={"prev_soil_pct": prev.soil_pct, "curr_soil_pct": current.soil_pct},
        )
        db.add(ev)
        created_events.append(ev)

    if created_events:
        db.commit()
    return created_events
