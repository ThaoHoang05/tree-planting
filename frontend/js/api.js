// Client gọi Supabase Auth, FastAPI backend và Open-Meteo Weather API.
(function () {
  const { getSettings, STORAGE_KEYS } = window.GreenFlowConfig;

  const ERROR_MAP_VI = {
    "Invalid or expired token": "Phiên đăng nhập không hợp lệ hoặc đã hết hạn. Vui lòng đăng nhập lại.",
    "Operator not authorized": "Tài khoản này chưa được cấp quyền điều khiển (không nằm trong OPERATOR_IDS).",
    "Authentication unavailable": "Không thể xác thực lúc này. Kiểm tra lại kết nối Supabase.",
    "Database unavailable": "Không kết nối được cơ sở dữ liệu.",
    "MQTT unavailable": "Chưa kết nối được MQTT Broker.",
    "No measurements yet": "Chưa có số đo cảm biến nào trong hệ thống.",
    "Device offline": "Thiết bị ESP32 đang ngoại tuyến (offline).",
    "Manual mode not confirmed": "Chế độ thủ công chưa được ESP32 xác nhận. Vui lòng đợi thiết bị đồng bộ.",
    "Missing, stale or invalid soil data": "Dữ liệu độ ẩm đất bị thiếu, quá cũ (>6 phút) hoặc cảm biến lỗi.",
    "Empty tank, rain or pump already running": "Không thể bật bơm: bình cạn nước, trời đang mưa hoặc bơm đang chạy.",
    "Duration exceeds configured maximum": "Thời lượng tưới vượt quá giới hạn tối đa đã cấu hình.",
    "Pump cooldown": "Bơm đang trong thời gian nghỉ ngấm nước. Vui lòng đợi hết thời gian chờ.",
    "AI control not enabled": "Chế độ AI chưa được kích hoạt.",
    "Weather unavailable": "Không lấy được dữ liệu thời tiết từ Open-Meteo.",
  };

  function translateError(detail, status) {
    if (typeof detail === "object" && detail !== null) {
      if (detail.message) return detail.message;
      return JSON.stringify(detail);
    }
    if (detail && ERROR_MAP_VI[detail]) return ERROR_MAP_VI[detail];
    if (detail) return String(detail);
    if (status === 401) return "Phiên đăng nhập hết hạn (401).";
    if (status === 403) return "Không có quyền truy cập (403).";
    if (status === 404) return "Không tìm thấy dữ liệu (404).";
    if (status === 503) return "Dịch vụ tạm thời gián đoạn (503).";
    return `Lỗi yêu cầu (HTTP ${status || "network"}).`;
  }

  function loadSession() {
    try {
      return JSON.parse(localStorage.getItem(STORAGE_KEYS.session) || "null");
    } catch {
      return null;
    }
  }

  function saveSession(session) {
    if (!session) {
      localStorage.removeItem(STORAGE_KEYS.session);
      return null;
    }
    localStorage.setItem(STORAGE_KEYS.session, JSON.stringify(session));
    return session;
  }

  function clearSession() {
    localStorage.removeItem(STORAGE_KEYS.session);
  }

  async function parseJsonSafe(res) {
    const text = await res.text();
    if (!text) return null;
    try {
      return JSON.parse(text);
    } catch {
      return text;
    }
  }

  // ---------- Supabase Auth ----------
  async function loginWithSupabase(email, password) {
    const cfg = getSettings();
    if (!cfg.supabaseUrl || !cfg.supabasePublishableKey) {
      const err = new Error(
        "Chưa cấu hình Supabase URL và Publishable Key. Nhấn \"Cấu hình máy chủ API & Supabase\" bên dưới để điền."
      );
      err.status = 0;
      throw err;
    }

    const res = await fetch(`${cfg.supabaseUrl}/auth/v1/token?grant_type=password`, {
      method: "POST",
      headers: {
        apikey: cfg.supabasePublishableKey,
        "Content-Type": "application/json",
      },
      body: JSON.stringify({ email, password }),
    });

    const data = await parseJsonSafe(res);
    if (!res.ok) {
      const msg =
        (data && (data.error_description || data.msg || data.message || data.error)) ||
        "Sai email hoặc mật khẩu.";
      const err = new Error(
        msg === "Invalid login credentials" ? "Email hoặc mật khẩu không chính xác." : msg
      );
      err.status = res.status;
      throw err;
    }

    const session = {
      mode: "live",
      accessToken: data.access_token,
      refreshToken: data.refresh_token || null,
      expiresAt: Math.floor(Date.now() / 1000) + Number(data.expires_in || 3600),
      email: (data.user && data.user.email) || email,
    };
    return saveSession(session);
  }

  async function refreshSupabaseSession(session) {
    const cfg = getSettings();
    if (!session || !session.refreshToken || !cfg.supabaseUrl || !cfg.supabasePublishableKey) {
      return null;
    }
    const res = await fetch(`${cfg.supabaseUrl}/auth/v1/token?grant_type=refresh_token`, {
      method: "POST",
      headers: {
        apikey: cfg.supabasePublishableKey,
        "Content-Type": "application/json",
      },
      body: JSON.stringify({ refresh_token: session.refreshToken }),
    });
    if (!res.ok) return null;
    const data = await parseJsonSafe(res);
    if (!data || !data.access_token) return null;
    return saveSession({
      mode: "live",
      accessToken: data.access_token,
      refreshToken: data.refresh_token || session.refreshToken,
      expiresAt: Math.floor(Date.now() / 1000) + Number(data.expires_in || 3600),
      email: (data.user && data.user.email) || session.email,
    });
  }

  function loginWithToken(token) {
    const clean = (token || "").trim().replace(/^Bearer\s+/i, "");
    if (!clean) {
      throw new Error("Vui lòng dán access token hợp lệ.");
    }
    return saveSession({
      mode: "live",
      accessToken: clean,
      refreshToken: null,
      expiresAt: null,
      email: "Token xác thực",
    });
  }

  function enterDemoMode() {
    window.GreenFlowMock.reset();
    return saveSession({
      mode: "demo",
      accessToken: "demo",
      refreshToken: null,
      expiresAt: null,
      email: "demo@greenflow.local",
    });
  }

  // ---------- Backend HTTP wrapper ----------
  async function apiFetch(path, options = {}, retry = true) {
    const session = loadSession();
    if (!session || !session.accessToken) {
      const err = new Error("Chưa đăng nhập.");
      err.status = 401;
      throw err;
    }

    const cfg = getSettings();
    const url = `${cfg.apiBase}${path}`;
    const headers = {
      ...(options.body ? { "Content-Type": "application/json" } : {}),
      Authorization: `Bearer ${session.accessToken}`,
      ...(options.headers || {}),
    };

    let res;
    try {
      res = await fetch(url, { ...options, headers });
    } catch {
      const err = new Error(`Không kết nối được backend (${cfg.apiBase}). Hãy kiểm tra server hoặc CORS.`);
      err.status = 0;
      throw err;
    }

    if (res.status === 401 && retry && session.refreshToken) {
      const renewed = await refreshSupabaseSession(session);
      if (renewed) {
        return apiFetch(path, options, false);
      }
    }

    const data = await parseJsonSafe(res);
    if (!res.ok) {
      const detail = data && typeof data === "object" ? data.detail : data;
      const err = new Error(translateError(detail, res.status));
      err.status = res.status;
      err.detail = detail;
      throw err;
    }
    return data;
  }

  // ---------- API endpoints ----------
  function isDemo() {
    const s = loadSession();
    return s && s.mode === "demo";
  }

  async function getStatus() {
    if (isDemo()) return window.GreenFlowMock.status();
    return apiFetch("/api/status");
  }

  async function getCurrentSensor() {
    if (isDemo()) return window.GreenFlowMock.current();
    return apiFetch("/api/sensors/current");
  }

  async function getHistory(limit = 48) {
    if (isDemo()) return window.GreenFlowMock.history(limit);
    return apiFetch(`/api/sensors/history?limit=${encodeURIComponent(limit)}`);
  }

  async function getControl() {
    if (isDemo()) return window.GreenFlowMock.control();
    return apiFetch("/api/control");
  }

  async function updateControl(body) {
    if (isDemo()) return window.GreenFlowMock.configure(body);
    return apiFetch("/api/control", {
      method: "PUT",
      body: JSON.stringify(body),
    });
  }

  async function sendManualCommand(body) {
    if (isDemo()) return window.GreenFlowMock.manual(body);
    return apiFetch("/api/control/manual", {
      method: "POST",
      body: JSON.stringify(body),
    });
  }

  async function getCommands(limit = 20) {
    if (isDemo()) return window.GreenFlowMock.commands(limit);
    return apiFetch(`/api/commands?limit=${encodeURIComponent(limit)}`);
  }

  async function getRecommendation() {
    if (isDemo()) return window.GreenFlowMock.recommendation();
    return apiFetch("/api/recommendation");
  }

  // Thời tiết: lấy chi tiết trực tiếp từ Open-Meteo (nhiệt độ hiện tại, độ ẩm, gió, mã thời tiết,
  // nhiệt độ min/max, xác suất mưa, lượng mưa, ET0). Nếu lỗi hoặc không gọi được trực tiếp
  // thì dự phòng qua endpoint backend /api/weather.
  async function getWeather(lat, lon) {
    const params = new URLSearchParams({
      latitude: String(lat),
      longitude: String(lon),
      timezone: "Asia/Ho_Chi_Minh",
      current: "temperature_2m,relative_humidity_2m,precipitation,weather_code,wind_speed_10m",
      daily: "weather_code,temperature_2m_max,temperature_2m_min,precipitation_sum,precipitation_probability_max,et0_fao_evapotranspiration",
      forecast_days: "3",
    });

    try {
      const res = await fetch(`https://api.open-meteo.com/v1/forecast?${params.toString()}`);
      if (res.ok) {
        const json = await res.json();
        return { source: "Open-Meteo API", data: json };
      }
    } catch {
      // Fallback sang backend
    }

    if (!isDemo()) {
      const data = await apiFetch(
        `/api/weather?latitude=${encodeURIComponent(lat)}&longitude=${encodeURIComponent(lon)}`
      );
      return { source: "Backend → Open-Meteo", data };
    }

    throw new Error("Không tải được dữ liệu thời tiết từ Open-Meteo.");
  }

  window.GreenFlowAPI = {
    loadSession,
    saveSession,
    clearSession,
    isDemo,
    loginWithSupabase,
    loginWithToken,
    enterDemoMode,
    getStatus,
    getCurrentSensor,
    getHistory,
    getControl,
    updateControl,
    sendManualCommand,
    getCommands,
    getRecommendation,
    getWeather,
  };
})();
