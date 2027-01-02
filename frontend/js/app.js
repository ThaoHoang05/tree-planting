// Logic giao diện chính cho GreenFlow Dashboard.
(function () {
  const api = window.GreenFlowAPI;
  const cfgStore = window.GreenFlowConfig;

  const $ = (id) => document.getElementById(id);

  // State
  const state = {
    pollTimer: null,
    control: null, // { revision, config }
    status: null,
    reading: null,
    history: [],
    commands: [],
    recommendation: null,
    chartKind: "soil",
    historyLimit: 48,
    selectedUiMode: "auto",
    loading: false,
    autoFormDirty: false,
  };

  let chart = null;

  // ---------- Tiện ích hiển thị ----------
  const ALERT_LABELS = {
    stale: { text: "Số đo cũ", cls: "badge-warn" },
    soil_fault: { text: "Lỗi cảm biến đất", cls: "badge-error" },
    dht_fault: { text: "Lỗi DHT11", cls: "badge-error" },
    empty_tank: { text: "Cạn nước", cls: "badge-error" },
    rain: { text: "Đang mưa", cls: "badge-blue" },
    pump_running: { text: "Bơm đang chạy", cls: "badge-ok" },
  };

  function relativeTime(unixSec) {
    if (!unixSec) return "—";
    const diff = Math.floor(Date.now() / 1000) - unixSec;
    if (diff < 10) return "vừa xong";
    if (diff < 60) return `${diff} giây trước`;
    if (diff < 3600) return `${Math.floor(diff / 60)} phút trước`;
    if (diff < 86400) return `${Math.floor(diff / 3600)} giờ trước`;
    return `${Math.floor(diff / 86400)} ngày trước`;
  }

  function formatTimestamp(unixSec) {
    if (!unixSec) return "Chưa có";
    const d = new Date(unixSec * 1000);
    return d.toLocaleString("vi-VN", {
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit",
      day: "2-digit",
      month: "2-digit",
      hour12: false,
    });
  }

  function formatShortClock(unixSec) {
    if (!unixSec) return "—";
    const d = new Date(unixSec * 1000);
    return d.toLocaleTimeString("vi-VN", {
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit",
      hour12: false,
    });
  }

  function escapeHtml(str) {
    return String(str ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function toast(message, type = "success") {
    const el = document.createElement("div");
    el.className = `toast ${type === "error" ? "toast-error" : type === "warn" ? "toast-warn" : ""}`;
    el.textContent = message;
    $("toast-container").appendChild(el);
    setTimeout(() => {
      el.remove();
    }, 3800);
  }

  function showGlobalBanner(msg) {
    const el = $("global-banner");
    if (!msg) {
      el.classList.add("hidden");
      el.textContent = "";
    } else {
      el.textContent = msg;
      el.classList.remove("hidden");
    }
  }

  function lightLabel(pct) {
    if (pct === null || pct === undefined) return "—";
    if (pct < 20) return "Tối / Râm";
    if (pct < 45) return "Dịu nhẹ";
    if (pct < 75) return "Vừa phải";
    return "Nắng gắt";
  }

  // Biểu tượng thời tiết WMO
  function weatherInfo(code) {
    const sunSvg = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M6.34 17.66l-1.41 1.41M19.07 4.93l-1.41 1.41"/></svg>`;
    const cloudSvg = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M17.5 19H9a7 7 0 1 1 6.71-9h1.79a4.5 4.5 0 1 1 0 9Z"/></svg>`;
    const rainSvg = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M4 14.899A7 7 0 1 1 15.71 8h1.79a4.5 4.5 0 0 1 2.5 8.242"/><path d="M16 14v6M8 14v6M12 16v6"/></svg>`;
    const stormSvg = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M6 16.326A7 7 0 1 1 15.71 8h1.79a4.5 4.5 0 0 1 .5 8.973"/><path d="m13 12-3 5h4l-3 5"/></svg>`;

    if (code === 0) return { label: "Trời quang", icon: sunSvg };
    if (code === 1 || code === 2) return { label: "Ít mây", icon: sunSvg };
    if (code === 3 || code === 45 || code === 48) return { label: "Nhiều mây", icon: cloudSvg };
    if ((code >= 51 && code <= 67) || (code >= 80 && code <= 82)) return { label: "Có mưa", icon: rainSvg };
    if (code >= 95) return { label: "Dông bão", icon: stormSvg };
    return { label: "Có mây", icon: cloudSvg };
  }

  function formatDayName(dateStr, idx) {
    if (idx === 0) return "Hôm nay";
    if (idx === 1) return "Ngày mai";
    const d = new Date(dateStr + "T00:00:00");
    return d.toLocaleDateString("vi-VN", { weekday: "short", day: "2-digit", month: "2-digit" });
  }

  // ---------- Render ----------
  function renderStatus() {
    const s = state.status;
    if (!s) return;

    $("device-id-label").textContent = s.device || "esp32-01";
    const espDot = $("esp-status-dot");
    const espText = $("esp-status-text");
    espDot.className = "dot " + (s.online ? "dot-online" : "dot-offline");
    espText.textContent = s.online ? "ESP32 Online" : "ESP32 Offline";

    const mqttDot = $("mqtt-status-dot");
    const mqttText = $("mqtt-status-text");
    mqttDot.className = "dot " + (s.mqtt ? "dot-online" : "dot-warn");
    mqttText.textContent = s.mqtt ? "MQTT đã nối" : "MQTT mất kết nối";

    const reported = s.reported;
    const pumpOn = Boolean(reported ? reported.pumpOn : state.reading && state.reading.pumpOn);
    const pill = $("pump-pill");
    pill.className = "pump-pill " + (pumpOn ? "pump-on" : "pump-off");
    $("pump-pill-text").textContent = pumpOn ? "Bơm đang chạy" : "Bơm đang tắt";

    $("last-watered-label").textContent =
      reported && reported.lastWateredAt ? formatTimestamp(reported.lastWateredAt) : "Chưa ghi nhận";
    $("device-reason-label").textContent = (reported && reported.reason) || "—";

    const desiredRev = state.control ? state.control.revision : s.revision;
    const reportedRev = reported ? reported.revision : null;
    if (reportedRev === null || reportedRev === undefined) {
      $("sync-status-text").textContent = `Cấu hình #${desiredRev} · Chưa có phản hồi từ ESP32`;
    } else if (reportedRev === desiredRev) {
      $("sync-status-text").textContent = `Đã đồng bộ cấu hình #${desiredRev} (${reported.activeMode === "manual" ? "Thủ công" : reported.activeMode === "auto" ? "Tự động" : reported.activeMode})`;
    } else {
      $("sync-status-text").textContent = `Đang chờ ESP32 xác nhận #${desiredRev} (hiện tại #${reportedRev})`;
    }
  }

  function renderSensors() {
    const r = state.reading;
    const autoCfg = state.control && state.control.config ? state.control.config.auto : { soilOnPct: 35, soilOffPct: 60 };

    if (!r) {
      $("val-temp").textContent = "—";
      $("val-hum").textContent = "—%";
      $("val-soil").textContent = "—";
      $("val-light").textContent = "—";
      $("last-updated-label").textContent = "Đo gần nhất: Chưa có dữ liệu";
      return;
    }

    $("last-updated-label").textContent = `Đo gần nhất: ${formatShortClock(r.updatedAt)} (${relativeTime(r.updatedAt)})`;

    // DHT11
    if (r.dhtOk && r.temp !== null && r.temp !== undefined) {
      $("val-temp").textContent = Number(r.temp).toFixed(1);
      $("val-hum").textContent = r.hum !== null && r.hum !== undefined ? `${Math.round(r.hum)}%` : "—%";
      $("badge-dht").className = "badge badge-ok";
      $("badge-dht").textContent = "DHT11 ổn định";
    } else {
      $("val-temp").textContent = "—";
      $("val-hum").textContent = "—%";
      $("badge-dht").className = "badge badge-error";
      $("badge-dht").textContent = "Lỗi DHT11";
    }

    // Soil
    const soilPct = Number(r.soilPct);
    $("val-soil").textContent = Number.isFinite(soilPct) ? Math.round(soilPct) : "—";
    $("val-soil-raw").textContent = `Raw: ${r.soilRaw ?? "—"}`;
    const soilFill = $("soil-gauge-fill");
    soilFill.style.width = `${Math.max(0, Math.min(100, soilPct || 0))}%`;
    soilFill.classList.toggle("low", r.soilOk && soilPct < autoCfg.soilOnPct);
    $("soil-marker-on").style.left = `${autoCfg.soilOnPct}%`;
    $("soil-marker-on").title = `Ngưỡng bật bơm: ${autoCfg.soilOnPct}%`;
    $("soil-marker-off").style.left = `${autoCfg.soilOffPct}%`;
    $("soil-marker-off").title = `Ngưỡng tắt bơm: ${autoCfg.soilOffPct}%`;

    const soilBadge = $("badge-soil");
    if (!r.soilOk) {
      soilBadge.className = "badge badge-error";
      soilBadge.textContent = "Lỗi cảm biến";
    } else if (soilPct < autoCfg.soilOnPct) {
      soilBadge.className = "badge badge-warn";
      soilBadge.textContent = "Đất khô";
    } else if (soilPct >= autoCfg.soilOffPct) {
      soilBadge.className = "badge badge-ok";
      soilBadge.textContent = "Đủ ẩm";
    } else {
      soilBadge.className = "badge badge-ok";
      soilBadge.textContent = "Ổn định";
    }

    // Light
    const lightPct = Number(r.lightPct);
    $("val-light").textContent = Number.isFinite(lightPct) ? Math.round(lightPct) : "—";
    $("light-gauge-fill").style.width = `${Math.max(0, Math.min(100, lightPct || 0))}%`;
    $("val-light-raw").textContent = `Raw: ${r.lightRaw ?? "—"}`;
    $("badge-light").className = "badge badge-neutral";
    $("badge-light").textContent = lightLabel(lightPct);

    // Water tank level
    const tankVisual = $("tank-visual");
    const waterStatus = $("val-water-status");
    const waterNote = $("val-water-note");
    tankVisual.className = "tank-visual";
    if (r.waterLevelOk === true) {
      tankVisual.classList.add("tank-ok");
      waterStatus.textContent = "Đủ nước";
      waterStatus.style.color = "var(--green-700)";
      waterNote.textContent = "Sẵn sàng tưới";
    } else if (r.waterLevelOk === false) {
      tankVisual.classList.add("tank-empty");
      waterStatus.textContent = "Cạn nước";
      waterStatus.style.color = "var(--red-text)";
      waterNote.textContent = "Đã khóa bơm an toàn";
    } else {
      tankVisual.classList.add("tank-unknown");
      waterStatus.textContent = "Chưa lắp";
      waterStatus.style.color = "var(--text-secondary)";
      waterNote.textContent = "Chưa có cảm biến mức nước";
    }

    // Rain sensor
    if (r.rain === true) {
      $("val-rain").textContent = "Đang mưa";
      $("val-rain").style.color = "var(--blue-600)";
    } else if (r.rain === false) {
      $("val-rain").textContent = "Khô ráo";
      $("val-rain").style.color = "var(--text)";
    } else {
      $("val-rain").textContent = "Chưa lắp";
      $("val-rain").style.color = "var(--text-muted)";
    }
  }

  function renderRecommendation() {
    const rec = state.recommendation;
    const icon = $("rec-icon");
    const tags = $("alert-tags");
    icon.className = "rec-icon";

    if (!rec) {
      $("rec-title").textContent = "Chưa có khuyến nghị tưới";
      $("rec-desc").textContent = "Cần ít nhất một bản ghi cảm biến hợp lệ từ ESP32.";
      tags.innerHTML = "";
      return;
    }

    if (rec.decision === "water") {
      icon.classList.add("rec-warn");
      $("rec-title").textContent = "Khuyến nghị: Nên tưới nước";
      $("rec-desc").textContent = "Độ ẩm đất đang thấp hơn ngưỡng bật bơm và chưa có cảnh báo chặn tưới.";
    } else if (rec.alerts && rec.alerts.includes("rain")) {
      icon.classList.add("rec-blue");
      $("rec-title").textContent = "Khuyến nghị: Tạm dừng (đang mưa)";
      $("rec-desc").textContent = "Phát hiện mưa, chưa cần bật bơm lúc này.";
    } else if (rec.alerts && rec.alerts.includes("empty_tank")) {
      icon.classList.add("rec-warn");
      $("rec-title").textContent = "Cảnh báo: Bình tưới cạn nước";
      $("rec-desc").textContent = "Hãy châm thêm nước trước khi tiếp tục tưới.";
    } else {
      $("rec-title").textContent = "Khuyến nghị: Chưa cần tưới";
      $("rec-desc").textContent = "Đất đang trong ngưỡng an toàn hoặc hệ thống đang chờ điều kiện phù hợp.";
    }

    tags.innerHTML = (rec.alerts || [])
      .map((a) => {
        const info = ALERT_LABELS[a] || { text: a, cls: "badge-neutral" };
        return `<span class="badge ${info.cls}">${info.text}</span>`;
      })
      .join("");
  }

  function setModeUi(mode) {
    state.selectedUiMode = mode === "manual" ? "manual" : "auto";
    const isAuto = state.selectedUiMode === "auto";

    $("mode-auto-btn").classList.toggle("active", isAuto);
    $("mode-auto-btn").setAttribute("aria-selected", String(isAuto));
    $("mode-manual-btn").classList.toggle("active", !isAuto);
    $("mode-manual-btn").setAttribute("aria-selected", String(!isAuto));

    $("panel-auto").classList.toggle("hidden", !isAuto);
    $("panel-manual").classList.toggle("hidden", isAuto);
    renderManualGuard();
  }

  function renderControl() {
    const c = state.control;
    if (!c || !c.config) return;
    const cfg = c.config;

    setModeUi(cfg.mode === "manual" ? "manual" : "auto");

    if (!state.autoFormDirty) {
      $("cfg-soil-on").value = cfg.auto.soilOnPct;
      $("cfg-soil-off").value = cfg.auto.soilOffPct;
      $("cfg-max-pump").value = cfg.auto.maxPumpSec;
      $("cfg-soak").value = cfg.auto.soakSec;
    }

    const maxDur = Number(cfg.auto.maxPumpSec || 15);
    const range = $("manual-duration-range");
    range.max = String(maxDur);
    if (Number(range.value) > maxDur) {
      range.value = String(maxDur);
    }
    $("manual-duration-val").textContent = `${range.value} giây`;

    renderManualGuard();
  }

  function renderManualGuard() {
    const warn = $("manual-warning");
    const onBtn = $("pump-on-btn");
    const offBtn = $("pump-off-btn");
    const s = state.status;
    const c = state.control;

    if (!s || !c) {
      warn.classList.add("hidden");
      return;
    }

    const reasons = [];
    if (!s.mqtt) reasons.push("MQTT Broker đang mất kết nối.");
    if (!s.online) reasons.push("Thiết bị ESP32 đang ngoại tuyến.");
    if (c.config.mode !== "manual") {
      reasons.push("Chưa chuyển sang chế độ Thủ công.");
    } else if (!s.reported || s.reported.activeMode !== "manual" || s.reported.revision !== c.revision) {
      reasons.push("Đang chờ ESP32 xác nhận chế độ Thủ công.");
    }
    if (state.reading) {
      if (!state.reading.soilOk) reasons.push("Cảm biến độ ẩm đất lỗi.");
      if (state.reading.waterLevelOk === false) reasons.push("Bình tưới đang cạn nước.");
      if (state.reading.rain === true) reasons.push("Đang có mưa.");
    }

    if (reasons.length) {
      warn.textContent = reasons.join(" ");
      warn.classList.remove("hidden");
    } else {
      warn.classList.add("hidden");
    }

    onBtn.disabled = !s.mqtt || c.config.mode !== "manual";
    offBtn.disabled = !s.mqtt;
  }

  function renderCommands() {
    const list = $("commands-list");
    const rows = state.commands || [];
    if (!rows.length) {
      list.innerHTML = `<li class="empty-state">Chưa có lệnh điều khiển nào.</li>`;
      return;
    }

    list.innerHTML = rows
      .map((item) => {
        const p = item.payload || {};
        const res = item.result;
        const actionText = p.pump ? `Bật bơm (${p.durationSec || 0}s)` : "Tắt bơm";
        let badge = `<span class="badge badge-warn">Đang chờ ACK</span>`;
        let reasonText = "Chưa có phản hồi";
        if (res) {
          if (res.accepted) {
            badge = `<span class="badge badge-ok">Đã chấp nhận</span>`;
          } else {
            badge = `<span class="badge badge-error">Bị từ chối</span>`;
          }
          reasonText = res.reason || "—";
        }
        return `
          <li class="command-item">
            <div class="command-top">
              <span class="command-action">${actionText}</span>
              ${badge}
            </div>
            <div class="command-meta">
              <span>${formatShortClock(p.issuedAt)} · rev #${p.revision ?? "—"}</span>
              <span>${escapeHtml(reasonText)}</span>
            </div>
          </li>
        `;
      })
      .join("");
  }

  function renderChart() {
    const autoCfg = state.control && state.control.config ? state.control.config.auto : null;
    chart.update(state.history, state.chartKind, autoCfg);
  }

  async function loadWeather() {
    const coords = $("weather-location").value;
    localStorage.setItem(cfgStore.STORAGE_KEYS.weatherCoords, coords);
    const [lat, lon] = coords.split(",").map(Number);

    try {
      const { source, data } = await api.getWeather(lat, lon);
      $("weather-source-label").textContent = `Nguồn: ${source}`;

      const cur = data.current;
      if (cur) {
        const info = weatherInfo(cur.weather_code);
        $("weather-now-icon").innerHTML = info.icon;
        $("weather-now-temp").textContent = `${Math.round(cur.temperature_2m)}°C`;
        $("weather-now-desc").textContent = info.label;
        $("weather-now-hum").textContent = `${Math.round(cur.relative_humidity_2m)}%`;
        $("weather-now-wind").textContent = `${Math.round(cur.wind_speed_10m)} km/h`;
      } else {
        $("weather-now-icon").innerHTML = weatherInfo(1).icon;
        $("weather-now-temp").textContent = "—°C";
        $("weather-now-desc").textContent = "Dự báo mưa & ET0";
        $("weather-now-hum").textContent = "—%";
        $("weather-now-wind").textContent = "— km/h";
      }

      const d = data.daily || {};
      const times = d.time || [];
      if (!times.length) {
        $("forecast-list").innerHTML = `<div class="empty-state">Không có dữ liệu dự báo.</div>`;
        return;
      }

      $("forecast-list").innerHTML = times
        .map((dateStr, i) => {
          const code = d.weather_code ? d.weather_code[i] : 1;
          const info = weatherInfo(code);
          const rain = d.precipitation_sum ? Number(d.precipitation_sum[i]).toFixed(1) : "0.0";
          const prob =
            d.precipitation_probability_max && d.precipitation_probability_max[i] !== null
              ? ` (${d.precipitation_probability_max[i]}%)`
              : "";
          const et0 =
            d.et0_fao_evapotranspiration && d.et0_fao_evapotranspiration[i] !== null
              ? `ET0 ${Number(d.et0_fao_evapotranspiration[i]).toFixed(1)}`
              : "";
          const tRange =
            d.temperature_2m_min && d.temperature_2m_max
              ? `${Math.round(d.temperature_2m_min[i])}°–${Math.round(d.temperature_2m_max[i])}°`
              : "";
          return `
            <div class="forecast-item">
              <div>
                <div class="forecast-day">${formatDayName(dateStr, i)}</div>
                <div style="font-size:12px;color:var(--text-muted)">${info.label}${tRange ? " · " + tRange : ""}</div>
              </div>
              <div class="forecast-icon" title="${info.label}">${info.icon}</div>
              <div class="forecast-rain">${rain} mm${prob}</div>
              <div class="forecast-et0">${et0}</div>
            </div>
          `;
        })
        .join("");
    } catch (err) {
      $("weather-now-desc").textContent = "Không tải được thời tiết";
      $("forecast-list").innerHTML = `<div class="empty-state">${escapeHtml(err.message || "Lỗi kết nối thời tiết.")}</div>`;
    }
  }

  // ---------- Tải dữ liệu tổng ----------
  async function refreshAll(manual = false) {
    if (state.loading) return;
    state.loading = true;
    const btn = $("refresh-btn");
    btn.classList.add("spinning");

    try {
      const [statusRes, controlRes, sensorRes, historyRes, cmdRes, recRes] = await Promise.allSettled([
        api.getStatus(),
        api.getControl(),
        api.getCurrentSensor(),
        api.getHistory(state.historyLimit),
        api.getCommands(20),
        api.getRecommendation(),
      ]);

      // Nếu bị 401 hoặc 403 ở status/control -> xử lý rõ
      const authError = [statusRes, controlRes].find(
        (r) => r.status === "rejected" && (r.reason.status === 401 || r.reason.status === 403)
      );
      if (authError) {
        if (authError.reason.status === 401) {
          stopPolling();
          api.clearSession();
          showLoginView(authError.reason.message);
          return;
        }
        showGlobalBanner(authError.reason.message);
        return;
      }

      const netError = [statusRes, controlRes].find(
        (r) => r.status === "rejected" && (r.reason.status === 0 || r.reason.status === 503)
      );
      if (netError) {
        showGlobalBanner(netError.reason.message);
      } else {
        showGlobalBanner("");
      }

      if (statusRes.status === "fulfilled") state.status = statusRes.value;
      if (controlRes.status === "fulfilled") state.control = controlRes.value;
      if (sensorRes.status === "fulfilled") state.reading = sensorRes.value;
      else if (sensorRes.reason && sensorRes.reason.status === 404) state.reading = null;
      if (historyRes.status === "fulfilled") state.history = historyRes.value;
      if (cmdRes.status === "fulfilled") state.commands = cmdRes.value;
      if (recRes.status === "fulfilled") state.recommendation = recRes.value;
      else state.recommendation = null;

      renderStatus();
      renderControl();
      renderSensors();
      renderRecommendation();
      renderCommands();
      renderChart();

      if (manual) toast("Đã làm mới dữ liệu.");
    } finally {
      state.loading = false;
      btn.classList.remove("spinning");
    }
  }

  function startPolling() {
    stopPolling();
    const interval = api.isDemo() ? 3000 : cfgStore.getSettings().pollIntervalMs;
    $("footer-mode-info").textContent = api.isDemo()
      ? "Chế độ Demo · cập nhật mô phỏng mỗi 3 giây"
      : `Tự làm mới mỗi ${Math.round(interval / 1000)} giây`;
    state.pollTimer = setInterval(() => refreshAll(false), interval);
  }

  function stopPolling() {
    if (state.pollTimer) {
      clearInterval(state.pollTimer);
      state.pollTimer = null;
    }
  }

  // ---------- Chuyển chế độ & điều khiển bơm ----------
  async function switchMode(targetMode) {
    if (!state.control || !state.control.config) {
      setModeUi(targetMode);
      return;
    }
    if (state.control.config.mode === targetMode) {
      setModeUi(targetMode);
      return;
    }

    const nextBody = {
      mode: targetMode,
      auto: { ...state.control.config.auto },
      schedule: { ...state.control.config.schedule },
    };
    if (targetMode !== "schedule") {
      // Giữ nguyên schedule đã lưu để không mất lịch
      nextBody.schedule = { ...state.control.config.schedule };
    }

    try {
      const result = await api.updateControl(nextBody);
      state.control = { revision: result.revision, config: result.config };
      renderControl();
      renderStatus();
      toast(
        targetMode === "auto"
          ? "Đã chuyển sang chế độ Tưới tự động."
          : "Đã chuyển sang chế độ Tưới thủ công."
      );
      if (result.queued === false) {
        toast("Cấu hình đã lưu nhưng MQTT chưa nối — sẽ đồng bộ khi thiết bị online.", "warn");
      }
      refreshAll(false);
    } catch (err) {
      toast(err.message || "Không đổi được chế độ.", "error");
    }
  }

  async function saveAutoConfig(ev) {
    ev.preventDefault();
    if (!state.control || !state.control.config) return;

    const soilOnPct = Number($("cfg-soil-on").value);
    const soilOffPct = Number($("cfg-soil-off").value);
    const maxPumpSec = Number($("cfg-max-pump").value);
    const soakSec = Number($("cfg-soak").value);

    if (soilOnPct >= soilOffPct) {
      toast("Ngưỡng bật bơm phải nhỏ hơn ngưỡng tắt bơm.", "error");
      return;
    }
    if (maxPumpSec < 1 || maxPumpSec > 15) {
      toast("Thời gian chạy tối đa phải từ 1 đến 15 giây.", "error");
      return;
    }
    if (soakSec < 60) {
      toast("Thời gian nghỉ ngấm nước tối thiểu là 60 giây.", "error");
      return;
    }

    const nextBody = {
      mode: "auto",
      auto: { soilOnPct, soilOffPct, maxPumpSec, soakSec },
      schedule: { ...state.control.config.schedule },
    };

    const btn = $("save-auto-btn");
    btn.disabled = true;
    try {
      const result = await api.updateControl(nextBody);
      state.autoFormDirty = false;
      state.control = { revision: result.revision, config: result.config };
      renderControl();
      renderSensors();
      renderChart();
      toast("Đã lưu cấu hình tưới tự động.");
      if (result.queued === false) {
        toast("Đã lưu nhưng chưa gửi được qua MQTT.", "warn");
      }
    } catch (err) {
      toast(err.message || "Lỗi khi lưu cấu hình.", "error");
    } finally {
      btn.disabled = false;
    }
  }

  async function triggerPump(on) {
    const durationSec = Number($("manual-duration-range").value || 5);
    const btn = on ? $("pump-on-btn") : $("pump-off-btn");
    btn.disabled = true;
    try {
      const payload = on ? { pump: true, durationSec } : { pump: false };
      await api.sendManualCommand(payload);
      toast(on ? `Đã gửi lệnh bật bơm (${durationSec}s).` : "Đã gửi lệnh tắt bơm.");
      setTimeout(() => refreshAll(false), 600);
    } catch (err) {
      toast(err.message || "Gửi lệnh thất bại.", "error");
    } finally {
      btn.disabled = false;
      renderManualGuard();
    }
  }

  // ---------- Views: Login vs App ----------
  function showLoginView(errMsg = "") {
    $("app-view").classList.add("hidden");
    $("login-view").classList.remove("hidden");
    const errEl = $("login-error");
    if (errMsg) {
      errEl.textContent = errMsg;
      errEl.classList.remove("hidden");
    } else {
      errEl.classList.add("hidden");
    }
  }

  function showAppView(session) {
    $("login-view").classList.add("hidden");
    $("app-view").classList.remove("hidden");
    $("user-email-label").textContent = session.email || "Người vận hành";
    $("demo-pill").classList.toggle("hidden", session.mode !== "demo");
    state.autoFormDirty = false;
    refreshAll(false);
    loadWeather();
    startPolling();
  }

  // ---------- Settings modal ----------
  function openSettings() {
    const s = cfgStore.getSettings();
    $("set-api-base").value = s.apiBase;
    $("set-supabase-url").value = s.supabaseUrl;
    $("set-supabase-key").value = s.supabasePublishableKey;
    $("settings-modal").classList.remove("hidden");
  }

  function closeSettings() {
    $("settings-modal").classList.add("hidden");
  }

  // ---------- Gắn sự kiện ----------
  function bindEvents() {
    // Login form
    $("login-form").addEventListener("submit", async (ev) => {
      ev.preventDefault();
      const btn = $("login-submit");
      const errEl = $("login-error");
      errEl.classList.add("hidden");
      btn.disabled = true;
      btn.textContent = "Đang đăng nhập…";

      try {
        const session = await api.loginWithSupabase(
          $("login-email").value.trim(),
          $("login-password").value
        );
        showAppView(session);
      } catch (err) {
        errEl.textContent = err.message || "Đăng nhập thất bại.";
        errEl.classList.remove("hidden");
      } finally {
        btn.disabled = false;
        btn.textContent = "Đăng nhập";
      }
    });

    $("toggle-password").addEventListener("click", () => {
      const inp = $("login-password");
      inp.type = inp.type === "password" ? "text" : "password";
    });

    $("enter-demo-btn").addEventListener("click", () => {
      const session = api.enterDemoMode();
      showAppView(session);
      toast("Đang xem ở chế độ Demo (dữ liệu mô phỏng).");
    });

    $("toggle-token-login").addEventListener("click", () => {
      $("token-form").classList.toggle("hidden");
    });

    $("token-form").addEventListener("submit", (ev) => {
      ev.preventDefault();
      const errEl = $("login-error");
      try {
        const session = api.loginWithToken($("token-input").value);
        errEl.classList.add("hidden");
        showAppView(session);
      } catch (err) {
        errEl.textContent = err.message;
        errEl.classList.remove("hidden");
      }
    });

    // Logout
    $("logout-btn").addEventListener("click", () => {
      stopPolling();
      api.clearSession();
      showLoginView();
    });

    // Topbar actions
    $("refresh-btn").addEventListener("click", () => {
      refreshAll(true);
      loadWeather();
    });
    $("open-settings-btn").addEventListener("click", openSettings);
    $("open-login-settings").addEventListener("click", openSettings);
    $("close-settings-btn").addEventListener("click", closeSettings);
    $("settings-backdrop").addEventListener("click", closeSettings);

    $("settings-form").addEventListener("submit", (ev) => {
      ev.preventDefault();
      cfgStore.saveSettings({
        apiBase: $("set-api-base").value,
        supabaseUrl: $("set-supabase-url").value,
        supabasePublishableKey: $("set-supabase-key").value,
      });
      closeSettings();
      toast("Đã lưu cấu hình kết nối.");
      if (!$("app-view").classList.contains("hidden")) {
        startPolling();
        refreshAll(false);
      }
    });

    $("reset-settings-btn").addEventListener("click", () => {
      const s = cfgStore.resetSettings();
      $("set-api-base").value = s.apiBase;
      $("set-supabase-url").value = s.supabaseUrl;
      $("set-supabase-key").value = s.supabasePublishableKey;
      toast("Đã đặt lại cấu hình mặc định.");
    });

    // Mode switch
    $("mode-auto-btn").addEventListener("click", () => switchMode("auto"));
    $("mode-manual-btn").addEventListener("click", () => switchMode("manual"));

    // Auto form dirty tracking
    ["cfg-soil-on", "cfg-soil-off", "cfg-max-pump", "cfg-soak"].forEach((id) => {
      $(id).addEventListener("input", () => {
        state.autoFormDirty = true;
      });
    });
    $("auto-config-form").addEventListener("submit", saveAutoConfig);

    // Manual duration & buttons
    $("manual-duration-range").addEventListener("input", (ev) => {
      $("manual-duration-val").textContent = `${ev.target.value} giây`;
    });
    $("pump-on-btn").addEventListener("click", () => triggerPump(true));
    $("pump-off-btn").addEventListener("click", () => triggerPump(false));

    // Weather location
    const savedCoords = localStorage.getItem(cfgStore.STORAGE_KEYS.weatherCoords);
    if (savedCoords && [...$("weather-location").options].some((o) => o.value === savedCoords)) {
      $("weather-location").value = savedCoords;
    }
    $("weather-location").addEventListener("change", loadWeather);

    // Chart tabs & limit
    document.querySelectorAll(".seg-tab").forEach((tab) => {
      tab.addEventListener("click", () => {
        document.querySelectorAll(".seg-tab").forEach((t) => t.classList.remove("active"));
        tab.classList.add("active");
        state.chartKind = tab.dataset.chart;
        renderChart();
      });
    });

    $("history-limit").addEventListener("change", (ev) => {
      state.historyLimit = Number(ev.target.value || 48);
      refreshAll(false);
    });
  }

  // ---------- Khởi động ----------
  function init() {
    chart = window.GreenFlowChart.createChart(
      $("history-chart"),
      $("chart-tooltip"),
      $("chart-empty"),
      $("chart-legend")
    );
    bindEvents();

    const session = api.loadSession();
    if (session && session.accessToken) {
      showAppView(session);
    } else {
      showLoginView();
    }
  }

  document.addEventListener("DOMContentLoaded", init);
})();
