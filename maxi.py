import requests
import logging

logger = logging.getLogger(__name__)


def maxi_search(query: str):
    """
    Простой GET-запрос к API maxi.today
    """
    url = "https://maxi.today/api/v4/delivery-web/product/list"

    params = {
        'q': query,
        'filter_offer': 'false',
        'city_code': 'arhangelsk',
        'sort': 'POPULAR',
        'page_number': '0',
        'page_size': '24'
    }

    headers = {
        'Accept': 'application/json',
        'Accept-Language': 'ru-RU,ru;q=0.9,en-US;q=0.8,en;q=0.7',
        'Referer': 'https://maxi-retail.ru/',
        'Origin': 'https://maxi-retail.ru',
        'ApplicationVersion': '26.20.0',
        'PlatformName': 'WEB',
        'CityCode': 'arhangelsk',
    }

    cookies = {
        'city': 'arhangelsk'
    }

    try:
        session = requests.Session()
        response = session.get(url, headers=headers, params=params, cookies=cookies, timeout=10)
        response.raise_for_status()

        data = response.json()

        # ВАЖНО: response - это СПИСОК товаров, а не словарь!
        products = data.get('response', [])

        results = []
        for item in products:
            name = item.get('name', '')
            # Цена может быть в разных полях
            price = (item.get('price_with_discount') or
                     item.get('sale_price') or
                     item.get('price') or
                     item.get('regular_price', 0))

            if name and price:
                results.append({
                    'name': name,
                    'price': str(price)[:-2]+".99"
                })

        logger.info(f"Maxi: найдено {len(results)} товаров")
        return results

    except Exception as e:
        logger.error(f"Maxi ошибка: {e}")
        return []