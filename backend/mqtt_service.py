import json
import logging

import paho.mqtt.client as mqtt

from models import Ack, Reading, Status

log = logging.getLogger(__name__)


class Broker:
    def __init__(self, settings, store):
        self.store = store
        self.prefix = f"irrigation/{settings.device_id}/"
        self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
        if settings.mqtt_tls:
            self.client.tls_set()
        if settings.mqtt_user:
            self.client.username_pw_set(settings.mqtt_user, settings.mqtt_password.get_secret_value())
        self.client.on_connect = self.connected
        self.client.on_subscribe = self.subscribed
        self.client.reconnect_delay_set(min_delay=1, max_delay=30)
        self.client.on_message = self.receive
        self.settings = settings

    def start(self):
        if self.settings.mqtt_host:
            self.client.connect_async(self.settings.mqtt_host, self.settings.mqtt_port, 30)
            self.client.loop_start()

    def close(self):
        self.client.disconnect()
        self.client.loop_stop()

    def connected(self, client, userdata, flags, code, properties):
        if code.is_failure:
            log.error("MQTT connection refused: %s", code)
            return
        client.subscribe([(self.prefix + t, 1) for t in ("telemetry", "status", "ack")])

    def subscribed(self, client, userdata, mid, codes, properties):
        if any(code.is_failure for code in codes):
            log.error("MQTT subscription rejected for %s", self.prefix)
            client.disconnect()
            return
        log.info("MQTT subscriptions active for %s", self.prefix)
        self.sync()

    def sync(self):
        try:
            state = self.store.state()
            return self.send("config", {k: state[k] for k in ("revision", "config")})
        except Exception:
            log.exception("Config sync failed")
            return False

    def send(self, topic, payload):
        if not self.client.is_connected():
            return False
        info = self.client.publish(self.prefix + topic, json.dumps(payload),
                                   qos=1, retain=topic == "config")
        return info.rc == mqtt.MQTT_ERR_SUCCESS

    def receive(self, client, userdata, msg):
        if msg.retain or len(msg.payload) > 4096:
            return
        try:
            topic = msg.topic.removeprefix(self.prefix)
            model = {"telemetry": Reading, "status": Status, "ack": Ack}[topic]
            event = model.model_validate_json(msg.payload)
            self.store.ingest(topic, event)
            if topic == "status" and event.revision < self.store.state()["revision"]:
                self.sync()
        except (ValueError, KeyError):
            log.warning("Rejected MQTT payload on %s", msg.topic)
        except Exception:
            log.exception("MQTT processing failed")
