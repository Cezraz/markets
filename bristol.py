import logging

logger = logging.getLogger(__name__)

def bristol_search(query: str):
    # Временно возвращаем пустой список, чтобы не спамить логами об ошибках 403
    # Пока мы не внедрим сюда полноценный обход QRATOR
    logger.info("Bristol: пропущен (временно отключен)")
    return []