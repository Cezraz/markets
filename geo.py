import json
import logging
import math
import os
import time

import requests

logger = logging.getLogger(__name__)

CACHE_FILE = "geo_cache.json"
CACHE_TTL = 30 * 24 * 3600  # адреса не меняются, кэш на месяц
R = 6371000  # радиус Земли, м


def _load_cache() -> dict:
    if os.path.exists(CACHE_FILE):
        try:
            with open(CACHE_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {}
    return {}


def _save_cache(cache: dict):
    try:
        with open(CACHE_FILE, "w", encoding="utf-8") as f:
            json.dump(cache, f, ensure_ascii=False, indent=2)
    except Exception as e:
        logger.warning(f"geo: не удалось сохранить кэш: {e}")


def haversine(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Расстояние между точками в метрах."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * R * math.asin(math.sqrt(a))


def radius_to_bbox(lat: float, lon: float, radius_m: float) -> dict:
    """Если API магазинов принимает границы карты, а не центр+радиус."""
    dlat = radius_m / 111320.0
    dlon = radius_m / (111320.0 * max(math.cos(math.radians(lat)), 0.01))
    return {
        "lat_min": lat - dlat, "lat_max": lat + dlat,
        "lon_min": lon - dlon, "lon_max": lon + dlon,
    }


def _geocode_yandex(address: str, api_key: str):
    resp = requests.get(
        "https://geocode-maps.yandex.ru/1.x/",
        params={"apikey": api_key, "geocode": address,
                "format": "json", "results": 1},
        timeout=8,
    )
    resp.raise_for_status()
    members = (resp.json()["response"]["GeoObjectCollection"]
               ["featureMember"])
    if not members:
        return None
    obj = members[0]["GeoObject"]
    lon, lat = map(float, obj["Point"]["pos"].split())
    return {"lat": lat, "lon": lon,
            "display_name": obj["metaDataProperty"]["GeocoderMetaData"]["text"]}


def _geocode_osm(address: str):
    resp = requests.get(
        "https://nominatim.openstreetmap.org/search",
        params={"q": address, "format": "json", "limit": 1, "countrycodes": "ru"},
        headers={"User-Agent": "market-price-bot/1.0 (student project)"},
        timeout=8,
    )
    resp.raise_for_status()
    data = resp.json()
    if not data:
        return None
    return {"lat": float(data[0]["lat"]), "lon": float(data[0]["lon"]),
            "display_name": data[0]["display_name"]}


def resolve_address(address: str, yandex_api_key: str | None = None):
    """Адрес -> {lat, lon, display_name}. С кэшем и фолбэком на OSM."""
    key = address.strip().lower()
    cache = _load_cache()
    hit = cache.get(key)
    if hit and time.time() - hit["ts"] < CACHE_TTL:
        return hit["data"]

    result = None
    if yandex_api_key:
        try:
            result = _geocode_yandex(address, yandex_api_key)
        except Exception as e:
            logger.warning(f"geo: Яндекс-геокодер недоступен: {e}")
    if result is None:
        try:
            result = _geocode_osm(address)
        except Exception as e:
            logger.error(f"geo: OSM-геокодер недоступен: {e}")

    if result:
        cache[key] = {"ts": time.time(), "data": result}
        _save_cache(cache)
        logger.info(f"geo: '{address}' -> {result['lat']:.5f}, {result['lon']:.5f}")
    return result