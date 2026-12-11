import json
import logging
import os
import time

import requests

from geo import haversine, radius_to_bbox

logger = logging.getLogger(__name__)

DETAIL_URL = "https://magnit.ru/webgate/v1/stores-facade/search/detail"
GOODS_URL = "https://magnit.ru/webgate/v2/goods/search"

STORE_TYPES_V2 = ["MM", "GM", "ME", "MC", "MM_MINI", "ZARYAD"]
RADII = (800, 1500, 3000, 5000, 10000)

# Подтверждено из HAR: MM -> shopType=1
TYPE_MAP = {"MM": "1"}
TYPE_CACHE_FILE = "magnit_type_cache.json"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
    "Accept": "application/json",
    "Content-Type": "application/json",
    "X-Client-Name": "magnit",
    "Referer": "https://magnit.ru/",
    "Origin": "https://magnit.ru",
}


def _load_type_cache() -> dict:
    if os.path.exists(TYPE_CACHE_FILE):
        try:
            with open(TYPE_CACHE_FILE, encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {}
    return {}


def _save_type_cache(cache: dict):
    try:
        with open(TYPE_CACHE_FILE, "w", encoding="utf-8") as f:
            json.dump(cache, f, ensure_ascii=False, indent=2)
    except Exception as e:
        logger.warning(f"magnit_stores: не удалось сохранить кэш типов: {e}")


def _post_detail(lat: float, lon: float, radius_m: float) -> list:
    box = radius_to_bbox(lat, lon, radius_m)
    payload = {
        "filters": {
            "geo": {
                "typeName": "box",
                "leftTopPoint": {"latitude": box["lat_max"],
                                 "longitude": box["lon_min"]},
                "rightBottomPoint": {"latitude": box["lat_min"],
                                     "longitude": box["lon_max"]},
            },
            "storeTypeListV2": STORE_TYPES_V2,
        },
        "pagination": {"offset": 0, "size": 50},
        "sorting": {"sortBy": "SORT_BY_CITY", "sortType": "SORT_TYPE_ASC"},
    }
    resp = requests.post(DETAIL_URL, headers=HEADERS, json=payload, timeout=6)
    resp.raise_for_status()
    return resp.json().get("data") or []


def find_stores(lat: float, lon: float, radius_m: float | None = None,
                pickup_only: bool = True, limit: int = 10) -> list:
    """Ближайшие магазины Магнита. Радиус расширяется, пока выдача пуста."""
    radii = (radius_m,) if radius_m else RADII
    for r in radii:
        try:
            raw = _post_detail(lat, lon, r)
        except Exception as e:
            logger.error(f"magnit_stores: запрос не удался (r={r}): {e}")
            return []

        stores = []
        for s in raw:
            if not s.get("isActive") or s.get("status") != "STATUS_ACTIVE":
                continue
            if pickup_only and "DELIVERY_TYPE_PICKUP" not in (s.get("deliveryTypeList") or []):
                continue
            c = s.get("coordinates") or {}
            slat, slon = c.get("latitude"), c.get("longitude")
            if slat is None or slon is None:
                continue
            dist = haversine(lat, lon, slat, slon)
            if dist > r:
                continue
            ext = s.get("externalId") or {}
            stores.append({
                "code": str(ext.get("storeCode", "")),
                "type_v2": s.get("storeTypeV2") or "MM",
                "address": s.get("address") or "адрес не указан",
                "lat": slat, "lon": slon,
                "distance_m": round(dist),
                "is_24h": _is_24h(s),
            })

        if stores:
            stores.sort(key=lambda x: x["distance_m"])
            logger.info(f"magnit_stores: найдено {len(stores)} магазинов в радиусе {r} м")
            return stores[:limit]
        logger.info(f"magnit_stores: в радиусе {r} м пусто, расширяю")
    return []


def _is_24h(store: dict) -> bool:
    for t in store.get("timetableList") or []:
        if t.get("key") == "WORKING_TIMETABLE_TYPE_STORE":
            return bool((t.get("value") or {}).get("is24hOpen"))
    return False


def _probe_store_type(store_code: str, candidate: str) -> bool:
    """Проверяем, отдаёт ли товарный API товары при таком storeType."""
    payload = {
        "includeForAdults": True, "term": "молоко",
        "pagination": {"offset": 0, "limit": 1},
        "sort": {"order": "desc", "type": "popularity"},
        "storeCode": store_code, "storeType": candidate, "catalogType": "1",
    }
    try:
        resp = requests.post(GOODS_URL, headers=HEADERS, json=payload, timeout=5)
        if resp.status_code != 200:
            return False
        return bool(resp.json().get("items"))
    except Exception:
        return False


def store_type_param(store_code: str, type_v2: str) -> str:
    """MM известен. Для остальных типов один раз калибруемся и кэшируем."""
    if type_v2 in TYPE_MAP:
        return TYPE_MAP[type_v2]

    cache = _load_type_cache()
    if type_v2 in cache:
        return cache[type_v2]

    for candidate in ("1", "2", "3", "4", "5", "6", "7", "8"):
        if _probe_store_type(store_code, candidate):
            cache[type_v2] = candidate
            _save_type_cache(cache)
            logger.info(f"magnit_stores: тип {type_v2} -> storeType={candidate}")
            return candidate

    logger.warning(f"magnit_stores: не удалось определить storeType для {type_v2}, "
                   f"использую '1'")
    return "1"


def format_store(s: dict) -> str:
    dist = s["distance_m"]
    d = f"{dist} м" if dist < 1000 else f"{dist / 1000:.1f} км"
    hours = " · 24ч" if s.get("is_24h") else ""
    return f"{s['address']} — {d}{hours}"