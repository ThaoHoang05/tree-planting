#pragma once
// Nguoi dung tu nhap WiFi: ESP32 phat mang rieng, mo trang http://192.168.4.1
// Tu mo khi chua co WiFi da luu. Doi WiFi: giu nut BOOT 5 giay hoac go "wifi" tren Serial.
#include <DNSServer.h>
#include <Preferences.h>
#include <WebServer.h>
#include <WiFi.h>

static WebServer portalServer(80);
static DNSServer portalDns;
static String savedSsid, savedPass, trySsid, tryPass;
enum WifiTry { TRY_IDLE, TRY_RUNNING, TRY_OK, TRY_FAIL };
static WifiTry wifiTry = TRY_IDLE;
static unsigned long tryAt = 0, portalAt = 0;

static const char PORTAL_HTML[] PROGMEM = R"HTML(<!DOCTYPE html>
<html lang="vi"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Cài đặt WiFi</title><style>
body{font:16px system-ui,sans-serif;max-width:24rem;margin:2rem auto;padding:0 1rem;color:#1d2b20}
label{display:block;margin:1rem 0 .3rem}input{width:100%;box-sizing:border-box;padding:.7rem;font-size:16px}
button{width:100%;margin-top:1.3rem;padding:.8rem;font-size:16px;border:0;border-radius:6px;background:#22683a;color:#fff}
button:disabled{opacity:.5}</style></head><body>
<h1>Cài đặt WiFi</h1><p>Chọn WiFi 2.4 GHz cho thiết bị tưới cây.</p>
<form id="f"><label for="s">Tên WiFi</label><input id="s" name="ssid" list="n" maxlength="32" required autocomplete="off">
<datalist id="n"></datalist><label for="p">Mật khẩu</label><input id="p" name="pass" type="password" maxlength="63">
<button id="b">Kết nối</button></form><p id="m" role="status"></p><script>
const $=i=>document.getElementById(i),msg=t=>$('m').textContent=t;
async function scan(){try{const r=await(await fetch('/scan')).json();
if(!r.length)return setTimeout(scan,2000);
for(const x of r){const o=document.createElement('option');o.value=x;$('n').append(o)}}catch(e){setTimeout(scan,2000)}}
async function check(){try{const t=await(await fetch('/state')).text();
if(t==='ok')return msg('Đã kết nối. Nối điện thoại lại WiFi nhà rồi đăng nhập trang quản lý.');
if(t==='fail'){$('b').disabled=false;return msg('Không kết nối được. Kiểm tra tên, mật khẩu và băng tần 2.4 GHz.')}}catch(e){}
setTimeout(check,1500)}
$('f').onsubmit=async e=>{e.preventDefault();$('b').disabled=true;
msg('Đang kết nối... Nếu mạng của thiết bị biến mất thì đã kết nối xong.');
try{const r=await fetch('/save',{method:'POST',body:new URLSearchParams(new FormData($('f')))});
if(!r.ok){$('b').disabled=false;return msg(await r.text())}}catch(e){}check()};
scan();</script></body></html>)HTML";

static void connectWifi(const String& ssid, const String& pass) {
  WiFi.disconnect();
  WiFi.begin(ssid.c_str(), pass.length() ? pass.c_str() : nullptr);
}

static void handleScan() {
  int n = WiFi.scanComplete();
  String out = "[";
  for (int i = 0; i < n; i++) {
    String name = WiFi.SSID(i), safe;
    for (char c : name) {
      if ((uint8_t)c < 0x20) continue;
      if (c == '"' || c == '\\') safe += '\\';
      safe += c;
    }
    if (!safe.length()) continue;
    if (out.length() > 1) out += ',';
    out += '"' + safe + '"';
  }
  if (n == WIFI_SCAN_FAILED && wifiTry != TRY_RUNNING) WiFi.scanNetworks(true);
  portalServer.send(200, "application/json", out + "]");
}

static void handleSave() {
  String ssid = portalServer.arg("ssid"), pass = portalServer.arg("pass");
  if (!ssid.length() || ssid.length() > 32 ||
      (pass.length() && (pass.length() < 8 || pass.length() > 63))) {
    portalServer.send(400, "text/plain; charset=utf-8", "Tên WiFi hoặc mật khẩu không hợp lệ (mật khẩu từ 8 ký tự).");
    return;
  }
  if (wifiTry == TRY_RUNNING || wifiTry == TRY_OK) {
    portalServer.send(409, "text/plain; charset=utf-8", "Thiết bị đang kết nối, vui lòng chờ.");
    return;
  }
  trySsid = ssid;
  tryPass = pass;
  wifiTry = TRY_RUNNING;
  portalServer.send(200, "text/plain", "ok");
  WiFi.scanDelete();
  connectWifi(trySsid, tryPass);
  tryAt = millis();
}

void startPortal() {
  if (portalOn) return;
  portalOn = true;
  portalAt = millis();
  wifiTry = TRY_IDLE;
  setPump(false, "cai dat WiFi");
  if (WiFi.status() != WL_CONNECTED) WiFi.disconnect();  // ngung do mang cu de AP on dinh
  char name[20];
  snprintf(name, sizeof(name), "TuoiCay-%04X", (unsigned)((ESP.getEfuseMac() >> 32) & 0xFFFF));
  WiFi.mode(WIFI_AP_STA);
  WiFi.softAP(name, SETUP_AP_PASSWORD);
  portalDns.start(53, "*", WiFi.softAPIP());
  portalServer.begin();
  WiFi.scanNetworks(true);
  Serial.printf("=> Cai dat WiFi: noi mang %s, mat khau %s, mo http://192.168.4.1\n", name, SETUP_AP_PASSWORD);
}

static void stopPortal() {
  portalServer.stop();
  portalDns.stop();
  WiFi.scanDelete();
  WiFi.softAPdisconnect(true);
  WiFi.mode(WIFI_STA);
  portalOn = false;
  Serial.println("=> Dong trang cai dat WiFi");
}

static void startWifi() {
  pinMode(PIN_BOOT, INPUT_PULLUP);
  WiFi.persistent(false);
  WiFi.mode(WIFI_STA);
  WiFi.setAutoReconnect(true);
  portalServer.on("/", HTTP_GET, [] { portalServer.send_P(200, "text/html; charset=utf-8", PORTAL_HTML); });
  portalServer.on("/scan", HTTP_GET, handleScan);
  portalServer.on("/save", HTTP_POST, handleSave);
  portalServer.on("/state", HTTP_GET, [] {
    portalServer.send(200, "text/plain", wifiTry == TRY_OK ? "ok" : wifiTry == TRY_FAIL ? "fail" : "wait");
  });
  portalServer.onNotFound([] {
    portalServer.sendHeader("Location", "http://192.168.4.1/");
    portalServer.send(302, "text/plain", "");
  });
  Preferences p;
  if (p.begin("wifi", true)) {
    savedSsid = p.getString("ssid", "");
    savedPass = p.getString("pass", "");
    p.end();
  }
  if (savedSsid.length()) connectWifi(savedSsid, savedPass);
  else startPortal();
}

static void pollWifi() {
  static unsigned long pressedAt = 0;
  static bool handled = false;
  if (digitalRead(PIN_BOOT) == HIGH) {
    pressedAt = 0;
    handled = false;
  } else if (!pressedAt) {
    pressedAt = millis();
  } else if (!handled && millis() - pressedAt >= 5000) {
    handled = true;
    startPortal();
  }
  if (!portalOn) return;

  portalDns.processNextRequest();
  portalServer.handleClient();
  unsigned long waited = millis() - tryAt;
  if (wifiTry == TRY_RUNNING) {
    // Cho 2 giay de bo qua trang thai cua mang cu
    if (waited >= 2000 && WiFi.status() == WL_CONNECTED && WiFi.SSID() == trySsid) {
      // Chi luu sau khi ket noi thanh cong
      Preferences p;
      bool stored = p.begin("wifi", false);
      if (stored) {
        stored = p.putString("ssid", trySsid) == trySsid.length() &&
                 p.putString("pass", tryPass) == tryPass.length();
        p.end();
      }
      if (!stored) Serial.println("=> Loi luu WiFi vao flash");
      savedSsid = trySsid;
      savedPass = tryPass;
      wifiTry = TRY_OK;
      tryAt = millis();
      Serial.println("=> Da ket noi WiFi");
    } else if (waited >= 20000) {
      wifiTry = TRY_FAIL;
      portalAt = millis();
      WiFi.disconnect();
      Serial.println("=> Khong ket noi duoc WiFi");
    }
  } else if (wifiTry == TRY_OK) {
    if (waited >= 10000) stopPortal();
  } else if (savedSsid.length() && millis() - portalAt >= PORTAL_TIMEOUT_MS) {
    stopPortal();
    if (WiFi.status() != WL_CONNECTED) connectWifi(savedSsid, savedPass);
  }
}
