import asyncio
import time
import logging
from typing import Dict, List, Any

import requests

logger = logging.getLogger(__name__)

# --- КЭШ (5 минут) ---
_search_cache: Dict[str, Any] = {}
CACHE_TTL = 300


def _to_pairs(results) -> List[List[str]]:
    """Единый формат для main.py: [[name, price], ...].
    Принимает и словари {'name':..., 'price':...}, и уже готовые пары."""
    pairs: List[List[str]] = []
    for item in results or []:
        if isinstance(item, dict):
            pairs.append([str(item.get("name", "Неизвестный товар")),
                          str(item.get("price", "0"))])
        elif isinstance(item, (list, tuple)) and len(item) >= 2:
            pairs.append([str(item[0]), str(item[1])])
    return pairs


async def fetch_5ka(query: str) -> List[List[str]]:
    from pyaterochka import pyaterochka_search
    from config_reader import config

    limit = getattr(config, "pyaterochka_limit", 12)
    store = getattr(config, "pyaterochka_store", "384T")

    async def _do():
        loop = asyncio.get_running_loop()
        try:
            # новая версия pyaterochka.py (с весом и лимитом)
            return await loop.run_in_executor(
                None, lambda: pyaterochka_search(query, limit=limit, store=store))
        except TypeError:
            # старая версия pyaterochka.py (принимает только query)
            return await loop.run_in_executor(None, pyaterochka_search, query)

    try:
        pairs = _to_pairs(await asyncio.wait_for(_do(), timeout=6.0))
        logger.info(f"5ka: найдено {len(pairs)} товаров")
        return pairs
    except asyncio.TimeoutError:
        logger.warning("5ka: таймаут (4 сек), пропускаем")
        return []
    except Exception as e:
        logger.error(f"5ka ошибка: {e}")
        return []


async def fetch_magnit(query: str, store_code: str = "290053",
                       store_type: str = "1") -> List[List[str]]:
    async def _do():
        url = "https://magnit.ru/webgate/v2/goods/search"
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                          "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
            "Accept": "application/json",
            "Content-Type": "application/json",
            "X-Client-Name": "magnit",
            "Referer": "https://magnit.ru/",
        }
        payload = {
            "includeForAdults": True, "term": query,
            "pagination": {"offset": 0, "limit": 36},
            "sort": {"order": "desc", "type": "popularity"},
            "storeCode": store_code, "storeType": store_type, "catalogType": "1",
        }
        loop = asyncio.get_running_loop()
        response = await loop.run_in_executor(
            None, lambda: requests.post(url, headers=headers, json=payload, timeout=5))
        response.raise_for_status()
        data = response.json()
        results = []
        for item in data.get("items", [])[:36]:
            price_raw = str(item.get("price", "0"))
            try:
                price = f"{float(price_raw) / 100:.2f}"
            except ValueError:
                price = price_raw
            results.append([item.get("name", "Неизвестно"), price])
        return results

    try:
        pairs = _to_pairs(await asyncio.wait_for(_do(), timeout=6.0))
        logger.info(f"Magnit ({store_code}): найдено {len(pairs)} товаров")
        return pairs
    except asyncio.TimeoutError:
        logger.warning("Magnit: таймаут (6 сек), пропускаем")
        return []
    except Exception as e:
        logger.error(f"Magnit ошибка: {e}")
        return []


async def fetch_bristol(query: str) -> List[List[str]]:
    from bristol import bristol_search_async
    try:
        results = await asyncio.wait_for(bristol_search_async(query), timeout=7.0)
        pairs = _to_pairs(results)
        logger.info(f"Bristol: найдено {len(pairs)} товаров")
        return pairs
    except asyncio.TimeoutError:
        logger.warning("Bristol: таймаут (7 сек), пропускаем")
        return []
    except Exception as e:
        logger.error(f"Bristol ошибка: {e}")
        return []


async def fetch_maxi(query: str) -> List[List[str]]:
    from maxi import maxi_search

    async def _do():
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(None, maxi_search, query)

    try:
        pairs = _to_pairs(await asyncio.wait_for(_do(), timeout=6.0))
        logger.info(f"Maxi: найдено {len(pairs)} товаров")
        return pairs
    except asyncio.TimeoutError:
        logger.warning("Maxi: таймаут (6 сек), пропускаем")
        return []
    except Exception as e:
        logger.error(f"Maxi ошибка: {e}")
        return []


async def fetch_yandex(query: str, place: str) -> List[List[str]]:
    from yandex import yandex_search

    async def _do():
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(None, yandex_search, query, place)

    try:
        pairs = _to_pairs(await asyncio.wait_for(_do(), timeout=6.0))
        logger.info(f"Yandex ({place}): найдено {len(pairs)} товаров")
        return pairs
    except asyncio.TimeoutError:
        logger.warning(f"Yandex ({place}): таймаут (6 сек), пропускаем")
        return []
    except Exception as e:
        logger.error(f"Yandex ({place}) ошибка: {e}")
        return []


async def getAllDataAsync(search: str, user_id: int | None = None) -> Dict[str, List[List[str]]]:
    import locations
    from magnit_stores import store_type_param

    mg_code, mg_type = "290053", "1"
    if user_id is not None:
        chosen = locations.get_store(user_id, "magnit")
        if chosen:
            mg_code = chosen["code"]
            mg_type = store_type_param(mg_code, chosen["type_v2"])

    # ВАЖНО: магазин в ключе кэша, иначе пользователи получат чужие цены
    cache_key = f"{search.lower().strip()}|{mg_code}"
    cached = _search_cache.get(cache_key)
    if cached and time.time() - cached[1] < CACHE_TTL:
        logger.info(f"Кэш: возвращены данные для '{search}'")
        return cached[0]

    logger.info(f"Поиск: '{search}' (Магнит {mg_code})")

    tasks = [
        fetch_5ka(search),
        fetch_magnit(search, mg_code, mg_type),
        fetch_bristol(search),
        fetch_maxi(search),
        fetch_yandex(search, "lenta"),
    ]
    market_names = ["5ka", "magnit", "bristol", "maxi", "yandex_lenta"]

    try:
        results_list = await asyncio.wait_for(
            asyncio.gather(*tasks, return_exceptions=True), timeout=8.0)
    except asyncio.TimeoutError:
        logger.warning("Общий таймаут сбора данных (8 сек)")
        results_list = [Exception("Общий таймаут")] * len(tasks)

    market_returns: Dict[str, List[List[str]]] = {}
    for i, result in enumerate(results_list):
        name = market_names[i]
        if isinstance(result, Exception):
            logger.error(f"Сбой {name}: {result}")
            market_returns[name] = []
        else:
            market_returns[name] = result

    _search_cache[cache_key] = (market_returns, time.time())
    return market_returns