"""
Pipeline Step 4: Live Data Tools (Open-Meteo + Rule-Based Disease Risk Indicator).

Equivalent of OpenAI function calling, invoked by Groq tool calls.
All network calls degrade gracefully so the chatbot never crashes if Open-Meteo
is unreachable.
"""

from __future__ import annotations

import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import httpx

from app.config import get_settings
from app.tools.districts import get_district_coords

WEATHER_CACHE_TTL_SECONDS = 600  # 10 minutes per district/coordinate pair
_weather_cache: dict[tuple[Any, ...], tuple[float, dict[str, Any]]] = {}
_weather_cache_lock = threading.Lock()


def _cache_get(key: tuple[Any, ...]) -> dict[str, Any] | None:
    now = time.monotonic()
    with _weather_cache_lock:
        entry = _weather_cache.get(key)
        if entry and (now - entry[0]) < WEATHER_CACHE_TTL_SECONDS:
            return entry[1]
        if entry:
            _weather_cache.pop(key, None)
    return None


def _cache_set(key: tuple[Any, ...], value: dict[str, Any]) -> None:
    with _weather_cache_lock:
        _weather_cache[key] = (time.monotonic(), value)


def geocode_location(place: str) -> dict[str, Any]:
    """
    Resolve a place name to lat/lon restricted to Karnataka, India.
    Checks the local 31-district dictionary first, then falls back to Open-Meteo Geocoding.
    """
    local = get_district_coords(place)
    if local:
        return {
            "found": True,
            "name": local["name"],
            "state": "Karnataka",
            "country": "India",
            "lat": local["lat"],
            "lon": local["lon"],
            "kvk": local["kvk"],
            "source": "local_karnataka_districts",
        }

    settings = get_settings()
    cache_key = ("spray_window", round(float(lat), 3), round(float(lon), 3))
    cached = _cache_get(cache_key)
    if cached is not None:
        return cached
    try:
        resp = httpx.get(
            f"{settings.GEOCODING_API_BASE.rstrip('/')}/search",
            params={"name": place, "count": 10, "language": "en", "format": "json"},
            timeout=10.0,
        )
        resp.raise_for_status()
        results = resp.json().get("results") or []
        for item in results:
            country = (item.get("country") or "").lower()
            admin1 = (item.get("admin1") or "").lower()
            if "india" in country and "karnataka" in admin1:
                return {
                    "found": True,
                    "name": item.get("name", place),
                    "state": "Karnataka",
                    "country": "India",
                    "lat": item["latitude"],
                    "lon": item["longitude"],
                    "source": "open_meteo_geocoding",
                }
        return {
            "found": False,
            "error": f"Location '{place}' was not found inside Karnataka, India.",
        }
    except Exception as exc:
        return {
            "found": False,
            "error": f"Live geocoding unavailable: {exc}",
        }


def get_weather_forecast(lat: float, lon: float, days: int = 3) -> dict[str, Any]:
    """
    Fetch temperature, relative humidity, rainfall, rain probability, and wind
    from Open-Meteo for the given coordinates.
    """
    settings = get_settings()
    days = max(1, min(int(days), 7))
    cache_key = ("forecast", round(float(lat), 3), round(float(lon), 3), days)
    cached = _cache_get(cache_key)
    if cached is not None:
        return cached
    try:
        resp = httpx.get(
            f"{settings.WEATHER_API_BASE.rstrip('/')}/forecast",
            params={
                "latitude": lat,
                "longitude": lon,
                "forecast_days": days,
                "current": "temperature_2m,relative_humidity_2m,precipitation,wind_speed_10m",
                "daily": (
                    "temperature_2m_max,temperature_2m_min,"
                    "precipitation_sum,precipitation_probability_max,wind_speed_10m_max"
                ),
                "hourly": "relative_humidity_2m",
                "timezone": "Asia/Kolkata",
            },
            timeout=12.0,
        )
        resp.raise_for_status()
        data = resp.json()
        current = data.get("current", {})
        daily = data.get("daily", {})
        hourly_rh = [v for v in (data.get("hourly", {}).get("relative_humidity_2m") or []) if v is not None]
        avg_rh = round(sum(hourly_rh) / len(hourly_rh), 1) if hourly_rh else current.get("relative_humidity_2m")

        dates = daily.get("time") or []
        summary_days = []
        for i, d in enumerate(dates):
            summary_days.append({
                "date": d,
                "temp_min_c": (daily.get("temperature_2m_min") or [None])[i],
                "temp_max_c": (daily.get("temperature_2m_max") or [None])[i],
                "rainfall_mm": (daily.get("precipitation_sum") or [None])[i],
                "rain_prob_pct": (daily.get("precipitation_probability_max") or [None])[i],
                "wind_max_kmh": (daily.get("wind_speed_10m_max") or [None])[i],
            })

        result = {
            "available": True,
            "current": {
                "temperature_c": current.get("temperature_2m"),
                "humidity_pct": current.get("relative_humidity_2m"),
                "precipitation_mm": current.get("precipitation"),
                "wind_kmh": current.get("wind_speed_10m"),
            },
            "avg_humidity_pct": avg_rh,
            "daily": summary_days,
        }
        _cache_set(cache_key, result)
        return result
    except Exception as exc:
        return {
            "available": False,
            "error": f"Live weather forecast unavailable: {exc}",
        }


def get_spray_window(lat: float, lon: float) -> dict[str, Any]:
    """
    Evaluate the next 48 hours of Open-Meteo hourly forecasts and recommend spray windows.
    Rule: avoid spraying if rain probability > 50%, wind > 15 km/h, or rain within next 6h.
    """
    settings = get_settings()
    cache_key = ("spray_window", round(float(lat), 3), round(float(lon), 3))
    cached = _cache_get(cache_key)
    if cached is not None:
        return cached
    try:
        resp = httpx.get(
            f"{settings.WEATHER_API_BASE.rstrip('/')}/forecast",
            params={
                "latitude": lat,
                "longitude": lon,
                "forecast_days": 2,
                "hourly": "temperature_2m,relative_humidity_2m,precipitation,precipitation_probability,wind_speed_10m",
                "timezone": "Asia/Kolkata",
            },
            timeout=12.0,
        )
        resp.raise_for_status()
        hourly = resp.json().get("hourly", {})
        times = hourly.get("time") or []
        probs = hourly.get("precipitation_probability") or []
        rain = hourly.get("precipitation") or []
        wind = hourly.get("wind_speed_10m") or []

        suitable_hours: list[dict[str, Any]] = []
        avoid_reasons: set[str] = set()

        for i, ts in enumerate(times[:48]):
            # Daytime spraying hours (06:00 to 18:00) are safer and more practical
            hour_num = int(ts.split("T")[1].split(":")[0]) if "T" in ts else 12
            if hour_num < 6 or hour_num > 18:
                continue

            prob = probs[i] if i < len(probs) and probs[i] is not None else 0
            r_mm = rain[i] if i < len(rain) and rain[i] is not None else 0.0
            w_kmh = wind[i] if i < len(wind) and wind[i] is not None else 0.0

            # Check rain within next 6 hours
            rain_next_6h = any(
                ((rain[j] if j < len(rain) and rain[j] is not None else 0.0) > 0.2)
                or ((probs[j] if j < len(probs) and probs[j] is not None else 0) > 50)
                for j in range(i, min(i + 6, len(times)))
            )

            reasons = []
            if prob > 50:
                reasons.append("rain probability > 50%")
                avoid_reasons.add("high rain probability (>50%)")
            if w_kmh > 15:
                reasons.append("wind > 15 km/h")
                avoid_reasons.add("strong wind (>15 km/h)")
            if rain_next_6h or r_mm > 0.2:
                reasons.append("rain expected within 6 hours")
                avoid_reasons.add("rain within 6 hours")

            if not reasons:
                suitable_hours.append({
                    "time": ts,
                    "wind_kmh": w_kmh,
                    "rain_prob_pct": prob,
                })

        # Group consecutive suitable hours into clean windows
        windows: list[str] = []
        if suitable_hours:
            start = suitable_hours[0]["time"]
            prev = start
            for item in suitable_hours[1:]:
                cur = item["time"]
                # Same day and consecutive hour check
                same_day = cur[:10] == prev[:10]
                prev_h = int(prev[11:13])
                cur_h = int(cur[11:13])
                if same_day and cur_h == prev_h + 1:
                    prev = cur
                else:
                    windows.append(f"{start.replace('T', ' ')} to {prev[11:16]}")
                    start = cur
                    prev = cur
            windows.append(f"{start.replace('T', ' ')} to {prev[11:16]}")

        if windows:
            result = {
                "available": True,
                "spray_recommended": True,
                "best_slots": windows[:4],
                "reason": "Low rain risk (<=50%), calm wind (<=15 km/h), and dry 6-hour follow-up window.",
            }
            _cache_set(cache_key, result)
            return result
        result = {
            "available": True,
            "spray_recommended": False,
            "best_slots": [],
            "reason": (
                "Avoid spraying over the next 48h due to: "
                + (", ".join(sorted(avoid_reasons)) if avoid_reasons else "unfavourable weather")
                + "."
            ),
        }
        _cache_set(cache_key, result)
        return result
    except Exception as exc:
        return {
            "available": False,
            "spray_recommended": None,
            "best_slots": [],
            "reason": f"Live spray window unavailable: {exc}",
        }


def get_disease_risk_hint(
    crop: str,
    humidity: float,
    temperature: float,
    rainfall: float,
) -> dict[str, Any]:
    """
    Rule-based weather fungal/bacterial risk indicator.
    Explicitly labelled as a weather-based risk indicator, not a diagnosis.
    """
    crop_l = crop.strip().lower()
    risk_level = "low"
    notes: list[str] = []

    if humidity >= 80 and 18 <= temperature <= 30 and rainfall >= 2:
        risk_level = "high"
        notes.append("High humidity (>=80%), moderate temperatures (18-30°C), and rainfall strongly favour fungal sporulation and leaf wetness.")
    elif humidity >= 70 and (rainfall > 0 or 20 <= temperature <= 32):
        risk_level = "moderate"
        notes.append("Warm, moderately humid conditions can support fungal leaf spots and blights.")
    elif humidity < 55 and temperature >= 28:
        risk_level = "moderate"
        notes.append("Dry, warm weather can favour powdery mildew and vector-borne stress (thrips/mites).")
    else:
        notes.append("Current weather presents lower general foliar fungal pressure, though field scouting is still needed.")

    # Crop-specific weather alerts
    if crop_l in {"arecanut", "coconut"} and rainfall >= 5 and humidity >= 80:
        notes.append("Heavy wet monsoon conditions elevate Phytophthora fruit rot (Koleroga / Mahali) and bud rot risk.")
    elif crop_l in {"tomato", "potato"} and humidity >= 80 and 15 <= temperature <= 26:
        notes.append("Cool-to-moderate wet weather elevates early/late blight risk.")
    elif crop_l in {"ragi", "rice"} and humidity >= 80 and 22 <= temperature <= 30:
        notes.append("Warm, humid weather with leaf wetness elevates blast and sheath blight pressure.")
    elif crop_l == "grapes" and humidity >= 75 and rainfall > 0:
        notes.append("Humid/rainy weather increases downy mildew and anthracnose risk in vineyards.")

    return {
        "label": "weather-based risk indicator, not a diagnosis",
        "crop": crop,
        "risk_level": risk_level,
        "inputs": {
            "humidity_pct": humidity,
            "temperature_c": temperature,
            "rainfall_mm": rainfall,
        },
        "explanation": " ".join(notes),
    }


# OpenAI/Groq JSON tool schemas exposed to the model
TOOL_DEFINITIONS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "geocode_location",
            "description": "Resolve a Karnataka place or district name to latitude and longitude (restricted to Karnataka, India).",
            "parameters": {
                "type": "object",
                "properties": {
                    "place": {"type": "string", "description": "Town, taluk, or district in Karnataka"}
                },
                "required": ["place"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_weather_forecast",
            "description": "Get current weather and up to 3-day forecast (temperature, humidity, rainfall, rain probability, wind) for coordinates.",
            "parameters": {
                "type": "object",
                "properties": {
                    "lat": {"type": "number"},
                    "lon": {"type": "number"},
                    "days": {"type": "integer", "default": 3},
                },
                "required": ["lat", "lon"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_spray_window",
            "description": "Check next 48 hours to find safe pesticide spraying windows (avoids rain probability >50%, wind >15 km/h, or rain within 6h).",
            "parameters": {
                "type": "object",
                "properties": {
                    "lat": {"type": "number"},
                    "lon": {"type": "number"},
                },
                "required": ["lat", "lon"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_disease_risk_hint",
            "description": "Compute a rule-based fungal/disease weather risk indicator (not a diagnosis) from crop, humidity, temperature, and rainfall.",
            "parameters": {
                "type": "object",
                "properties": {
                    "crop": {"type": "string"},
                    "humidity": {"type": "number"},
                    "temperature": {"type": "number"},
                    "rainfall": {"type": "number"},
                },
                "required": ["crop", "humidity", "temperature", "rainfall"],
            },
        },
    },
]


def execute_tool(name: str, arguments_json: str) -> str:
    """Dispatch a Groq tool call to the matching local Python function."""
    try:
        args = json.loads(arguments_json or "{}")
    except json.JSONDecodeError:
        args = {}

    if name == "geocode_location":
        res = geocode_location(str(args.get("place", "")))
    elif name == "get_weather_forecast":
        res = get_weather_forecast(
            float(args.get("lat", 12.9716)),
            float(args.get("lon", 77.5946)),
            int(args.get("days", 3)),
        )
    elif name == "get_spray_window":
        res = get_spray_window(
            float(args.get("lat", 12.9716)),
            float(args.get("lon", 77.5946)),
        )
    elif name == "get_disease_risk_hint":
        res = get_disease_risk_hint(
            str(args.get("crop", "")),
            float(args.get("humidity", 70)),
            float(args.get("temperature", 26)),
            float(args.get("rainfall", 0)),
        )
    else:
        res = {"error": f"Unknown tool: {name}"}

    return json.dumps(res, ensure_ascii=False)


def fetch_district_weather_bundle(district: str, crop: str) -> dict[str, Any]:
    """
    Directly look up district coordinates and fetch forecast, spray window,
    and rule-based disease risk hint (cached 10 min per district).
    """
    info = get_district_coords(district) or {
        "name": district,
        "lat": 12.9716,
        "lon": 77.5946,
    }
    lat = float(info["lat"])
    lon = float(info["lon"])

    with ThreadPoolExecutor(max_workers=2) as pool:
        f_future = pool.submit(get_weather_forecast, lat, lon, 3)
        s_future = pool.submit(get_spray_window, lat, lon)
        forecast = f_future.result()
        spray_window = s_future.result()

    cur = forecast.get("current") or {}
    daily = forecast.get("daily") or []
    humidity = float(cur.get("humidity_pct") or forecast.get("avg_humidity_pct") or 70.0)
    temperature = float(cur.get("temperature_c") or 26.0)
    rainfall = float(
        cur.get("precipitation_mm")
        if cur.get("precipitation_mm") is not None
        else ((daily[0].get("rainfall_mm") if daily else 0.0) or 0.0)
    )
    disease_risk = get_disease_risk_hint(crop, humidity, temperature, rainfall)

    return {
        "district": info["name"],
        "lat": lat,
        "lon": lon,
        "forecast": forecast,
        "spray_window": spray_window,
        "disease_risk": disease_risk,
    }
