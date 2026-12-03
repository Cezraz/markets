import logging
import re
import threading
import time

from curl_cffi import requests as curl_requests

logger = logging.getLogger(__name__)

_WEIGHT_IN_NAME = re.compile(r"\d+[.,]?\d*\s*(кг|г|мл|л|шт)\b", re.IGNORECASE)


def _format_package(raw: str) -> str:
    return re.sub(r"(\d)([а-яa-z])", r"\1 \2", raw.strip(), flags=re.IGNORECASE)


def _build_display_name(item: dict) -> str:
    name = (item.get("name") or "Неизвестный товар").strip()
    if not _WEIGHT_IN_NAME.search(name):
        uom = (item.get("uom") or "").strip()
        suffix = ""
        if uom == "кг":
            try:
                step = float(item.get("step") or 0)
                if step > 0:
                    suffix = f"{step:g} {uom}"
            except (TypeError, ValueError):
                pass
        if not suffix:
            suffix = item.get("package_quantity") or ""
            if not suffix:
                clar = item.get("property_clarification") or ""
                if clar and not clar.lower().startswith("цена"):
                    suffix = clar
        if suffix:
            name = f"{name} {_format_package(str(suffix))}"
    unit = (item.get("price_unit_label") or "").strip()
    if unit:
        name = f"{name} (цена за 1 {unit})"
    return name


class PyaterochkaScraper:
    def __init__(self):
        self._session = None
        self._lock = threading.Lock()
        self._last_call = 0.0
        self._min_interval = 4.0  # пауза между API-запросами, чтобы не дразнить антифрод

    def _new_session(self):
        s = curl_requests.Session(impersonate="chrome124")
        s.headers.update({
            # UA и sec-ch-ua СОГЛАСОВАНЫ с impersonate=chrome124 (раньше был Firefox — рассинхрон)
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                          "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
            "Accept": "application/json, text/plain, */*",
            "Accept-Language": "ru-RU,ru;q=0.9,en-US;q=0.8,en;q=0.7",
            "Referer": "https://5ka.ru/",
            "Origin": "https://5ka.ru",
            "X-DEVICE-ID": "f9869ab9-08f2-4f03-9d1b-dcbdac8bff03",
            "X-APP-VERSION": "0.1.1.dev",
            "X-PLATFORM": "webapp",
            "X-TENANT-ID": "TC5",
            "x-capabilities": "tenant=ts5;clientVersion=0.1.1;timezone=+3;OS=webapp/;teamId=x5m;",
            "x-catalog-include-weight-in-name": "true",
            "sec-ch-ua": '"Not/A)Brand";v="8", "Chromium";v="124", "Google Chrome";v="124"',
            "sec-ch-ua-mobile": "?0",
            "sec-ch-ua-platform": '"Windows"',
            "sec-fetch-dest": "empty",
            "sec-fetch-mode": "cors",
            "sec-fetch-site": "same-site",
        })
        return s

    def _warmup(self):
        """Свежая сессия + визит на сайт, чтобы собрать серверные cookies."""
        self._session = self._new_session()
        try:
            self._session.get("https://5ka.ru/", timeout=5)
            self._session.get("https://5ka.ru/api/authV2/session/", timeout=5)
        except Exception as e:
            logger.warning(f"5ka: прогрев частичный: {e}")

    def search(self, query: str, limit: int = 12, store: str = "384T"):
        with self._lock:
            # троттлинг: не чаще одного API-запроса в _min_interval секунд
            delta = time.time() - self._last_call
            if 0 <= delta < self._min_interval:
                time.sleep(self._min_interval - delta)

            if self._session is None:
                self._warmup()

            url = f"https://5d.5ka.ru/api/catalog/v3/stores/{store}/search"
            params = {
                "mode": "delivery",
                "include_restrict": "true",
                "q": query,
                "limit": str(limit),
            }

            for attempt in (1, 2):
                self._last_call = time.time()
                try:
                    resp = self._session.get(url, params=params, timeout=3.0)
                except Exception as e:
                    logger.warning(f"5ka: сеть: {e}")
                    return []

                if resp.status_code == 200:
                    data = resp.json()
                    results = []
                    for item in data.get("products", [])[:limit]:
                        prices = item.get("prices", {})
                        price = (prices.get("cpd_promo_price") or prices.get("discount")
                                 or prices.get("regular", "0"))
                        results.append({"name": _build_display_name(item),
                                        "price": str(price)})
                    return results

                if resp.status_code == 403 and attempt == 1:
                    logger.warning("5ka: 403, обновляю сессию и повторяю")
                    self._warmup()
                    time.sleep(0.8)
                    continue

                logger.warning(f"5ka вернул статус {resp.status_code}")
                return []
            return []


_scraper = PyaterochkaScraper()


def pyaterochka_search(query: str, limit: int = 12, store: str = "384T"):
    return _scraper.search(query, limit=limit, store=store)