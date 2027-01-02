import time
from uuid import uuid4

from fastapi import HTTPException
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool

from models import Control


def now():
    return int(time.time())


class Store:
    def __init__(self, settings):
        self.device = settings.device_id
        self.pool = ConnectionPool(
            settings.database_url.get_secret_value(), open=False,
            min_size=1, max_size=5, timeout=5,
            kwargs={"row_factory": dict_row, "prepare_threshold": None, "connect_timeout": 5},
        )

    def start(self):
        self.pool.open(wait=True, timeout=10)
        with self.pool.connection() as db:
            db.execute("""insert into irrigation.devices(id,config) values (%s,%s)
                          on conflict do nothing""", (self.device, Jsonb(Control().model_dump())))

    def state(self):
        with self.pool.connection() as db:
            return db.execute("select * from irrigation.devices where id=%s", (self.device,)).fetchone()

    def configure(self, control):
        with self.pool.connection() as db:
            return db.execute("""update irrigation.devices set config=%s, revision=revision+1
                                where id=%s returning revision,config""",
                              (Jsonb(control.model_dump()), self.device)).fetchone()

    def ingest(self, topic, event):
        data = event.model_dump(mode="json")
        ts = data.get("updatedAt", data.get("lastSeen"))
        if not -10 <= now() - ts <= (86400 if topic == "telemetry" else 60):
            raise ValueError("Timestamp out of range")
        with self.pool.connection() as db:
            if topic == "telemetry":
                db.execute("""insert into irrigation.readings(device,ts,data) values (%s,%s,%s)
                              on conflict do nothing""", (self.device, ts, Jsonb(data)))
            elif topic == "status":
                db.execute("""update irrigation.devices set status=%s where id=%s and
                            (status is null or (status->>'lastSeen')::bigint <= %s)""",
                           (Jsonb(data), self.device, ts))
            elif topic == "ack":
                db.execute("""update irrigation.commands set result=%s
                            where id=%s and device=%s and result is null""",
                           (Jsonb(data), event.commandId, self.device))

    def history(self, limit, start=0, end=2**63-1):
        with self.pool.connection() as db:
            rows = db.execute("""select data from irrigation.readings
                               where device=%s and ts between %s and %s order by ts desc limit %s""",
                              (self.device, start, end, limit))
            return [r["data"] for r in rows]

    def commands(self, limit):
        with self.pool.connection() as db:
            return db.execute("""select payload,result from irrigation.commands where device=%s
                                order by created desc limit %s""", (self.device, limit)).fetchall()

    def command(self, request, operator):
        with self.pool.connection() as db:
            state = db.execute("select * from irrigation.devices where id=%s for update",
                               (self.device,)).fetchone()
            ts = now()
            if request.pump:
                reading = db.execute("""select data from irrigation.readings where device=%s
                                      order by ts desc limit 1""", (self.device,)).fetchone()
                check_start(state, reading and reading["data"], request.durationSec, ts)
                db.execute("update irrigation.devices set last_start=%s where id=%s",
                           (ts, self.device))
            payload = dict(commandId=str(uuid4()), issuedAt=ts, expiresAt=ts+10,
                           revision=state["revision"], pump=request.pump,
                           durationSec=request.durationSec if request.pump else 0)
            db.execute("""insert into irrigation.commands(id,device,operator_id,payload,created)
                          values (%s,%s,%s,%s,%s)""",
                       (payload["commandId"], self.device, operator, Jsonb(payload), ts))
            return payload


def check_start(state, reading, duration, ts):
    cfg, status = state["config"], state["status"]
    limits = cfg["auto"]
    if not status or ts - status["lastSeen"] > 30:
        raise HTTPException(409, "Device offline")
    if (cfg["mode"] != "manual" or status["activeMode"] != "manual"
            or state["revision"] != status["revision"]):
        raise HTTPException(409, "Manual mode not confirmed")
    if not reading or ts - reading["updatedAt"] > 360 or not reading["soilOk"]:
        raise HTTPException(409, "Missing, stale or invalid soil data")
    if (reading["waterLevelOk"] is False or reading["rain"] or status["pumpOn"]
            or (reading["pumpOn"] and reading["updatedAt"] >= status["lastSeen"])):
        raise HTTPException(409, "Empty tank, rain or pump already running")
    if duration > limits["maxPumpSec"]:
        raise HTTPException(409, "Duration exceeds configured maximum")
    last = max(state["last_start"] or 0, status["lastWateredAt"])
    if ts - last < limits["soakSec"] + limits["maxPumpSec"]:
        raise HTTPException(409, "Pump cooldown")
