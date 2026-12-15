#!/usr/bin/env python3
"""
ClearCast - Ad-Free Hyper-Granular Weather & Live Doppler Radar
Features Open-Meteo 15-minute precipitation steps, 14-day outlook & RainViewer Doppler Radar.
Port: 8101 (served via Tailscale HTTPS on port 8449)
"""

import os
import sys
import json
import time
import urllib.request
import urllib.parse
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
PORT = 8101
HOST = "127.0.0.1"

# Weather cache: 5 minutes TTL
WEATHER_CACHE = {}

def get_weather_data(lat, lon, days=14):
    days = min(max(int(days), 7), 28)
    cache_key = f"{round(lat, 2)}_{round(lon, 2)}_{days}"
    now = time.time()

    if cache_key in WEATHER_CACHE and (now - WEATHER_CACHE[cache_key]["ts"]) < 300:
        return WEATHER_CACHE[cache_key]["data"]

    # 1. Fetch Open-Meteo
    om_url = (
        f"https://api.open-meteo.com/v1/forecast?latitude={lat}&longitude={lon}"
        f"&current=temperature_2m,relative_humidity_2m,apparent_temperature,is_day,precipitation,weather_code,cloud_cover,pressure_msl,surface_pressure,wind_speed_10m,wind_direction_10m,wind_gusts_10m"
        f"&minutely_15=precipitation,weather_code"
        f"&hourly=temperature_2m,precipitation_probability,precipitation,weather_code,wind_speed_10m,wind_direction_10m,relative_humidity_2m,dew_point_2m"
        f"&daily=weather_code,temperature_2m_max,temperature_2m_min,apparent_temperature_max,apparent_temperature_min,sunrise,sunset,precipitation_sum,precipitation_probability_max,wind_speed_10m_max"
        f"&temperature_unit=fahrenheit&wind_speed_unit=mph&precipitation_unit=inch&timezone=auto&forecast_days={days}"
    )

    result = {}
    try:
        req = urllib.request.Request(om_url, headers={"User-Agent": "ClearCastWeather/1.0"})
        with urllib.request.urlopen(req, timeout=6) as resp:
            result["forecast"] = json.loads(resp.read().decode("utf-8"))
    except Exception as e:
        print(f"[!] Open-Meteo error: {e}")
        result["forecast"] = None

    # 2. Fetch RainViewer live radar frames
    rv_url = "https://api.rainviewer.com/public/weather-maps.json"
    try:
        req2 = urllib.request.Request(rv_url, headers={"User-Agent": "ClearCastWeather/1.0"})
        with urllib.request.urlopen(req2, timeout=5) as resp:
            result["radar"] = json.loads(resp.read().decode("utf-8"))
    except Exception as e:
        print(f"[!] RainViewer error: {e}")
        result["radar"] = None

    WEATHER_CACHE[cache_key] = {
        "ts": now,
        "data": result
    }
    return result

class ClearCastRequestHandler(BaseHTTPRequestHandler):
    def end_headers(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Cache-Control", "no-cache, no-store, must-revalidate")
        self.send_header("Pragma", "no-cache")
        self.send_header("Expires", "0")
        super().end_headers()

    def do_OPTIONS(self):
        self.send_response(200)
        self.end_headers()

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path

        if path == "/api/reverse-geocode":
            qs = urllib.parse.parse_qs(parsed.query)
            lat = qs.get("lat", ["42.8778"])[0]
            lon = qs.get("lon", ["-85.8300"])[0]
            url = f"https://api.bigdatacloud.net/data/reverse-geocode-client?latitude={lat}&longitude={lon}&localityLanguage=en"
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "WeatherCellRadar/1.0"})
                with urllib.request.urlopen(req, timeout=5) as resp:
                    data = json.loads(resp.read().decode())
                    city = data.get("locality") or data.get("city") or "Georgetown Twp"
                    subdiv = data.get("principalSubdivisionCode", "US-MI")
                    state = subdiv.replace("US-", "") if "US-" in subdiv else "MI"
                    res_payload = {"status": "ok", "city": city, "state": state, "display_name": f"{city}, {state}"}
            except Exception as e:
                res_payload = {"status": "error", "city": "Ottawa County", "state": "MI", "display_name": "Georgetown Twp, MI"}
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps(res_payload).encode("utf-8"))
            return

        if path == "/api/radar-frames":
            # 14 frames: 6 past NEXRAD (-50m to LIVE) + 8 future HRRR (+15m to +120m)
            now = time.time()
            frames = [
                {"id": "past_50", "offset": -50, "label": "-50m", "type": "past", "url": "https://mesonet.agron.iastate.edu/cache/tile.py/1.0.0/nexrad-n0q-m50m/{z}/{x}/{y}.png", "time": now - 3000},
                {"id": "past_40", "offset": -40, "label": "-40m", "type": "past", "url": "https://mesonet.agron.iastate.edu/cache/tile.py/1.0.0/nexrad-n0q-m40m/{z}/{x}/{y}.png", "time": now - 2400},
                {"id": "past_30", "offset": -30, "label": "-30m", "type": "past", "url": "https://mesonet.agron.iastate.edu/cache/tile.py/1.0.0/nexrad-n0q-m30m/{z}/{x}/{y}.png", "time": now - 1800},
                {"id": "past_20", "offset": -20, "label": "-20m", "type": "past", "url": "https://mesonet.agron.iastate.edu/cache/tile.py/1.0.0/nexrad-n0q-m20m/{z}/{x}/{y}.png", "time": now - 1200},
                {"id": "past_10", "offset": -10, "label": "-10m", "type": "past", "url": "https://mesonet.agron.iastate.edu/cache/tile.py/1.0.0/nexrad-n0q-m10m/{z}/{x}/{y}.png", "time": now - 600},
                {"id": "live",    "offset": 0,   "label": "LIVE NOW", "type": "live", "url": "https://mesonet.agron.iastate.edu/cache/tile.py/1.0.0/nexrad-n0q/{z}/{x}/{y}.png", "time": now},
                {"id": "fut_15",  "offset": 15,  "label": "+15m", "type": "future", "url": "https://mesonet.agron.iastate.edu/cache/tile.py/1.0.0/hrrr::REFP-F0015-0/{z}/{x}/{y}.png", "time": now + 900},
                {"id": "fut_30",  "offset": 30,  "label": "+30m", "type": "future", "url": "https://mesonet.agron.iastate.edu/cache/tile.py/1.0.0/hrrr::REFP-F0030-0/{z}/{x}/{y}.png", "time": now + 1800},
                {"id": "fut_45",  "offset": 45,  "label": "+45m", "type": "future", "url": "https://mesonet.agron.iastate.edu/cache/tile.py/1.0.0/hrrr::REFP-F0045-0/{z}/{x}/{y}.png", "time": now + 2700},
                {"id": "fut_60",  "offset": 60,  "label": "+1h 00m", "type": "future", "url": "https://mesonet.agron.iastate.edu/cache/tile.py/1.0.0/hrrr::REFP-F0060-0/{z}/{x}/{y}.png", "time": now + 3600},
                {"id": "fut_75",  "offset": 75,  "label": "+1h 15m", "type": "future", "url": "https://mesonet.agron.iastate.edu/cache/tile.py/1.0.0/hrrr::REFP-F0075-0/{z}/{x}/{y}.png", "time": now + 4500},
                {"id": "fut_90",  "offset": 90,  "label": "+1h 30m", "type": "future", "url": "https://mesonet.agron.iastate.edu/cache/tile.py/1.0.0/hrrr::REFP-F0090-0/{z}/{x}/{y}.png", "time": now + 5400},
                {"id": "fut_105", "offset": 105, "label": "+1h 45m", "type": "future", "url": "https://mesonet.agron.iastate.edu/cache/tile.py/1.0.0/hrrr::REFP-F0105-0/{z}/{x}/{y}.png", "time": now + 6300},
                                {"id": "fut_120", "offset": 120, "label": "+2h 00m", "type": "future", "url": "https://mesonet.agron.iastate.edu/cache/tile.py/1.0.0/hrrr::REFP-F0120-0/{z}/{x}/{y}.png", "time": now + 7200},
                {"id": "fut_135", "offset": 135, "label": "+2h 15m", "type": "future", "url": "https://mesonet.agron.iastate.edu/cache/tile.py/1.0.0/hrrr::REFP-F0135-0/{z}/{x}/{y}.png", "time": now + 8100},
                {"id": "fut_150", "offset": 150, "label": "+2h 30m", "type": "future", "url": "https://mesonet.agron.iastate.edu/cache/tile.py/1.0.0/hrrr::REFP-F0150-0/{z}/{x}/{y}.png", "time": now + 9000},
                {"id": "fut_165", "offset": 165, "label": "+2h 45m", "type": "future", "url": "https://mesonet.agron.iastate.edu/cache/tile.py/1.0.0/hrrr::REFP-F0165-0/{z}/{x}/{y}.png", "time": now + 9900},
                {"id": "fut_180", "offset": 180, "label": "+3h 00m", "type": "future", "url": "https://mesonet.agron.iastate.edu/cache/tile.py/1.0.0/hrrr::REFP-F0180-0/{z}/{x}/{y}.png", "time": now + 10800}
            ]
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps({"status": "ok", "count": len(frames), "frames": frames}).encode("utf-8"))
            return

        if path == "/api/weather":
            qs = urllib.parse.parse_qs(parsed.query)
            lat = float(qs.get("lat", [42.8778])[0])
            lon = float(qs.get("lon", [-85.8300])[0])

            lon = float(qs.get("lon", [-85.8300])[0])
            days = int(qs.get("days", [14])[0])
            data = get_weather_data(lat, lon, days)
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps({"status": "ok", "data": data}).encode("utf-8"))
            return

        if path == "/api/health":
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps({"status": "running", "service": "ClearCast Weather", "port": PORT}).encode("utf-8"))
            return

        if path == "/" or path == "/index.html":
            file_path = STATIC_DIR / "index.html"
            if file_path.exists():
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                with open(file_path, "rb") as f:
                    self.wfile.write(f.read())
                return

        self.send_response(404)
        self.send_header("Content-Type", "text/plain")
        self.end_headers()
        self.wfile.write(b"Not Found")

if __name__ == "__main__":
    server = ThreadingHTTPServer((HOST, PORT), ClearCastRequestHandler)
    print(f"[*] ClearCast Server listening on http://{HOST}:{PORT}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    server.server_close()
