const int PIN_RELAY = 38;

void setup() {
  digitalWrite(PIN_RELAY, HIGH);  // đặt HIGH trước để relay không đóng lúc khởi động
  pinMode(PIN_RELAY, OUTPUT);
}

void loop() {
  digitalWrite(PIN_RELAY, LOW);   // bật bơm
  delay(3000);
  digitalWrite(PIN_RELAY, HIGH);  // tắt bơm
  delay(5000);
}