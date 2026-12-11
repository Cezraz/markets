import json
import logging
import os
import threading

logger = logging.getLogger(__name__)

FILE = "user_locations.json"
_lock = threading.Lock()


def _load() -> dict:
    if os.path.exists(FILE):
        try:
            with open(FILE, encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {}
    return {}


def _save(data: dict):
    try:
        with open(FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except Exception as e:
        logger.warning(f"locations: не удалось сохранить: {e}")


def set_address(user_id: int, address: str, lat: float, lon: float):
    with _lock:
        data = _load()
        u = data.setdefault(str(user_id), {})
        u["address"] = address
        u["lat"] = lat
        u["lon"] = lon
        u["stores"] = {}          # смена адреса сбрасывает выбор магазинов
        _save(data)


def get(user_id: int) -> dict | None:
    return _load().get(str(user_id))


def set_store(user_id: int, network: str, code: str, type_v2: str, address: str):
    with _lock:
        data = _load()
        u = data.setdefault(str(user_id), {})
        u.setdefault("stores", {})[network] = {
            "code": code, "type_v2": type_v2, "address": address}
        _save(data)


def get_store(user_id: int, network: str) -> dict | None:
    u = get(user_id) or {}
    return (u.get("stores") or {}).get(network)