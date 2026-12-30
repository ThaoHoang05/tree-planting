"""Loopback-only integration test with an isolated broker and an in-memory store."""
import json
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
from uuid import uuid4

import paho.mqtt.client as mqtt

from local import ROOT, executable

sys.path.insert(0, str(ROOT / "backend"))
from main import Settings
from mqtt_service import Broker
from models import Control


class Memory:
    def __init__(self):
        self.events = {}

    def state(self):
        return {"revision": 1, "config": Control(mode="manual").model_dump()}

    def ingest(self, topic, event):
        self.events[topic] = event


def wait(predicate):
    for _ in range(100):
        if predicate():
            return
        time.sleep(.05)
    raise RuntimeError("Timed out waiting for MQTT event")


def test_flow():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    with tempfile.TemporaryDirectory(dir=ROOT / "mqtt") as folder:
        path = Path(folder) / "test.conf"
        path.write_text(f"listener {port} 127.0.0.1\nallow_anonymous true\n")
        process = subprocess.Popen([executable("mosquitto"), "-c", str(path)])
        store = Memory()
        cfg = Settings(_env_file=None, database_url="unused", supabase_url="https://test.invalid",
                       supabase_publishable_key="unused", operator_ids=[uuid4()], device_id="sim",
                       mqtt_host="127.0.0.1", mqtt_port=port, mqtt_tls=False, mqtt_user="")
        api = Broker(cfg, store)
        board = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
        inbox = {}

        def receive(client, userdata, msg):
            inbox[msg.topic.split("/")[-1]] = json.loads(msg.payload)

        def emit(topic, **data):
            board.publish(api.prefix + topic, json.dumps(data), qos=1).wait_for_publish(3)

        try:
            api.start()
            wait(api.client.is_connected)
            assert process.poll() is None
            board.on_message = receive
            board.connect("127.0.0.1", port)
            board.subscribe([(api.prefix + t, 1) for t in ("config", "command")])
            board.loop_start()
            wait(lambda: "config" in inbox)
            assert inbox["config"] == store.state()
            ts = int(time.time())
            emit("telemetry", updatedAt=ts, soilRaw=2200, soilPct=25, soilOk=True,
                 lightRaw=1200, lightPct=70, temp=28.5, hum=72, dhtOk=True, pumpOn=False)
            emit("status", lastSeen=ts, activeMode="manual", pumpOn=False, revision=1,
                 lastWateredAt=0, reason="sim")
            cmd = dict(commandId=str(uuid4()), pump=False, durationSec=0,
                       revision=1, issuedAt=ts, expiresAt=ts+10)
            assert api.send("command", cmd)
            wait(lambda: "command" in inbox)
            assert inbox["command"] == cmd
            emit("ack", commandId=cmd["commandId"], accepted=True, updatedAt=ts, reason="ok")
            wait(lambda: len(store.events) == 3)
            print("PASS: config telemetry status command ack")
        finally:
            board.disconnect()
            board.loop_stop()
            api.close()
            process.terminate()
            process.wait(timeout=5)


if __name__ == "__main__":
    test_flow()
