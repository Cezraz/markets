import requests
import logging

logger = logging.getLogger(__name__)

class YandexEdaScraper:
    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({
            'accept': 'application/json, text/plain, */*',
            'accept-language': 'ru',
            'content-type': 'application/json;charset=UTF-8',
            'origin': 'https://eda.yandex.ru',
            'referer': 'https://eda.yandex.ru/',
            'user-agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36',
            'x-app-version': '16.57.0',
            'x-platform': 'desktop_web',
        })
        self.session.cookies.update({
            'i': '3qkrkAc4SOM+mNfRtYyUYbIdtUxT/UqxXuNydj5N2IXKFujMSkLNT27e+Zfp4eoDgPyhmUjkWAA5Q93xqgGmdNwZCA8=',
            'yandexuid': '959768691721201902',
            'yp': '1721814036.szm.1:1280x1024:1280x863',
            'is_gdpr': '0',
            'PHPSESSID': '87bfc700f9014b0cb7863811fdbfbed9',
            '_yasc': '9pHotwxS7eneISgPeSAUPLhMouw/Vft8abwwSKuJ27oNvtfDsxP++hRRFxGttHwHPRZd',
        })
        self.place_mapping = {
            "magnit_sem": "magnit_semejnyj_celevaya_5sntj",
            "lenta": "lenta_vxtsi",
        }

    def search(self, query: str, place: str):
        api_place = self.place_mapping.get(place, "magnit_semejnyj_celevaya_5sntj")
        url = "https://eda.yandex.ru/api/v1/menu/search"
        payload = {
            'region_id': 1, 'place_slug': api_place, 'text': query,
            'location': {'lat': 64.52620651492634, 'lon': 40.60154645108283},
        }
        try:
            response = self.session.post(url, json=payload, timeout=5)
            response.raise_for_status()
            data = response.json()
            results = []
            blocks = data.get('blocks', [])
            if blocks and blocks[0].get('payload'):
                for item in blocks[0]['payload'].get('products', []):
                    name = item.get('name', 'Неизвестный товар').replace('×', '')
                    results.append({"name": name, "price": item.get('decimalPrice', '0')})
            return results
        except Exception as e:
            logger.error(f"Yandex.Eda ({place}) ошибка: {e}")
            return []

yandex_scraper = YandexEdaScraper()

def yandex_search(query: str, place: str):
    return yandex_scraper.search(query, place)