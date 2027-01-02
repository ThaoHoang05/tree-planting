/*
  He thong tuoi cay - ESP32-S3 (theo board han 7x9 cm)
  ----------------------------------------------------
  Dau day tren board:
    Do am dat v1.2   : S -> GPIO4   (+ 3V3, - GND)
    Anh sang         : S -> GPIO5   (+ 3V3, - GND)
    Mua              : S -> GPIO6   (+ 3V3, - GND)   [chan DO cua module mua]
    Muc nuoc HW-038  : S -> GPIO7   (+ 3V3, - GND)
    DHT11            : S -> GPIO17  (+ 3V3, - GND)
    Relay            : IN1 -> GPIO18 (bom), IN2 -> GPIO8 (du phong), VCC -> 3V3
                       JD-VCC + GND -> header "Vao 5V" (HW-131), jumper relay da rut
    Bom              : cau dau COM/NO + cau dau Bom, diode 1N4007, tu 1000uF
  Phan 5V bom va GND bom tach rieng khoi ESP32.

  Lenh go trong Serial Monitor (chon "Newline" o goc duoi):
    auto  : tu dong theo cam bien (mac dinh)
    on    : bat bom thu cong (tu tat sau MAX_PUMP_MS)
    off   : tat bom, chuyen sang thu cong
    status: in trang thai hien tai
    wifi  : mo trang cai dat WiFi (hoac giu nut BOOT 5 giay)

  Lan dau: nguoi dung nhap WiFi qua mang TuoiCay-XXXX, roi luu cau hinh tren web.
  Chua luu cau hinh thi khong tu tuoi.

  Thu vien: "DHT sensor library" + "Adafruit Unified Sensor" (Adafruit)
  Board: ESP32S3 Dev Module, cong COM/UART, USB CDC On Boot = Disabled, Serial 115200
*/

#include <DHT.h>
#include <Preferences.h>

// ================== CAU HINH ==================
// --- Chan (khop voi board han) ---
const int PIN_SOIL   = 4;
const int PIN_LIGHT  = 5;
const int PIN_RAIN   = 6;
const int PIN_WATER  = 7;
const int PIN_DHT    = 17;
const int PIN_RELAY1 = 18;   // bom
const int PIN_RELAY2 = 8;    // du phong (van / bom thu 2)

const int PIN_BOOT   = 0;    // nut BOOT co san tren board, chi doc khi dang chay

// --- Trang cai dat WiFi ---
const char* const SETUP_AP_PASSWORD = "tuoicay123";   // mat khau mang TuoiCay-XXXX, it nhat 8 ky tu
const unsigned long PORTAL_TIMEOUT_MS = 600000;       // tu dong sau 10 phut neu da co WiFi cu

// --- Bat / tat cam bien chua lap ---
const bool USE_RAIN  = false;  // doi thanh true khi da cam cam bien mua
const bool USE_WATER = true;   // HW-038 da co

// --- Hieu chuan do am dat (do ngay 12/12/2026) ---
const int SOIL_DRY = 2620;   // ngoai khong khi
const int SOIL_WET = 960;    // nhung nuoc toi vach

// --- Nguong tuoi (chinh lai khi co dat that) ---
const int SOIL_ON_PCT  = 35;   // duoi muc nay -> bat bom
const int SOIL_OFF_PCT = 60;   // dat toi muc nay -> tat bom

// --- Muc nuoc HW-038 (hieu chuan: ghi so khi ngap ~1 cm vach) ---
const int WATER_LOW_RAW = 800;   // duoi muc nay = bon sap het -> chan bom (so tam)
const int WATER_HYST    = 200;   // phai len WATER_LOW_RAW + 200 moi cho bom lai

// --- Cam bien mua: chan DO xuong LOW khi uot (loai module thuong gap) ---
const bool RAIN_ACTIVE_LOW = true;

// --- An toan ---
const unsigned long MAX_PUMP_MS      = 15000;  // bom chay toi da 15 giay moi lan
const unsigned long SOAK_MS          = 60000;  // nghi 60 giay sau moi lan tuoi cho nuoc ngam
const unsigned long STARTUP_DELAY_MS = 15000;  // khong tu tuoi trong 15 giay dau
const int SOIL_RAW_MIN_OK = 500;               // ngoai khoang nay = cam bien loi / long day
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
int soilRaw = 0, soilPct = 0, lightRaw = 0, lightPct = 0, waterRaw = 0;
float temp = NAN, hum = NAN;
bool soilOk = false;
bool waterOk = true;
bool raining = false;
float soilOn = SOIL_ON_PCT, soilOff = SOIL_OFF_PCT;
unsigned long pumpLimit = MAX_PUMP_MS, runLimit = MAX_PUMP_MS, soak = SOAK_MS;
bool statusDirty = true;
const char* pumpReason = "startup";
int64_t lastWatered = 0;
bool configured = false;   // nguoi dung da luu cau hinh lan dau chua
bool portalOn = false;     // dang mo trang cai dat WiFi -> chan bom

// ---------- Cau hinh nguoi dung, giu qua khoi dong lai ----------
struct SavedConfig { uint32_t version; float on, off; uint32_t limit, soak, configured; };

void loadConfig() {
  Preferences p;
  SavedConfig c{};
  if (!p.begin("tuoi", true)) return;
  size_t n = p.getBytes("cfg", &c, sizeof(c));
  p.end();
  if (n != sizeof(c) || c.version != 1 || !c.configured) return;
  if (!(c.on >= 0 && c.on < c.off && c.off <= 100) || c.limit < 1000 || c.limit > MAX_PUMP_MS ||
      c.soak < SOAK_MS || c.soak > 86400000UL) return;
  soilOn = c.on;
  soilOff = c.off;
  pumpLimit = runLimit = c.limit;
  soak = c.soak;
  configured = true;
}

void saveConfig() {
  SavedConfig c{1, soilOn, soilOff, (uint32_t)pumpLimit, (uint32_t)soak, configured}, old{};
  Preferences p;
  if (!p.begin("tuoi", false)) return;
  // Chi ghi khi co thay doi de do mon flash
  if (p.getBytes("cfg", &old, sizeof(old)) != sizeof(old) || memcmp(&c, &old, sizeof(c)))
    p.putBytes("cfg", &c, sizeof(c));
  p.end();
}

// ---------- Relay (kich muc THAP) ----------
void setPump(bool on, const char* reason) {
  if (on == pumpOn) return;
  pumpOn = on;
  pumpReason = reason;
  statusDirty = true;
  digitalWrite(PIN_RELAY1, on ? LOW : HIGH);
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
  // Do am dat
  soilRaw = readAnalogAvg(PIN_SOIL);
  soilOk = (soilRaw >= SOIL_RAW_MIN_OK && soilRaw <= SOIL_RAW_MAX_OK);
  soilPct = constrain(map(soilRaw, SOIL_DRY, SOIL_WET, 0, 100), 0, 100);

  // Anh sang
  lightRaw = readAnalogAvg(PIN_LIGHT);
  lightPct = map(lightRaw, 0, 4095, 0, 100);
  if (LIGHT_INVERT) lightPct = 100 - lightPct;
  lightPct = constrain(lightPct, 0, 100);

  // DHT11
  temp = dht.readTemperature();
  hum  = dht.readHumidity();

  // Muc nuoc (co tre de khong bat tat lien tuc quanh nguong)
  if (USE_WATER) {
    waterRaw = readAnalogAvg(PIN_WATER, 10);
    if (waterOk && waterRaw < WATER_LOW_RAW) waterOk = false;
    else if (!waterOk && waterRaw >= WATER_LOW_RAW + WATER_HYST) waterOk = true;
  } else {
    waterOk = true;
  }

  // Mua
  if (USE_RAIN) {
    int v = digitalRead(PIN_RAIN);
    raining = RAIN_ACTIVE_LOW ? (v == LOW) : (v == HIGH);
  } else {
    raining = false;
  }
}

// ---------- Logic tuoi ----------
void controlPump() {
  unsigned long now = millis();

  // An toan 1: bom chay qua lau -> tat (moi che do)
  if (pumpOn && now - pumpStartedAt >= runLimit) {
    setPump(false, "het thoi gian toi da");
    return;
  }

  // An toan 2: het nuoc -> chan bom (moi che do)
  if (!waterOk) {
    setPump(false, "bon het nuoc");
    return;
  }

  // Dang cai dat WiFi -> chan bom (moi che do)
  if (portalOn) {
    setPump(false, "cai dat WiFi");
    return;
  }

  if (!soilOk) setPump(false, "loi cam bien");
  if (mode != MODE_AUTO) return;

  // Nguoi dung chua luu cau hinh lan dau -> khong tu tuoi
  if (!configured) {
    setPump(false, "chua thiet lap");
    return;
  }

  // Cho sau khoi dong de USB / Serial on dinh truoc khi bom chay
  if (now < STARTUP_DELAY_MS) return;

  // An toan 3: cam bien dat loi -> khong tuoi
  if (!soilOk) {
    setPump(false, "cam bien do am dat loi");
    return;
  }

  if (pumpOn) {
    if (soilPct >= soilOff) setPump(false, "dat du am");
  } else {
    bool soaking = everWatered && (now - pumpStoppedAt < soak);
    if (soilPct < soilOn && !soaking && !raining) setPump(true, "dat kho");
  }
}

// ---------- In trang thai ----------
void printStatus() {
  Serial.printf("[%s] Dat: %4d (%3d%%)%s | Sang: %3d%% | ",
                mode == MODE_AUTO ? "AUTO" : mode == MODE_MANUAL ? "TAY " : "LICH",
                soilRaw, soilPct, soilOk ? "" : " LOI", lightPct);
  if (USE_WATER) Serial.printf("Nuoc: %4d %s | ", waterRaw, waterOk ? "OK" : "HET");
  if (USE_RAIN)  Serial.printf("Mua: %s | ", raining ? "CO" : "khong");
  if (isnan(temp) || isnan(hum)) Serial.print("DHT11: loi | ");
  else Serial.printf("%.1f C, %.0f%% | ", temp, hum);

  if (!configured) Serial.print("CHUA THIET LAP | ");

  if (pumpOn) {
    Serial.printf("Bom: BAT (%lus)\n", (millis() - pumpStartedAt) / 1000);
  } else if (mode == MODE_AUTO && everWatered && millis() - pumpStoppedAt < soak) {
    Serial.printf("Bom: tat, cho ngam %lus\n", (soak - (millis() - pumpStoppedAt)) / 1000);
  } else {
    Serial.println("Bom: tat");
  }
}

void startPortal();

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
    if (!waterOk) Serial.println("=> Khong bat duoc: bon het nuoc");
    else if (portalOn) Serial.println("=> Khong bat duoc: dang cai dat WiFi");
    else setPump(true, "lenh thu cong");
  } else if (cmd == "off") {
    mode = MODE_MANUAL;
    setPump(false, "lenh thu cong");
  } else if (cmd == "status") {
    printStatus();
  } else if (cmd == "wifi") {
    startPortal();
  } else if (cmd.length() > 0) {
    Serial.println("Lenh: auto | on | off | status | wifi");
  }
}

#if __has_include("mqtt_local.h")
#include "wifi_setup.h"
#include "irrigation_mqtt.h"
#else
// Ban thu khong mang: khong co cho thiet lap nen dung nguong mac dinh
void startPortal() { Serial.println("Ban nay khong co WiFi: thieu mqtt_local.h"); }
void startNetwork() {
  configured = true;
  Serial.println("MQTT disabled: missing mqtt_local.h");
}
void pollNetwork() {}
#endif

void setup() {
  // Dat HIGH truoc khi bat OUTPUT de relay khong dong luc khoi dong
  digitalWrite(PIN_RELAY1, HIGH);
  pinMode(PIN_RELAY1, OUTPUT);
  digitalWrite(PIN_RELAY2, HIGH);
  pinMode(PIN_RELAY2, OUTPUT);

  pinMode(PIN_RAIN, INPUT_PULLUP);

  Serial.begin(115200);
  delay(1000);
  analogReadResolution(12);
  analogSetAttenuation(ADC_11db);
  dht.begin();
  Serial.setTimeout(20);
  loadConfig();
  startNetwork();

  Serial.println();
  Serial.println("=== He thong tuoi cay - board han ===");
  Serial.printf("Bat bom khi dat < %.0f%%, tat khi >= %.0f%%, toi da %lus/lan, nghi %lus\n",
                soilOn, soilOff, pumpLimit / 1000, soak / 1000);
  Serial.printf("Muc nuoc: %s | Mua: %s\n", USE_WATER ? "bat" : "tat", USE_RAIN ? "bat" : "tat");
  Serial.println("Lenh: auto | on | off | status | wifi");
}

void loop() {
  pollNetwork();
  handleSerial();

  // Kiem tra thoi gian bom lien tuc, khong cho het chu ky doc cam bien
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