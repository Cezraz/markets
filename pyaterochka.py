import logging
from curl_cffi import requests as curl_requests

logger = logging.getLogger(__name__)


def pyaterochka_search(query: str):
    url = "https://5d.5ka.ru/api/catalog/v3/stores/384T/search"

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:159.0) Gecko/20100101 Firefox/159.0",
        "Accept": "application/json, text/plain, */*",
        "Referer": "https://5ka.ru/",
        "Origin": "https://5ka.ru",
        "X-DEVICE-ID": "f9869ab9-08f2-4f03-9d1b-dcbdac8bff03",
        "X-APP-VERSION": "0.1.1.dev",
        "X-PLATFORM": "webapp",
        "X-TENANT-ID": "TC5",
        "x-capabilities": "tenant=ts5;clientVersion=0.1.1;timezone=+3;OS=webapp/;teamId=x5m;",
    }

    params = {
        "mode": "delivery",
        "include_restrict": "true",
        "q": query,
        "limit": "12"
    }

    try:
        # ЖЕСТКИЙ таймаут 3.0 секунды. Если сеть виснет, мы прервем это немедленно.
        response = curl_requests.get(url, headers=headers, params=params, timeout=3.0, impersonate="chrome124")

        if response.status_code != 200:
            return []

        data = response.json()
        results = []
        for item in data.get("products", [])[:12]:
            prices = item.get("prices", {})
            price = prices.get("cpd_promo_price") or prices.get("discount") or prices.get("regular", "0")
            results.append({
                "name": item.get("name", "Неизвестный товар"),
                "price": str(price)
            })
        return results

    except Exception:
        # Ловим ЛЮБУЮ ошибку (таймаут, 403, разрыв сети) и молча возвращаем пустоту
        return []