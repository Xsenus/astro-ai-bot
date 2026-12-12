"""Русский комментарий: быстрый локальный regex-router готовых ответов ASTRO AI.

Router выбирает ответ из заранее подготовленного каталога и никогда не обращается
к OpenAI. Начиная с Stage 7.11 каталог содержит тысячи сценариев, поэтому здесь
используется инвертированный token-index: для каждого пользовательского сообщения
проверяются только релевантные regex-правила, а не весь каталог целиком.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.services.content.response_catalog import (
    DEFAULT_UNKNOWN_RESPONSE_KEY, ResponseCatalog, compile_catalog_pattern, get_catalog,
)


@dataclass(frozen=True)
class LocalIntent:
    """Русский комментарий: результат локальной классификации пользовательского текста."""

    intent: str
    response_key: str
    text: str


@dataclass(frozen=True)
class IndexedIntent:
    """Русский комментарий: одно regex-правило с исходным порядком и строками patterns."""

    index: int
    intent: str
    response_key: str
    patterns: tuple[str, ...]


@dataclass(frozen=True)
class RouterIndex:
    """Русский комментарий: компактный индекс для быстрого выбора regex-кандидатов."""

    intents: tuple[IndexedIntent, ...]
    token_to_indexes: dict[str, tuple[int, ...]]


_ROUTER_INDEX_CACHE: dict[tuple[ResponseCatalog, int, int], RouterIndex] = {}
_MAX_ROUTER_CACHE_ITEMS = 1
_MAX_ROUTER_CANDIDATES = 2500
_REGEX_TOKEN_BOUNDARIES = re.compile(r"\\[AbBdDsSwWZ]")
_WORD_TOKENS = re.compile(r"[0-9a-zа-я_\-]{3,}", re.IGNORECASE)
_SPACES = re.compile(r"\s+")

_STOP_WORDS = {
    "что",
    "как",
    "где",
    "это",
    "для",
    "или",
    "мне",
    "мой",
    "моя",
    "мои",
    "про",
    "при",
    "без",
    "еще",
    "ещё",
    "есть",
    "надо",
    "нужно",
    "можно",
    "вопрос",
    "ответ",
    "составь",
    "расскажи",
    "поясни",
    "почему",
    "когда",
    "если",
    "with",
    "into",
    "true",
    "false",
    "the",
    "and",
}


def _trim_router_cache() -> None:
    """Русский комментарий: ограничивает память router-index при перезагрузке каталога."""

    while len(_ROUTER_INDEX_CACHE) > _MAX_ROUTER_CACHE_ITEMS:
        _ROUTER_INDEX_CACHE.pop(next(iter(_ROUTER_INDEX_CACHE)))


def _catalog_cache_key(catalog: ResponseCatalog) -> tuple[ResponseCatalog, int, int]:
    """Русский комментарий: строит ключ кэша по объекту и размеру каталога."""

    return (catalog, len(catalog.messages), len(catalog.intents))


def _build_router_index(catalog: ResponseCatalog) -> RouterIndex:
    """Русский комментарий: строит token-index regex-правил с сохранением порядка.

    Линейный проход по 10k+ intent rules делал unknown/support сообщения слишком
    дорогими. Индекс хранит только строки patterns и номера правил: фактическая
    компиляция regex остаётся ленивой через `compile_catalog_pattern`.
    """

    key = _catalog_cache_key(catalog)
    cached = _ROUTER_INDEX_CACHE.get(key)
    if cached is not None:
        return cached

    intents: list[IndexedIntent] = []
    token_to_indexes: dict[str, list[int]] = {}
    pattern_variants: dict[str, set[str]] = {}
    for index, rule in enumerate(catalog.intents):
        patterns = tuple(str(pattern) for pattern in rule.patterns)
        intents.append(IndexedIntent(index=index, intent=rule.intent, response_key=rule.response_key, patterns=patterns))
        identifiers = rule.intent if rule.intent == rule.response_key else f"{rule.intent} {rule.response_key}"
        variants = {variant for token in _tokens(identifiers) for variant in _token_variants(token)}
        # Русский комментарий: не токенизируем полный текст сообщения для каждого
        # intent. При 70k+ ответах это замедляет startup; intent, ключ и patterns
        # достаточно информативны для выбора regex-кандидатов.
        for pattern in patterns:
            cached_variants = pattern_variants.get(pattern)
            if cached_variants is None:
                tokens = _tokens(_REGEX_TOKEN_BOUNDARIES.sub(" ", pattern))
                cached_variants = {variant for token in tokens for variant in _token_variants(token)}
                pattern_variants[pattern] = cached_variants
            variants.update(cached_variants)
        for variant in variants:
            token_to_indexes.setdefault(variant, []).append(index)

    frozen_token_index = {token: tuple(indexes) for token, indexes in token_to_indexes.items()}
    router_index = RouterIndex(intents=tuple(intents), token_to_indexes=frozen_token_index)
    _ROUTER_INDEX_CACHE[key] = router_index
    _trim_router_cache()
    return router_index


class LocalIntentRouter:
    """Русский комментарий: deterministic router локальной базы ответов.

    Router используется после команд/FSM/callback handlers и закрывает FAQ/support
    сообщения. Он работает локально, fail-closed и не передаёт неизвестный текст во
    внешний AI автоматически.
    """

    def __init__(self):
        """Русский комментарий: подключает каталог и общий token-index regex-правил."""

        self.catalog = get_catalog()
        self._index = _build_router_index(self.catalog)

    def classify(self, text: str | None) -> LocalIntent:
        """Русский комментарий: классифицирует текст без OpenAI и внешних API."""

        normalized = self._normalize(text)
        if not normalized:
            return self._unknown()
        candidate_indexes = self._candidate_indexes(normalized)
        if not candidate_indexes:
            return self._unknown()
        pattern_matches: dict[str, bool] = {}
        for index in candidate_indexes:
            item = self._index.intents[index]
            for pattern in item.patterns:
                matches = pattern_matches.get(pattern)
                if matches is None:
                    matches = self._safe_pattern_match(pattern, normalized)
                    pattern_matches[pattern] = matches
                if matches:
                    return LocalIntent(intent=item.intent, response_key=item.response_key, text=self.catalog.get(item.response_key))
        return self._unknown()

    def _candidate_indexes(self, normalized: str) -> tuple[int, ...]:
        """Русский комментарий: выбирает вероятные правила через редкие токены.

        Огромная база Stage 7.16 содержит десятки тысяч правил. Слова вроде
        «отчёт» встречаются почти везде, поэтому полный union кандидатов может
        быть медленным. Мы сначала берём самые редкие токены запроса: это сохраняет
        точность для конкретных вопросов и ограничивает число regex-проверок.
        """

        variants = {variant for token in _tokens(normalized) for variant in _token_variants(token)}
        token_hits = [
            self._index.token_to_indexes[variant]
            for variant in sorted(variants)
            if variant in self._index.token_to_indexes
        ]
        candidate_indexes: set[int] = set()
        for indexes in sorted(token_hits, key=len):
            for index in indexes:
                candidate_indexes.add(index)
                if len(candidate_indexes) >= _MAX_ROUTER_CANDIDATES:
                    return tuple(sorted(candidate_indexes))
        return tuple(sorted(candidate_indexes))

    def _unknown(self) -> LocalIntent:
        """Русский комментарий: возвращает локальный fallback для непонятного текста."""

        return LocalIntent(
            intent="unknown",
            response_key=DEFAULT_UNKNOWN_RESPONSE_KEY,
            text=self.catalog.get(DEFAULT_UNKNOWN_RESPONSE_KEY),
        )

    @staticmethod
    def _safe_pattern_match(pattern: str, normalized: str) -> bool:
        """Русский комментарий: защищает router от ложных совпадений внутри слова.

        Большой каталог содержит короткие термины вроде «рак». Regex-совпадение
        внутри произвольного слова не считается валидным началом intent.
        """

        compiled = compile_catalog_pattern(pattern)
        if compiled is None:
            return False
        match = compiled.search(normalized)
        if not match:
            return False
        return match.start() == 0 or not normalized[match.start() - 1].isalnum()

    @staticmethod
    def _normalize(text: str | None) -> str:
        """Русский комментарий: нормализует ввод для regex-поиска без потери смысла."""

        value = (text or "")[:1000].lower().replace("ё", "е")
        return _SPACES.sub(" ", value).strip()


def _tokens(value: str | None) -> set[str]:
    """Русский комментарий: извлекает значимые токены из текста или regex-строки."""

    normalized = (value or "").lower().replace("ё", "е")
    return {
        token
        for token in _WORD_TOKENS.findall(normalized)
        if token not in _STOP_WORDS
    }


def _token_variants(token: str) -> set[str]:
    """Русский комментарий: добавляет префиксы, чтобы regex-основы ловили словоформы.

    Например, regex-токен «оплат» должен находиться для запроса «оплатил», а
    «финанс» — для «финансы». Короткие префиксы не используем, чтобы не раздувать
    кандидатный список слишком общими совпадениями.
    """

    variants = {token}
    if len(token) >= 5:
        for length in range(4, min(len(token), 8) + 1):
            variants.add(token[:length])
    return variants
