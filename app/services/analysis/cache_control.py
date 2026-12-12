"""Русский комментарий: управление runtime-кэшами локального анализа ASTRO AI.

Большая база ответов ускоряется за счёт индексов и LRU-кэшей regex. В обычном
runtime это полезно, но в тестах и CLI quality-gates иногда нужно освободить
память перед запуском дочерних процессов. Функции ниже не меняют бизнес-логику и
не трогают данные пользователей — только очищают производительные in-memory кэши.
"""

from __future__ import annotations

import gc


def clear_analysis_runtime_caches() -> None:
    """Русский комментарий: очистить большие in-memory индексы локального анализа.

    Используется перед тяжёлыми subprocess-проверками, чтобы родительский процесс
    не держал одновременно token-index каталога, regex LRU-cache и память дочернего
    quality-gate. Runtime сам пересоберёт индексы при следующем обращении.
    """

    from app.services.analysis import knowledge_base, message_analyzer
    from app.services.content import local_intent
    from app.services.content.response_catalog import compile_catalog_pattern

    message_analyzer.clear_telegram_analyzer()
    local_intent._ROUTER_INDEX_CACHE.clear()
    compile_catalog_pattern.cache_clear()
    with knowledge_base._KNOWLEDGE_INDEX_LOCK:
        knowledge_base._KNOWLEDGE_INDEX_CACHE.clear()
    gc.collect()
