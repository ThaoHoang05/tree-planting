import logging
import time
from typing import Any

import httpx

from app.config import settings

logger = logging.getLogger(__name__)

# Cache thoi tiet trong 1 gio theo key (lat, lon)
_weather_cache: dict[tuple[float, float], tuple[int, dict[str, Any]]] = {}
CACHE_TTL_SEC = 3600


async def fetch_weather(lat: float | None, lon: float | None) -> dict[str, Any]:
    """Lay du bao mua va ET0 tu Open-Meteo (luu tam 1 gio)."""
    use_lat = round(lat if lat is not None else settings.default_lat, 4)
    use_lon = round(lon if lon is not None else settings.default_lon, 4)
    cache_key = (use_lat, use_lon)
    now = int(time.time())

    cached = _weather_cache.get(cache_key)
    if cached and (now - cached[0] < CACHE_TTL_SEC):
        return cached[1]

    url = "https://api.open-meteo.com/v1/forecast"
    params = {
        "latitude": use_lat,
        "longitude": use_lon,
        "hourly": "precipitation,et0_fao_evapotranspiration,temperature_2m,relative_humidity_2m",
        "forecast_days": 2,
        "timezone": "Asia/Ho_Chi_Minh",
    }
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(url, params=params)
            resp.raise_for_status()
            data = resp.json()
            result = {
                "lat": use_lat,
                "lon": use_lon,
                "fetched_at": now,
                "hourly": data.get("hourly", {}),
            }
            _weather_cache[cache_key] = (now, result)
            return result
    except Exception as exc:
        logger.warning("Open-Meteo request failed: %s", exc)
        if cached:
            return cached[1]
        return {"lat": use_lat, "lon": use_lon, "fetched_at": now, "hourly": {}, "error": str(exc)}


def upcoming_rain_mm(weather_data: dict[str, Any], hours_ahead: int = 3) -> float:
    """Tong luong mua du bao trong vai gio toi (mm)."""
    hourly = weather_data.get("hourly", {})
    precip = hourly.get("precipitation") or []
    if not precip:
        return 0.0
    # Open-Meteo tra ve mang theo gio tu 00:00 hom nay; lay gio hien tai theo local GMT+7
    current_hour = (int(time.time()) + 7 * 3600) % 86400 // 3600
    window = precip[current_hour : current_hour + hours_ahead]
    return float(sum(float(x or 0.0) for x in window))
