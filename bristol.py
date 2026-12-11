import asyncio
import base64
import json
import logging
import os
import time
from urllib.parse import quote, unquote_plus

import undetected_chromedriver as uc
from selenium.webdriver.common.by import By

from config_reader import config
from urllib.parse import urlparse, parse_qs

import re
import shutil
import sys


def _chrome_major_version() -> int | None:
    """Мажор установленной Chrome из реестра Windows."""
    if sys.platform == "win32":
        import winreg
        for hive, path in (
            (winreg.HKEY_CURRENT_USER, r"Software\Google\Chrome\BLBeacon"),
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Google\Chrome\BLBeacon"),
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Google\Chrome\BLBeacon"),
        ):
            try:
                with winreg.OpenKey(hive, path) as k:
                    ver, _ = winreg.QueryValueEx(k, "version")
                    return int(str(ver).split(".")[0])
            except OSError:
                continue
    return None

logger = logging.getLogger(__name__)

API_MARK = "api.mobile.bristol.ru/api/v3/products/search"
PROFILE_DIR = os.path.abspath("bristol_uc_profile")



class BristolScraper:
    def __init__(self):
        self._driver = None
        self._lock = asyncio.Lock()

    def _build_driver(self):
        opts = uc.ChromeOptions()
        opts.add_argument(f"--user-data-dir={PROFILE_DIR}")
        opts.add_argument("--no-sandbox")
        opts.add_argument("--disable-dev-shm-usage")
        opts.page_load_strategy = "eager"
        opts.set_capability("goog:loggingPrefs", {"performance": "ALL"})

        kwargs = dict(options=opts, headless=config.bristol_headless,
                      use_subprocess=True)
        major = _chrome_major_version()
        if major:
            kwargs["version_main"] = major  # драйвер строго под наш Chrome

        try:
            return uc.Chrome(**kwargs)
        except Exception as e:
            msg = str(e)
            if "This version of ChromeDriver only supports" not in msg:
                raise
            # Самолечение: берём версию браузера прямо из текста ошибки,
            # сносим старый пропатченный драйвер и пробуем ещё раз.
            m = re.search(r"Current browser version is (\d+)", msg)
            if m:
                kwargs["version_main"] = int(m.group(1))
            logger.warning("Bristol: конфликт версий драйвера — чищу кэш UC "
                           f"и повторяю (version_main={kwargs.get('version_main')})")
            if sys.platform == "win32":
                cache_dir = os.path.join(os.getenv("APPDATA", ""),
                                         "undetected_chromedriver")
                shutil.rmtree(cache_dir, ignore_errors=True)
            return uc.Chrome(**kwargs)

    def _dismiss_modals(self):
        for text in ("Принять", "Да, оставить", "Да"):
            try:
                for b in self._driver.find_elements(
                        By.XPATH, f"//button[normalize-space()='{text}']"):
                    if b.is_displayed():
                        b.click()
                        time.sleep(0.3)
            except Exception:
                pass

    def _is_blocked(self):
        try:
            return "403" in (self._driver.title or "")
        except Exception:
            return False

    def _capture_api(self, query: str, timeout: float):
        deadline = time.time() + timeout
        target = f"query={query}"
        pending = []
        while time.time() < deadline:
            try:
                entries = self._driver.get_log("performance")
            except Exception:
                entries = []
            for entry in entries:
                try:
                    msg = json.loads(entry["message"])["message"]
                except Exception:
                    continue
                if msg.get("method") != "Network.responseReceived":
                    continue
                resp = msg["params"]["response"]
                url = resp.get("url", "")
                if API_MARK not in url or target not in unquote_plus(url):
                    continue
                self._log_shop(url)
                if resp.get("status") != 200:
                    logger.warning(f"Bristol: API вернул статус {resp.get('status')}")
                    return None
                pending.append(msg["params"]["requestId"])
            for rid in list(pending):
                try:
                    body = self._driver.execute_cdp_cmd(
                        "Network.getResponseBody", {"requestId": rid})
                    raw = body.get("body", "")
                    if body.get("base64Encoded"):
                        raw = base64.b64decode(raw).decode("utf-8")
                    return json.loads(raw)
                except Exception:
                    continue
            time.sleep(0.3)
        return None

    def _save_debug(self):
        try:
            self._driver.save_screenshot("bristol_debug_search.png")
            logger.info(f"Bristol: скриншот | title={self._driver.title!r} | "
                        f"url={self._driver.current_url}")
        except Exception:
            pass

    def _log_shop(self, url: str):
        try:
            q = parse_qs(urlparse(url).query)
            shop = q.get("shop_number", ["?"])[0]
            community = q.get("community_id", ["?"])[0]
            if shop == getattr(self, "_last_shop", None):
                return
            self._last_shop = shop
            expected = getattr(config, "bristol_shop_number", None)
            if expected and shop != expected:
                logger.warning(
                    f"Bristol: магазин {shop} ≠ ожидаемый {expected}. "
                    f"Выбери нужный магазин в окне браузера — профиль запомнит выбор.")
            else:
                logger.info(f"Bristol: магазин в запросе = {shop} "
                            f"(community_id={community})")
        except Exception:
            pass

    async def warmup(self):
        async with self._lock:
            loop = asyncio.get_running_loop()
            await loop.run_in_executor(None, self._warmup_sync)

    def _warmup_sync(self):
        try:
            if self._driver is None:
                self._driver = self._build_driver()
                logger.info(f"Bristol: UC-браузер запущен "
                            f"(headless={config.bristol_headless})")

            # Заходим на корень, чтобы получить доступ к localStorage домена
            self._driver.get("https://bristol.ru/")
            self._dismiss_modals()
            self._driver.execute_script(
                "localStorage.setItem('is_first_visit','false');"
                "localStorage.setItem('isUserOver18','true');")

            url = "https://bristol.ru/search?s=" + quote("молоко")
            self._driver.get(url)
            for attempt in range(3):
                self._dismiss_modals()
                data = self._capture_api("молоко", timeout=8.0)
                if data is not None:
                    n = len(data.get("promo_products") or data.get("products") or [])
                    logger.info(f"Bristol: прогрев завершён, API отдал {n} товаров")
                    return
                if self._is_blocked():
                    logger.warning(f"Bristol: 403, перезагрузка "
                                   f"(попытка {attempt + 1}/3)...")
                    time.sleep(2)
                    self._driver.get(url)
                else:
                    break
            self._save_debug()
            logger.warning("Bristol: прогрев не получил ответ API — смотри скриншот")
        except Exception as e:
            logger.warning(f"Bristol: прогрев не удался: {e}")

    async def search(self, query: str, limit: int = 24):
        async with self._lock:
            loop = asyncio.get_running_loop()
            return await loop.run_in_executor(None, self._search_sync, query, limit)

    def _search_sync(self, query: str, limit: int):
        try:
            if self._driver is None:
                self._driver = self._build_driver()
            url = "https://bristol.ru/search?s=" + quote(query)
            self._driver.get(url)
            self._dismiss_modals()
            data = self._capture_api(query, timeout=4.0)
            if data is None and self._is_blocked():
                self._driver.get(url)  # вторая попытка после челленджа
                self._dismiss_modals()
                data = self._capture_api(query, timeout=3.0)
            if data is None:
                self._save_debug()
                logger.warning("Bristol: ответ API не перехвачен — смотри скриншот")
                return []
            results = self._parse(data, limit)
            logger.info(f"Bristol: найдено {len(results)} товаров (API)")
            return results
        except Exception as e:
            logger.warning(f"Bristol: ошибка поиска: {e}")
            return []

    @staticmethod
    def _parse(data: dict, limit: int):
        items = data.get("promo_products") or data.get("products") or []
        results = []
        for item in items[:limit]:
            prices = item.get("prices") or {}
            ptype = str(prices.get("type", "one_price"))
            if ptype == "one_price":
                price = prices.get("regular_price")
            elif "show_where_to_buy" in ptype:
                price = prices.get("show_where_to_buy_price")
            else:
                price = prices.get("promo_price") or prices.get("regular_price")
            if price is None:
                price = item.get("price")
            name = item.get("name")
            if name and price is not None:
                results.append({"name": name, "price": str(price)})
        return results

    async def close(self):
        if self._driver:
            try:
                self._driver.quit()
            except Exception:
                pass
            self._driver = None


bristol_scraper = BristolScraper()


async def bristol_search_async(query: str):
    return await bristol_scraper.search(query)