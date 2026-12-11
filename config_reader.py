from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import SecretStr


class Settings(BaseSettings):
    # Желательно вместо str использовать SecretStr
    # для конфиденциальных данных, например, токена бота
    bot_token: SecretStr
    proxy_url: str | None = None
    pyaterochka_limit: int = 12    # сколько товаров запрашивать
    pyaterochka_store: str = "384T"  # код магазина
    bristol_headless: bool = True
    bristol_shop_number: str = "f2585371-966a-11ee-b6df-00505684e1a4"
    yandex_geocoder_key: str | None = None

    # Начиная со второй версии pydantic, настройки класса настроек задаются
    # через model_config
    # В данном случае будет использоваться файла .env, который будет прочитан
    # с кодировкой UTF-8
    model_config = SettingsConfigDict(env_file='.env', env_file_encoding='utf-8')


# При импорте файла сразу создастся
# и провалидируется объект конфига,
# который можно далее импортировать из разных мест
config = Settings()