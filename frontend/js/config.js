// Cấu hình mặc định cho Frontend.
// Không đặt DATABASE_URL hay mật khẩu MQTT ở đây.
// Người dùng có thể ghi đè trực tiếp trong nút "Cấu hình" trên giao diện (lưu localStorage).
(function () {
  const DEFAULTS = {
    apiBase: "http://127.0.0.1:8000",
    supabaseUrl: "",
    supabasePublishableKey: "",
    pollIntervalMs: 10000,
    defaultWeatherCoords: "10.8231,106.6297",
  };

  const STORAGE_KEYS = {
    settings: "greenflow_settings_v1",
    session: "greenflow_session_v1",
    weatherCoords: "greenflow_weather_coords_v1",
  };

  function getSettings() {
    try {
      const saved = JSON.parse(localStorage.getItem(STORAGE_KEYS.settings) || "{}");
      return {
        apiBase: (saved.apiBase || DEFAULTS.apiBase).replace(/\/+$/, ""),
        supabaseUrl: (saved.supabaseUrl || DEFAULTS.supabaseUrl).replace(/\/+$/, ""),
        supabasePublishableKey: (saved.supabasePublishableKey || DEFAULTS.supabasePublishableKey).trim(),
        pollIntervalMs: DEFAULTS.pollIntervalMs,
      };
    } catch {
      return { ...DEFAULTS };
    }
  }

  function saveSettings(next) {
    const clean = {
      apiBase: (next.apiBase || DEFAULTS.apiBase).trim().replace(/\/+$/, ""),
      supabaseUrl: (next.supabaseUrl || "").trim().replace(/\/+$/, ""),
      supabasePublishableKey: (next.supabasePublishableKey || "").trim(),
    };
    localStorage.setItem(STORAGE_KEYS.settings, JSON.stringify(clean));
    return getSettings();
  }

  function resetSettings() {
    localStorage.removeItem(STORAGE_KEYS.settings);
    return getSettings();
  }

  window.GreenFlowConfig = {
    DEFAULTS,
    STORAGE_KEYS,
    getSettings,
    saveSettings,
    resetSettings,
  };
})();
