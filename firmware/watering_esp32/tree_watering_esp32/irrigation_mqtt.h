#pragma once
#include <ArduinoJson.h>
#include <mqtt_client.h>
#include "mqtt_local.h"
#include "wifi_setup.h"

#define TOPIC "irrigation/" MQTT_DEVICE "/"
struct Packet { bool config; char data[1536]; };
static QueueHandle_t packets;
static esp_mqtt_client_handle_t mqttHandle;
static volatile bool online = false;
static volatile bool reconnectPending = false;
static unsigned long lastReport = 0, lastSample = 0;
static uint32_t revision = 0;
static int64_t lastIssued = 0, lastSlot = -1;
static String previousId;
static String slots[24];
static int slotCount = 0, scheduleSec = 0;
static bool wasOnline = false;

static bool hasTopic(esp_mqtt_event_handle_t e, const char* name) {
  return e->topic && e->topic_len == strlen(name) &&
         !memcmp(e->topic, name, e->topic_len);
}

// Chi dua ban tin vao hang doi. Relay chi duoc dieu khien tu loop().
static void mqttEvent(void*, esp_event_base_t, int32_t id, void* data) {
  auto e = static_cast<esp_mqtt_event_handle_t>(data);
  if (id == MQTT_EVENT_CONNECTED) {
    esp_mqtt_client_subscribe(e->client, TOPIC "config", 1);
    esp_mqtt_client_subscribe(e->client, TOPIC "command", 1);
    reconnectPending = true;
    online = true;
  } else if (id == MQTT_EVENT_DISCONNECTED) {
    online = false;
  } else if (id == MQTT_EVENT_DATA) {
    Packet p{};
    p.config = hasTopic(e, TOPIC "config");
    if (!p.config && (!hasTopic(e, TOPIC "command") || e->retain)) return;
    if (e->data_len <= 0 || e->data_len >= sizeof(p.data) ||
        e->data_len != e->total_data_len) return;
    memcpy(p.data, e->data, e->data_len);
    xQueueSend(packets, &p, 0);
  }
}

static void startNetwork() {
  startWifi();
  packets = xQueueCreate(5, sizeof(Packet));
  if (!packets) return;
  configTime(7 * 3600, 0, "pool.ntp.org", "time.google.com");
}

static void sendJson(const char* topic, JsonDocument& doc) {
  String text;
  serializeJson(doc, text);
  esp_mqtt_client_enqueue(mqttHandle, topic, text.c_str(), text.length(), 1, 0, true);
}

static void reportStatus(time_t ts) {
  JsonDocument doc;
  doc["lastSeen"] = ts;
  doc["activeMode"] = mode == MODE_AUTO ? "auto" : mode == MODE_MANUAL ? "manual" : "schedule";
  doc["revision"] = revision;
  doc["lastWateredAt"] = lastWatered;
  doc["pumpOn"] = pumpOn;
  doc["reason"] = pumpReason;
  sendJson(TOPIC "status", doc);
  statusDirty = false;
  lastReport = millis();
}

static void telemetry(time_t ts) {
  JsonDocument doc;
  doc["updatedAt"] = ts;
  doc["soilRaw"] = soilRaw;
  doc["soilPct"] = soilPct;
  doc["soilOk"] = soilOk;
  doc["lightRaw"] = lightRaw;
  doc["lightPct"] = lightPct;
  bool ok = isfinite(temp) && isfinite(hum);
  doc["dhtOk"] = ok;
  if (ok) {
    doc["temp"] = temp;
    doc["hum"] = hum;
  }
  doc["pumpOn"] = pumpOn;
  sendJson(TOPIC "telemetry", doc);
  lastSample = millis();
}

static void applyConfig(JsonDocument& d) {
  uint32_t rev = d["revision"] | 0U;
  if (!rev || rev <= revision) return;
  auto cfg = d["config"].as<JsonObject>();
  auto a = cfg["auto"].as<JsonObject>();
  auto s = cfg["schedule"].as<JsonObject>();
  String m = cfg["mode"] | "";
  float low = a["soilOnPct"] | -1.0f, high = a["soilOffPct"] | -1.0f;
  int limit = a["maxPumpSec"] | 0, rest = a["soakSec"] | 0;
  if (low < 0 || high > 100 || low >= high || limit < 1 || limit > 15 ||
      rest < 60 || rest > 86400) return;
  if (m != "auto" && m != "manual" && m != "schedule") return;
  if (m == "schedule") {
    auto times = s["times"].as<JsonArray>();
    int duration = s["durationSec"] | 0;
    if (!s["enabled"].as<bool>() || !times.size() || times.size() > 24 ||
        duration < 1 || duration > limit) return;
    slotCount = 0;
    for (auto t : times) slots[slotCount++] = t.as<String>();
    scheduleSec = duration;
  }
  setPump(false, "doi cau hinh");
  mode = m == "auto" ? MODE_AUTO : m == "manual" ? MODE_MANUAL : MODE_SCHEDULE;
  soilOn = low;
  soilOff = high;
  pumpLimit = limit * 1000UL;
  soak = rest * 1000UL;
  revision = rev;
  configured = rev > 1;   // backend tao revision 1, nguoi dung luu lan dau thanh 2
  saveConfig();
  statusDirty = true;
}

static bool readyToPump() {
  return !pumpOn && !portalOn && configured && soilOk && waterOk && millis() >= STARTUP_DELAY_MS &&
         millis() - lastRead < 5000 && (!everWatered || millis() - pumpStoppedAt >= soak);
}

static void applyCommand(JsonDocument& d, time_t ts) {
  String key = d["commandId"] | "";
  if (key.length() != 36 || !d["pump"].is<bool>()) return;
  bool on = d["pump"];
  int duration = d["durationSec"] | 0;
  int64_t issued = d["issuedAt"] | 0LL, expires = d["expiresAt"] | 0LL;
  bool accepted = !on;
  if (!on) {
    setPump(false, "MQTT off");
    lastIssued = max(lastIssued, issued);
  } else if (key != previousId && issued > lastIssued && issued <= ts + 2 &&
             expires > ts && expires <= issued + 10 && revision &&
             d["revision"].as<uint32_t>() == revision && mode == MODE_MANUAL &&
             duration >= 1 && duration <= 15 && duration * 1000UL <= pumpLimit && readyToPump()) {
    lastIssued = issued;
    setPump(true, "MQTT on");
    runLimit = duration * 1000UL;
    accepted = true;
  }
  previousId = key;
  JsonDocument ack;
  ack["commandId"] = key;
  ack["accepted"] = accepted;
  ack["reason"] = accepted ? "ok" : "expired, duplicate, mode or safety";
  ack["updatedAt"] = ts;
  sendJson(TOPIC "ack", ack);
  statusDirty = true;
}

static void pollNetwork() {
  pollWifi();
  if (!packets) return;
  time_t ts = time(nullptr);
  bool wifi = WiFi.status() == WL_CONNECTED;
  if (wifi && ts > 1700000000 && !mqttHandle) {
    esp_mqtt_client_config_t cfg{};
    cfg.broker.address.uri = MQTT_URI;
    cfg.broker.verification.certificate = MQTT_CA;
    cfg.credentials.username = MQTT_USER;
    cfg.credentials.authentication.password = MQTT_PASSWORD;
    cfg.buffer.size = 2048;
    mqttHandle = esp_mqtt_client_init(&cfg);
    if (!mqttHandle) return;
    esp_mqtt_client_register_event(mqttHandle, MQTT_EVENT_ANY, mqttEvent, nullptr);
    esp_mqtt_client_start(mqttHandle);
  }
  if (!online || !wifi) {
    if (wasOnline) {
      setPump(false, "mat ket noi");
      mode = MODE_AUTO;
      revision = 0;
      wasOnline = false;
      xQueueReset(packets);
    }
    return;
  }
  wasOnline = true;
  if (reconnectPending) {
    reconnectPending = false;
    statusDirty = true;
    lastSample = 0;
  }
  Packet p;
  if (xQueueReceive(packets, &p, 0)) {
    JsonDocument doc;
    if (!deserializeJson(doc, p.data)) {
      if (p.config) applyConfig(doc);
      else applyCommand(doc, ts);
    }
  }
  if (mode == MODE_SCHEDULE && ts / 60 > lastSlot) {
    struct tm local;
    localtime_r(&ts, &local);
    char hhmm[6];
    strftime(hhmm, sizeof(hhmm), "%H:%M", &local);
    for (int i = 0; i < slotCount; ++i) {
      if (slots[i] == hhmm) {
        lastSlot = ts / 60;
        if (readyToPump() && soilPct < soilOff) {
          setPump(true, "hen gio");
          runLimit = scheduleSec * 1000UL;
        }
        break;
      }
    }
  }
  if (pumpOn && !lastWatered) lastWatered = ts - (millis() - pumpStartedAt) / 1000;
  if (statusDirty || millis() - lastReport >= 10000) reportStatus(ts);
  if (lastRead && (!lastSample || millis() - lastSample >= 300000)) telemetry(ts);
}
