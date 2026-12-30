/*
  He thong tuoi cay - Che do tuoi theo cam bien (ESP32-S3)
  --------------------------------------------------------
  Dau day:
    Do am dat v1.2 : AOUT -> GPIO4   (VCC 3V3, GND)
    Anh sang       : AO   -> GPIO5   (VCC 3V3, GND)
    DHT11          : S    -> GPIO17  (+ 3V3, - GND)
    Relay kenh 1   : IN1  -> GPIO38, VCC -> 3V3 ESP32
                     JD-VCC + GND -> 5V va GND cua HW-131 (da rut jumper)
    Bom            : 5V HW-131 -> COM, NO -> day do bom, day den bom -> GND HW-131

  Lenh go trong Serial Monitor (chon "Newline" o goc duoi):
    auto  : che do tu dong theo cam bien (mac dinh)
    on    : bat bom thu cong (tu tat sau MAX_PUMP_MS)
    off   : tat bom, chuyen sang thu cong
    status: in trang thai hien tai

  Thu vien: "DHT sensor library" + "Adafruit Unified Sensor" (Adafruit)
  Board: ESP32S3 Dev Module, Serial 115200
*/

#include <DHT.h>

// ================== CAU HINH ==================
// --- Chan ---
const int PIN_SOIL  = 4;
const int PIN_LIGHT = 5;
const int PIN_DHT   = 17;
const int PIN_RELAY = 38;

// --- Hieu chuan do am dat (do ngay 12/12/2026) ---
const int SOIL_DRY = 2620;   // ngoai khong khi
const int SOIL_WET = 960;    // nhung nuoc toi vach

// --- Nguong tuoi (chinh lai khi co dat that) ---
const int SOIL_ON_PCT  = 35;   // duoi muc nay -> bat bom
const int SOIL_OFF_PCT = 60;   // dat toi muc nay -> tat bom

// --- An toan ---
const unsigned long MAX_PUMP_MS  = 15000;   // bom chay toi da 15 giay moi lan
const unsigned long SOAK_MS      = 60000;   // nghi 60 giay sau moi lan tuoi cho nuoc ngam
const unsigned long STARTUP_DELAY_MS = 15000; // khong tu tuoi trong 15 giay dau sau khi khoi dong
const int SOIL_RAW_MIN_OK = 500;            // ngoai khoang nay = cam bien loi / long day
const int SOIL_RAW_MAX_OK = 3300;

const unsigned long READ_INTERVAL_MS = 2000;
const bool LIGHT_INVERT = true;
// ==============================================

#define DHT_TYPE DHT11
DHT dht(PIN_DHT, DHT_TYPE);

enum Mode { MODE_AUTO, MODE_MANUAL, MODE_SCHEDULE };
Mode mode = MODE_AUTO;

bool pumpOn = false;
unsigned long pumpStartedAt = 0;
unsigned long pumpStoppedAt = 0;
bool everWatered = false;
unsigned long lastRead = 0;

// Du lieu cam bien moi nhat
int soilRaw = 0, soilPct = 0, lightRaw = 0, lightPct = 0;
float temp = NAN, hum = NAN;
bool soilOk = false;
float soilOn = SOIL_ON_PCT, soilOff = SOIL_OFF_PCT;
unsigned long pumpLimit = MAX_PUMP_MS, runLimit = MAX_PUMP_MS, soak = SOAK_MS;
bool statusDirty = true;
const char* pumpReason = "startup";
int64_t lastWatered = 0;

// ---------- Relay (kich muc THAP) ----------
void setPump(bool on, const char* reason) {
  if (on == pumpOn) return;
  pumpOn = on;
  pumpReason = reason;
  statusDirty = true;
  digitalWrite(PIN_RELAY, on ? LOW : HIGH);
  if (on) {
    pumpStartedAt = millis();
    runLimit = pumpLimit;
    lastWatered = time(nullptr) > 1700000000 ? time(nullptr) : 0;
  } else {
    pumpStoppedAt = millis();
    everWatered = true;
  }
  Serial.printf(">>> BOM %s (%s)\n", on ? "BAT" : "TAT", reason);
}

// ---------- Cam bien ----------
int readAnalogAvg(int pin, int samples = 20) {
  long sum = 0;
  for (int i = 0; i < samples; i++) {
    sum += analogRead(pin);
    delay(2);
  }
  return sum / samples;
}

void readSensors() {
  soilRaw = readAnalogAvg(PIN_SOIL);
  soilOk = (soilRaw >= SOIL_RAW_MIN_OK && soilRaw <= SOIL_RAW_MAX_OK);
  soilPct = constrain(map(soilRaw, SOIL_DRY, SOIL_WET, 0, 100), 0, 100);

  lightRaw = readAnalogAvg(PIN_LIGHT);
  lightPct = map(lightRaw, 0, 4095, 0, 100);
  if (LIGHT_INVERT) lightPct = 100 - lightPct;
  lightPct = constrain(lightPct, 0, 100);

  temp = dht.readTemperature();
  hum  = dht.readHumidity();
}

// ---------- Logic tuoi ----------
void controlPump() {
  unsigned long now = millis();

  // An toan 1: bom chay qua lau -> tat (ap dung moi che do)
  if (pumpOn && now - pumpStartedAt >= runLimit) {
    setPump(false, "het thoi gian toi da");
    return;
  }

  if (!soilOk) setPump(false, "loi cam bien");
  if (mode != MODE_AUTO) return;

  // Cho 15 giay sau khi khoi dong moi cho tu dong tuoi
  // (de kip mo Serial Monitor va de USB on dinh truoc khi bom chay)
  if (now < STARTUP_DELAY_MS) return;

  // An toan 2: cam bien loi -> khong tuoi
  if (!soilOk) {
    setPump(false, "cam bien do am dat loi");
    return;
  }

  if (pumpOn) {
    if (soilPct >= soilOff) setPump(false, "dat du am");
  } else {
    bool soaking = everWatered && (now - pumpStoppedAt < soak);
    if (soilPct < soilOn && !soaking) setPump(true, "dat kho");
  }
}

// ---------- In trang thai ----------
void printStatus() {
  Serial.printf("[%s] Dat: %4d (%3d%%)%s | Anh sang: %3d%% | ",
                mode == MODE_AUTO ? "AUTO" : mode == MODE_MANUAL ? "TAY " : "LICH",
                soilRaw, soilPct, soilOk ? "" : " LOI",
                lightPct);
  if (isnan(temp) || isnan(hum)) Serial.print("DHT11: loi | ");
  else Serial.printf("%.1f C, %.0f%% | ", temp, hum);

  if (pumpOn) {
    Serial.printf("Bom: BAT (%lus)\n", (millis() - pumpStartedAt) / 1000);
  } else if (mode == MODE_AUTO && everWatered && millis() - pumpStoppedAt < soak) {
    Serial.printf("Bom: tat, cho ngam %lus\n", (soak - (millis() - pumpStoppedAt)) / 1000);
  } else {
    Serial.println("Bom: tat");
  }
}

// ---------- Lenh tu Serial ----------
void handleSerial() {
  if (!Serial.available()) return;
  String cmd = Serial.readStringUntil('\n');
  statusDirty = true;
  cmd.trim();
  cmd.toLowerCase();

  if (cmd == "auto") {
    mode = MODE_AUTO;
    Serial.println("=> Che do TU DONG theo cam bien");
  } else if (cmd == "on") {
    mode = MODE_MANUAL;
    setPump(true, "lenh thu cong");
  } else if (cmd == "off") {
    mode = MODE_MANUAL;
    setPump(false, "lenh thu cong");
  } else if (cmd == "status") {
    printStatus();
  } else if (cmd.length() > 0) {
    Serial.println("Lenh: auto | on | off | status");
  }
}

#if __has_include("secrets.h") && __has_include("mqtt_local.h")
#include "irrigation_mqtt.h"
#else
void startNetwork() { Serial.println("MQTT disabled: missing secrets.h or mqtt_local.h"); }
void pollNetwork() {}
#endif

void setup() {
  digitalWrite(PIN_RELAY, HIGH);   // dat HIGH truoc de bom khong chay luc khoi dong
  pinMode(PIN_RELAY, OUTPUT);

  Serial.begin(115200);
  delay(1000);
  analogReadResolution(12);
  analogSetAttenuation(ADC_11db);
  dht.begin();
  Serial.setTimeout(20);
  startNetwork();

  Serial.println();
  Serial.println("=== He thong tuoi cay - che do cam bien ===");
  Serial.printf("Bat bom khi dat < %d%%, tat khi >= %d%%, toi da %lus/lan, nghi %lus\n",
                SOIL_ON_PCT, SOIL_OFF_PCT, MAX_PUMP_MS / 1000, SOAK_MS / 1000);
  Serial.println("Lenh: auto | on | off | status");
}

void loop() {
  pollNetwork();
  handleSerial();

  // Kiem tra an toan thoi gian bom lien tuc, khong cho het chu ky doc cam bien
  if (pumpOn && millis() - pumpStartedAt >= runLimit) {
    setPump(false, "het thoi gian toi da");
  }

  if (millis() - lastRead >= READ_INTERVAL_MS) {
    lastRead = millis();
    readSensors();
    controlPump();
    printStatus();
  }
}