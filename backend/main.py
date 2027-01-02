from contextlib import asynccontextmanager
from pathlib import Path
from uuid import UUID

import httpx
import psycopg
from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from psycopg_pool import PoolTimeout
from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

from database import Store, now
from models import Control, Manual
from mqtt_service import Broker


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=Path(__file__).with_name(".env"),
                                      env_file_encoding="utf-8-sig", extra="ignore")
    database_url: SecretStr
    supabase_url: str = Field(pattern=r"^https://[a-zA-Z0-9.-]+/?$")
    supabase_publishable_key: str = Field(min_length=1)
    operator_ids: list[UUID] = Field(min_length=1)
    cors_origins: list[str] = []
    device_id: str = Field(default="esp32-01", pattern=r"^[a-zA-Z0-9_-]{1,64}$")
    mqtt_host: str = ""
    mqtt_port: int = 8883
    mqtt_tls: bool = True
    mqtt_user: str = ""
    mqtt_password: SecretStr = SecretStr("")


@asynccontextmanager
async def lifespan(app):
    cfg = app.state.settings
    store = app.state.store = Store(cfg)
    broker = app.state.broker = Broker(cfg, store)
    with httpx.Client(timeout=6) as http:
        app.state.http = http
        try:
            store.start()
            broker.start()
            yield
        finally:
            broker.close()
            store.pool.close()


def operator(request: Request, token: HTTPAuthorizationCredentials = Depends(HTTPBearer())):
    cfg = request.app.state.settings
    try:
        response = request.app.state.http.get(
            cfg.supabase_url.rstrip("/") + "/auth/v1/user",
            headers={"apikey": cfg.supabase_publishable_key,
                     "Authorization": "Bearer " + token.credentials})
        if response.status_code in (401, 403):
            raise HTTPException(401, "Invalid or expired token")
        response.raise_for_status()
        uid = UUID(response.json()["id"])
    except (httpx.HTTPError, KeyError, ValueError):
        raise HTTPException(503, "Authentication unavailable")
    if uid not in cfg.operator_ids:
        raise HTTPException(403, "Operator not authorized")
    return uid


def create_app(settings=None):
    cfg = settings or Settings()
    app = FastAPI(title="Tree Planting API", lifespan=lifespan)
    app.state.settings = cfg
    app.add_middleware(CORSMiddleware, allow_origins=cfg.cors_origins,
                       allow_methods=["GET", "PUT", "POST"],
                       allow_headers=["Authorization", "Content-Type"])

    @app.exception_handler(PoolTimeout)
    @app.exception_handler(psycopg.OperationalError)
    async def unavailable(request, exc):
        return JSONResponse({"detail": "Database unavailable"}, status_code=503)

    @app.get("/health")
    def health():
        app.state.store.state()
        return {"database": "ok", "mqtt": app.state.broker.client.is_connected()}

    @app.get("/api/status")
    def status(uid=Depends(operator)):
        state = app.state.store.state()
        reported = state["status"]
        return {"device": cfg.device_id, "reported": reported,
                "online": bool(reported and now() - reported["lastSeen"] <= 30),
                "mqtt": app.state.broker.client.is_connected(),
                "revision": state["revision"]}

    @app.get("/api/sensors/current")
    def current(uid=Depends(operator)):
        rows = app.state.store.history(1)
        if not rows:
            raise HTTPException(404, "No measurements yet")
        return rows[0]

    @app.get("/api/sensors/history")
    def history(start: int = Query(0, ge=0, le=2**63-1),
                end: int | None = Query(None, ge=0, le=2**63-1,
                                        description="Unix seconds. Omit for no upper bound."),
                limit: int = Query(288, ge=1, le=2000), uid=Depends(operator)):
        if end is None:
            return app.state.store.history(limit, start)
        if start > end:
            raise HTTPException(422, "start must not exceed end")
        return app.state.store.history(limit, start, end)

    @app.get("/api/control")
    def control(uid=Depends(operator)):
        state = app.state.store.state()
        return {k: state[k] for k in ("revision", "config")}

    @app.put("/api/control")
    def configure(body: Control, uid=Depends(operator)):
        if body.mode == "ai":
            raise HTTPException(409, "AI control not enabled")
        result = app.state.store.configure(body)
        return {**result, "queued": app.state.broker.sync()}

    @app.post("/api/control/manual", status_code=202)
    def manual(body: Manual, uid=Depends(operator)):
        broker = app.state.broker
        if not broker.client.is_connected():
            raise HTTPException(503, "MQTT unavailable")
        payload = app.state.store.command(body, uid)
        if not broker.send("command", payload):
            raise HTTPException(503, {"message": "Publish failed", "commandId": payload["commandId"]})
        return payload

    @app.get("/api/commands")
    def commands(limit: int = Query(20, ge=1, le=200), uid=Depends(operator)):
        return app.state.store.commands(limit)

    @app.get("/api/weather")
    def weather(latitude: float = Query(ge=-90, le=90),
                longitude: float = Query(ge=-180, le=180), uid=Depends(operator)):
        try:
            response = app.state.http.get("https://api.open-meteo.com/v1/forecast", params={
                "latitude": latitude, "longitude": longitude, "timezone": "Asia/Ho_Chi_Minh",
                "daily": "precipitation_sum,et0_fao_evapotranspiration", "forecast_days": 3})
            return response.raise_for_status().json()
        except (httpx.HTTPError, ValueError):
            raise HTTPException(502, "Weather unavailable")

    @app.get("/api/recommendation")
    def recommendation(uid=Depends(operator)):
        reading = current(uid)
        auto = control(uid)["config"]["auto"]
        alerts = []
        if now() - reading["updatedAt"] > 360:
            alerts.append("stale")
        if not reading["soilOk"]:
            alerts.append("soil_fault")
        if not reading["dhtOk"]:
            alerts.append("dht_fault")
        if reading["waterLevelOk"] is False:
            alerts.append("empty_tank")
        if reading["rain"]:
            alerts.append("rain")
        if reading["pumpOn"]:
            alerts.append("pump_running")
        dry = reading["soilPct"] < auto["soilOnPct"]
        return {"source": "thresholds", "alerts": alerts,
                "decision": "water" if dry and not alerts else "wait",
                "updatedAt": reading["updatedAt"]}

    return app
