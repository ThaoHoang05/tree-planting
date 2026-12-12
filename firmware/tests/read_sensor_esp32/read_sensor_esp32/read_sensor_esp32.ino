/*
  Doc cam bien cho he thong tuoi cay - ESP32-S3
  ------------------------------------------------
  Cam bien:
    - Do am dat dien dung v1.2  : AOUT -> GPIO4  (ADC1)
    - Anh sang (module quang tro): AO   -> GPIO5  (ADC1)
    - DHT11 (module 3 chan)      : S    -> GPIO17
  Tat ca cam bien cap nguon 3V3 cua ESP32, chung GND.

  Thu vien can cai (Arduino IDE > Library Manager):
    - "DHT sensor library" (Adafruit)
    - "Adafruit Unified Sensor"

  Board: "ESP32S3 Dev Module" (Arduino-ESP32 core 3.x)
  Neu cam vao cong USB (khong phai cong UART/COM): Tools > USB CDC On Boot > Enabled
  Serial Monitor: 115200 baud
*/

#include <DHT.h>

// ---------- Chan ket noi ----------
const int PIN_SOIL  = 4;   // ADC1 - khong dung ADC2 (GPIO11-20) vi WiFi se chiem ADC2
const int PIN_LIGHT = 5;   // ADC1
const int PIN_DHT   = 17;

#define DHT_TYPE DHT11
DHT dht(PIN_DHT, DHT_TYPE);

// ---------- Hieu chuan do am dat ----------
// B1: chay code, de cam bien ngoai khong khi -> ghi gia tri "soil raw" vao SOIL_DRY
// B2: nhung cam bien vao coc nuoc (chi toi vach ke, KHONG ngap phan mach) -> ghi vao SOIL_WET
// Cam bien dien dung: cang uot thi gia tri cang NHO
int SOIL_DRY = 2600;   // gia tri tam, thay bang so do thuc te
int SOIL_WET = 1100;   // gia tri tam, thay bang so do thuc te

// ---------- Hieu chuan anh sang ----------
// Module quang tro thuong: cang sang -> AO cang THAP. Neu cua chi nguoc lai, doi LIGHT_INVERT = false
const bool LIGHT_INVERT = true;

const unsigned long READ_INTERVAL_MS = 2000;  // DHT11 doc toi da 1 lan/giay, de 2 giay cho chac
unsigned long lastRead = 0;

// Doc ADC nhieu lan roi lay trung binh de giam nhieu
int readAnalogAvg(int pin, int samples = 20) {
  long sum = 0;
  for (int i = 0; i < samples; i++) {
    sum += analogRead(pin);
    delay(2);
  }
  return sum / samples;
}

void setup() {
  Serial.begin(115200);
  delay(1000);

  analogReadResolution(12);         // 0 - 4095
  analogSetAttenuation(ADC_11db);   // do duoc toi khoang 3.1V

  dht.begin();

  Serial.println();
  Serial.println("=== He thong tuoi cay - doc cam bien ===");
  Serial.println("soil_raw, soil_%, light_raw, light_%, temp_C, hum_%");
}

void loop() {
  if (millis() - lastRead < READ_INTERVAL_MS) return;
  lastRead = millis();

  // --- Do am dat ---
  int soilRaw = readAnalogAvg(PIN_SOIL);
  int soilPct = map(soilRaw, SOIL_DRY, SOIL_WET, 0, 100);
  soilPct = constrain(soilPct, 0, 100);

  // --- Anh sang ---
  int lightRaw = readAnalogAvg(PIN_LIGHT);
  int lightPct = map(lightRaw, 0, 4095, 0, 100);
  if (LIGHT_INVERT) lightPct = 100 - lightPct;
  lightPct = constrain(lightPct, 0, 100);

  // --- DHT11 ---
  float temp = dht.readTemperature();
  float hum  = dht.readHumidity();
  bool dhtOk = !(isnan(temp) || isnan(hum));

  // --- In ket qua ---
  Serial.printf("Dat: %4d (%3d%%) | Anh sang: %4d (%3d%%) | ",
                soilRaw, soilPct, lightRaw, lightPct);
  if (dhtOk) {
    Serial.printf("Nhiet do: %.1f C | Do am KK: %.0f%%\n", temp, hum);
  } else {
    Serial.println("DHT11: LOI DOC (kiem tra day S, nguon, GND)");
  }
}