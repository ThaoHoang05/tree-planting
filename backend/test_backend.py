import json
import os
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import httpx
import psycopg
import pytest
from fastapi.testclient import TestClient

from database import now
from main import Settings, create_app, operator
from models import Control


def test_history_swagger_defaults():
    uid = uuid4()
    app = create_app(Settings(_env_file=None, database_url="unused", operator_ids=[uid],
                              supabase_url="https://test.invalid", supabase_publishable_key="test"))
    app.dependency_overrides[operator] = lambda: uid
    app.state.store = Mock()
    app.state.store.history.return_value = []
    client = TestClient(app)
    path = "/api/sensors/history"
    params = app.openapi()["paths"][path]["get"]["parameters"]
    defaults = {p["name"]: p["schema"]["default"] for p in params if "default" in p["schema"]}
    assert defaults == {"start": 0, "limit": 288}
    assert client.get(path, params=defaults).status_code == 200
    app.state.store.history.assert_called_once_with(288, 0)
    assert client.get(path, params={"end": 1700000000}).status_code == 200
    app.state.store.history.assert_called_with(288, 0, 1700000000)
    assert client.get(path, params={"end": 9223372036854776000}).status_code == 422


def test_limits():
    for body in [{"auto": {"soilOnPct": 60}}, {"auto": {"maxPumpSec": 16}},
                 {"auto": {"soakSec": 59}}, {"mode": "schedule"},
                 {"schedule": {"times": ["25:00"]}}]:
        with pytest.raises(ValueError):
            Control.model_validate(body)


@pytest.fixture
def api():
    url = os.getenv("TEST_DATABASE_URL")
    if not url:
        pytest.skip("Set TEST_DATABASE_URL to an isolated PostgreSQL test database")
    with psycopg.connect(url, autocommit=True) as db:
        db.execute(Path(__file__).with_name("schema.sql").read_text(encoding="utf-8-sig"))
    uid = uuid4()
    cfg = Settings(_env_file=None, database_url=url, device_id=uuid4().hex, mqtt_host="",
                   supabase_url="https://test.invalid", supabase_publishable_key="test",
                   operator_ids=[uid])
    app = create_app(cfg)
    with TestClient(app) as client:
        app.state.http.get = Mock(return_value=httpx.Response(
            200, json={"id": str(uid)}, request=httpx.Request("GET", cfg.supabase_url)))
        client.headers["Authorization"] = "Bearer test"
        yield client, app.state


def test_auth(api):
    client, state = api
    assert client.get("/health").json() == {"database": "ok", "mqtt": False}
    assert client.get("/api/sensors/current").status_code == 404
    state.http.get.return_value = httpx.Response(401)
    assert client.get("/api/control").status_code == 401
    state.http.get.return_value = httpx.Response(200, json={"id": str(uuid4())},
                                                request=httpx.Request("GET", "https://test.invalid"))
    assert client.get("/api/control").status_code == 403
    del client.headers["Authorization"]
    assert client.get("/api/status").status_code in (401, 403)


def test_flow(api):
    client, state = api
    broker = state.broker

    def emit(topic, **body):
        msg = SimpleNamespace(topic=broker.prefix+topic, retain=False, payload=json.dumps(body).encode())
        broker.receive(None, None, msg)

    def pump(on=True):
        return client.post("/api/control/manual", json={"pump": on})

    assert pump().status_code == 503
    assert client.put("/api/control", json={"mode": "manual"}).json()["revision"] == 2
    broker.client.is_connected = Mock(return_value=True)
    broker.client.publish = Mock(return_value=SimpleNamespace(rc=0))
    assert pump().status_code == 409
    assert pump(False).status_code == 202
    ts = now()
    emit("status", lastSeen=ts, activeMode="manual", pumpOn=False,
         revision=2, lastWateredAt=0, reason="ready")
    assert client.get("/api/status").json()["online"]
    data = dict(soilPct=20, lightRaw=500, lightPct=80, soilOk=True, pumpOn=False,
                dhtOk=True, temp=30, hum=70)
    emit("telemetry", **data, updatedAt=ts-2, soilRaw=99)
    assert pump().status_code == 409
    emit("telemetry", **data, updatedAt=ts-1, soilRaw=2300, waterLevelOk=False)
    assert pump().status_code == 409
    for _ in range(2):
        emit("telemetry", **data, updatedAt=ts, soilRaw=2300)
    assert len(client.get("/api/sensors/history").json()) == 3
    assert client.get("/api/recommendation").json()["decision"] == "water"
    result = pump()
    assert result.status_code == 202
    assert broker.client.publish.call_args.kwargs["retain"] is False
    assert pump().status_code == 409
    emit("ack", commandId=result.json()["commandId"], accepted=True, updatedAt=now(), reason="ok")
    assert any(c["result"] for c in client.get("/api/commands").json())
    assert client.get("/api/status").json()["reported"]["pumpOn"] is False


def test_config_and_weather(api):
    client, state = api
    schedule = {"mode": "schedule", "schedule": {"enabled": True, "times": ["06:00", "17:00"]}}
    result = client.put("/api/control", json=schedule)
    assert result.status_code == 200 and not result.json()["queued"]
    assert client.get("/api/control").json()["config"]["schedule"]["durationSec"] == 10
    assert client.put("/api/control", json={"mode": "ai"}).status_code == 409
    assert client.post("/api/control/manual", json={"pump": True, "durationSec": 16}).status_code == 422
    assert client.get("/api/sensors/history?start=10&end=1").status_code == 422
    state.http.get.side_effect = [state.http.get.return_value, httpx.ConnectError("offline")]
    assert client.get("/api/weather?latitude=10&longitude=105").status_code == 502
