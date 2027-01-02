// Bộ mô phỏng dữ liệu (chế độ Demo) để thử giao diện khi chưa bật backend / ESP32.
(function () {
  function unixNow() {
    return Math.floor(Date.now() / 1000);
  }

  function makeUuid() {
    if (crypto && crypto.randomUUID) return crypto.randomUUID();
    return "xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx".replace(/[xy]/g, (c) => {
      const r = (Math.random() * 16) | 0;
      const v = c === "x" ? r : (r & 0x3) | 0x8;
      return v.toString(16);
    });
  }

  function createMockState() {
    const now = unixNow();
    const history = [];
    for (let i = 47; i >= 0; i--) {
      const ts = now - i * 300;
      const wave = Math.sin(i / 6);
      const soilPct = Math.round(Math.max(24, Math.min(72, 46 + wave * 15 - (i % 7) * 0.8)));
      const soilRaw = Math.round(2620 - (soilPct / 100) * (2620 - 960));
      const hour = new Date(ts * 1000).getHours();
      const lightPct = Math.round(
        hour >= 6 && hour <= 18
          ? Math.max(15, Math.min(92, Math.sin(((hour - 6) / 12) * Math.PI) * 85 + (Math.random() * 8 - 4)))
          : 5 + Math.random() * 6
      );
      const temp = Number((27.5 + (lightPct / 100) * 5.2 + (Math.random() * 0.6 - 0.3)).toFixed(1));
      const hum = Math.round(Math.max(48, Math.min(86, 78 - (lightPct / 100) * 18)));
      history.push({
        updatedAt: ts,
        soilRaw,
        soilPct,
        soilOk: true,
        lightRaw: Math.round(4095 - (lightPct / 100) * 3500),
        lightPct,
        dhtOk: true,
        temp,
        hum,
        rain: false,
        waterLevelOk: true,
        pumpOn: false,
      });
    }

    return {
      revision: 3,
      config: {
        mode: "auto",
        auto: { soilOnPct: 35, soilOffPct: 60, maxPumpSec: 15, soakSec: 60 },
        schedule: { enabled: false, times: ["06:00", "17:00"], durationSec: 10 },
      },
      pumpOn: false,
      pumpEndsAt: 0,
      lastWateredAt: now - 5400,
      reason: "demo_ready",
      history,
      commands: [
        {
          payload: {
            commandId: makeUuid(),
            issuedAt: now - 5400,
            expiresAt: now - 5390,
            revision: 2,
            pump: true,
            durationSec: 6,
          },
          result: {
            commandId: "demo-1",
            accepted: true,
            reason: "started (demo)",
            updatedAt: now - 5399,
          },
        },
      ],
    };
  }

  let state = createMockState();

  function tick() {
    const now = unixNow();
    const latest = { ...state.history[state.history.length - 1] };

    if (state.pumpOn && now >= state.pumpEndsAt) {
      state.pumpOn = false;
      state.reason = "het thoi gian toi da (demo)";
    }

    // Biến thiên nhẹ cho sinh động
    let soilPct = latest.soilPct;
    if (state.pumpOn) {
      soilPct = Math.min(95, soilPct + 3.2);
    } else {
      soilPct = Math.max(18, soilPct - 0.15);
    }

    if (state.config.mode === "auto") {
      if (!state.pumpOn && soilPct < state.config.auto.soilOnPct) {
        state.pumpOn = true;
        state.pumpEndsAt = now + state.config.auto.maxPumpSec;
        state.lastWateredAt = now;
        state.reason = "dat kho (tu dong demo)";
      } else if (state.pumpOn && soilPct >= state.config.auto.soilOffPct) {
        state.pumpOn = false;
        state.reason = "dat du am (demo)";
      }
    }

    const updated = {
      ...latest,
      updatedAt: now,
      soilPct: Math.round(soilPct),
      soilRaw: Math.round(2620 - (soilPct / 100) * (2620 - 960)),
      temp: Number((latest.temp + (Math.random() * 0.2 - 0.1)).toFixed(1)),
      hum: Math.round(Math.max(45, Math.min(90, latest.hum + (Math.random() * 0.8 - 0.4)))),
      pumpOn: state.pumpOn,
    };

    if (now - latest.updatedAt >= 20) {
      state.history.push(updated);
      if (state.history.length > 288) state.history.shift();
    } else {
      state.history[state.history.length - 1] = updated;
    }
    return updated;
  }

  window.GreenFlowMock = {
    reset() {
      state = createMockState();
    },
    health() {
      return { database: "ok", mqtt: true };
    },
    status() {
      tick();
      return {
        device: "esp32-01 (demo)",
        online: true,
        mqtt: true,
        revision: state.revision,
        reported: {
          lastSeen: unixNow(),
          activeMode: state.config.mode,
          revision: state.revision,
          pumpOn: state.pumpOn,
          lastWateredAt: state.lastWateredAt,
          reason: state.reason,
        },
      };
    },
    current() {
      return tick();
    },
    history(limit = 48) {
      tick();
      return state.history.slice(-limit).reverse();
    },
    control() {
      return { revision: state.revision, config: JSON.parse(JSON.stringify(state.config)) };
    },
    configure(body) {
      if (body.auto.soilOnPct >= body.auto.soilOffPct) {
        const err = new Error("Ngưỡng bật bơm phải nhỏ hơn ngưỡng tắt bơm.");
        err.status = 422;
        throw err;
      }
      state.revision += 1;
      state.config = JSON.parse(JSON.stringify(body));
      if (body.mode === "manual") {
        state.pumpOn = false;
        state.reason = "chuyen sang thu cong (demo)";
      } else {
        state.reason = "che do tu dong (demo)";
      }
      return { revision: state.revision, config: JSON.parse(JSON.stringify(state.config)), queued: true };
    },
    manual(body) {
      const now = unixNow();
      const commandId = makeUuid();
      if (state.config.mode !== "manual") {
        const err = new Error("Hãy chuyển sang chế độ Thủ công trước khi gửi lệnh bơm.");
        err.status = 409;
        throw err;
      }
      const payload = {
        commandId,
        issuedAt: now,
        expiresAt: now + 10,
        revision: state.revision,
        pump: Boolean(body.pump),
        durationSec: body.pump ? Number(body.durationSec || 5) : 0,
      };
      if (body.pump) {
        state.pumpOn = true;
        state.pumpEndsAt = now + payload.durationSec;
        state.lastWateredAt = now;
        state.reason = "lenh thu cong (demo)";
      } else {
        state.pumpOn = false;
        state.reason = "tat bom thu cong (demo)";
      }
      state.commands.unshift({
        payload,
        result: {
          commandId,
          accepted: true,
          reason: body.pump ? `started ${payload.durationSec}s (demo)` : "stopped (demo)",
          updatedAt: now,
        },
      });
      state.commands = state.commands.slice(0, 20);
      return payload;
    },
    commands(limit = 20) {
      return state.commands.slice(0, limit);
    },
    recommendation() {
      const r = tick();
      const alerts = [];
      if (!r.soilOk) alerts.push("soil_fault");
      if (!r.dhtOk) alerts.push("dht_fault");
      if (r.waterLevelOk === false) alerts.push("empty_tank");
      if (r.rain) alerts.push("rain");
      if (r.pumpOn) alerts.push("pump_running");
      const dry = r.soilPct < state.config.auto.soilOnPct;
      return {
        source: "thresholds",
        alerts,
        decision: dry && !alerts.length ? "water" : "wait",
        updatedAt: r.updatedAt,
      };
    },
  };
})();
