import asyncio
import time
import logging
from typing import Dict, List, Any
import requests
from curl_cffi import requests as curl_requests

logger = logging.getLogger(__name__)

# --- НАСТРОЙКИ КЭШИРОВАНИЯ ---
_search_cache = {}
CACHE_TTL = 300  # Время жизни кэша в секундах (5 минут)


def get_from_cache(query: str) -> Any:
    cache_key = query.lower().strip()
    if cache_key in _search_cache:
        data, timestamp = _search_cache[cache_key]
        if time.time() - timestamp < CACHE_TTL:
            return data
    return None


def save_to_cache(query: str, data: Any):
    cache_key = query.lower().strip()
    _search_cache[cache_key] = (data, time.time())
    now = time.time()
    for key in list(_search_cache.keys()):
        if now - _search_cache[key][1] >= CACHE_TTL:
            del _search_cache[key]


# --- ФУНКЦИИ ПОЛУЧЕНИЯ ДАННЫХ ---

async def fetch_5ka(query: str) -> List[List[str]]:
    from pyaterochka import pyaterochka_search
    try:
        loop = asyncio.get_event_loop()
        # АБСОЛЮТНЫЙ ТАЙМАУТ 4.0 СЕКУНДЫ.
        # Если pyaterochka_search не вернет результат за 4 сек, мы прерываем её и идем дальше.
        results = await asyncio.wait_for(
            loop.run_in_executor(None, pyaterochka_search, query),
            timeout=4.0
        )
        logger.info(f"5ka: найдено {len(results)} товаров")
        return [[item["name"], str(item["price"])] for item in results]
    except asyncio.TimeoutError:
        logger.warning("5ka: превышен лимит времени (4 сек), пропускаем магазин")
        return []
    except Exception as e:
        logger.error(f"5ka ошибка: {e}")
        return []


async def fetch_magnit(query: str) -> List[List[str]]:
    url = "https://magnit.ru/webgate/v2/goods/search"
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36',
        'Accept': 'application/json',
        'Content-Type': 'application/json',
        'X-Client-Name': 'magnit'
    }
    payload = {
        "includeForAdults": True,
        "term": query,
        "pagination": {"offset": 0, "limit": 36},
        "sort": {"order": "desc", "type": "popularity"},
        "storeCode": "290053",
        "storeType": "1",
        "catalogType": "1"
    }
    try:
        loop = asyncio.get_event_loop()
        response = await loop.run_in_executor(None,
                                              lambda: requests.post(url, headers=headers, json=payload, timeout=10))
        response.raise_for_status()
        data = response.json()
        results = []
        for item in data.get('items', [])[:36]:
            price_raw = str(item.get('price', '0'))
            try:
                price = f"{float(price_raw) / 100:.2f}"
            except ValueError:
                price = price_raw
            results.append([item.get('name', 'Неизвестно'), price])
        return results
    except Exception as e:
        logger.error(f"Magnit ошибка: {e}")
        return []


async def fetch_bristol(query: str) -> List[List[str]]:
    from bristol import bristol_search
    try:
        loop = asyncio.get_event_loop()
        results = await loop.run_in_executor(None, bristol_search, query)
        logger.info(f"Bristol: найдено {len(results)} товаров")
        return [[item["name"], str(item["price"])] for item in results]
    except Exception as e:
        logger.error(f"Bristol ошибка: {e}", exc_info=True)
        return []


async def fetch_maxi(query: str) -> List[List[str]]:
    from maxi import maxi_search
    try:
        loop = asyncio.get_event_loop()
        results = await loop.run_in_executor(None, maxi_search, query)
        logger.info(f"Maxi: найдено {len(results)} товаров")
        return [[item["name"], str(item["price"])] for item in results]
    except Exception as e:
        logger.error(f"Maxi ошибка: {e}", exc_info=True)
        return []


async def fetch_yandex(query: str, place: str) -> List[List[str]]:
    from yandex import yandex_search
    try:
        loop = asyncio.get_event_loop()
        results = await loop.run_in_executor(None, yandex_search, query, place)
        logger.info(f"Yandex ({place}): найдено {len(results)} товаров")
        return [[item["name"], str(item["price"])] for item in results]
    except Exception as e:
        logger.error(f"Yandex ({place}) ошибка: {e}", exc_info=True)
        return []


# --- ОСНОВНАЯ ФУНКЦИЯ АГРЕГАЦИИ ---

async def getAllDataAsync(search: str) -> Dict[str, List[List[str]]]:
    logger.info(f"Поиск: выполняется новый запрос для '{search}'")

    tasks = [
        fetch_5ka(search),
        fetch_magnit(search),
        fetch_bristol(search),
        fetch_maxi(search),
        fetch_yandex(search, "magnit_sem"),
        fetch_yandex(search, "lenta"),
    ]
    market_names = ['5ka', 'magnit', 'bristol', 'maxi', 'yandex_magnit_sem', 'yandex_lenta']

    # Параллельный запуск. Ошибка в одном НЕ ломает остальные.
    results_list = await asyncio.gather(*tasks, return_exceptions=True)

    market_returns = {}
    for i, result in enumerate(results_list):
        name = market_names[i]
        if isinstance(result, Exception):
            logger.error(f"Сбой при получении данных из {name}: {result}")
            market_returns[name] = []
        else:
            market_returns[name] = result

    return market_returns