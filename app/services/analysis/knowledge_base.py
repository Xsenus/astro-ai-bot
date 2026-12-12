"""Русский комментарий: локальная база знаний ASTRO AI для ответов без OpenAI.

Модуль превращает готовый `response_catalog.json` в поисковый слой: сначала
используются точные regex-intent правила, затем мягкий поиск по токенам. Это
нужно, чтобы бот мог отвечать на большее число свободных формулировок без
сетевого запроса к OpenAI, но при этом сохранял предсказуемость и безопасность.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, replace
from threading import Lock
from typing import Protocol

from app.config import settings
from app.services.content.local_intent import LocalIntent, LocalIntentRouter
from app.services.content.response_catalog import (
    DEFAULT_UNKNOWN_RESPONSE_KEY, IntentRuleExport, ResponseCatalog, compile_catalog_pattern, get_catalog,
    run_catalog_lookup,
)

_NON_SEARCH_CHARACTERS = re.compile(r"[^0-9a-zа-я_\-\s]+", re.IGNORECASE)
_SPACES = re.compile(r"\s+")

# Русский комментарий: короткие служебные слова не несут смысла для поиска, поэтому
# исключаются из token-overlap оценки. Regex-интенты остаются главным источником истины.
_STOP_WORDS = {
    "а",
    "без",
    "бы",
    "в",
    "во",
    "все",
    "всё",
    "где",
    "да",
    "для",
    "до",
    "его",
    "ее",
    "её",
    "если",
    "же",
    "за",
    "и",
    "из",
    "или",
    "как",
    "когда",
    "ли",
    "мне",
    "можно",
    "мой",
    "моя",
    "мы",
    "на",
    "не",
    "но",
    "о",
    "об",
    "он",
    "она",
    "они",
    "от",
    "по",
    "про",
    "с",
    "со",
    "так",
    "то",
    "у",
    "что",
    "это",
    "я",
}


class ExternalSummaryProvider(Protocol):
    """Русский комментарий: минимальный контракт внешнего AI-резюме для тестов и адаптеров."""

    async def summarize(self, question: str, local_answer: str, hits: list["KnowledgeBaseHit"]) -> str:
        """Русский комментарий: вернуть краткое пояснение, не меняя локальное решение."""


@dataclass(frozen=True)
class KnowledgeBaseHit:
    """Русский комментарий: один найденный ответ локальной базы знаний."""

    intent: str
    response_key: str
    text: str
    score: float
    source: str
    matched_patterns: tuple[str, ...] = ()


@dataclass(frozen=True)
class KnowledgeBaseAnswer:
    """Русский комментарий: итог поиска по базе знаний без обязательного OpenAI."""

    question: str
    answer_text: str
    intent: str
    response_key: str
    confidence: float
    used_external_ai: bool
    hits: tuple[KnowledgeBaseHit, ...]


@dataclass(frozen=True)
class CatalogCoverageReport:
    """Русский комментарий: отчёт о полноте локального каталога ответов."""

    message_count: int
    intent_count: int
    pattern_count: int
    required_topics: tuple[str, ...]
    covered_topics: tuple[str, ...]
    missing_topics: tuple[str, ...]
    is_sufficient_for_mvp: bool


@dataclass(frozen=True)
class KnowledgeBaseRule:
    """Держит шаблоны правила и токены для оценки совпадений."""

    intent: IntentRuleExport
    patterns: tuple[str, ...]
    tokens: set[str]


@dataclass(frozen=True)
class KnowledgeBaseIndex:
    """Русский комментарий: кэшированный индекс ответов, токенов и regex-правил каталога."""

    message_tokens: dict[str, set[str]]
    token_to_keys: dict[str, tuple[str, ...]]
    token_to_rule_indexes: dict[str, tuple[int, ...]]
    rules: tuple[KnowledgeBaseRule, ...]


_KNOWLEDGE_INDEX_CACHE: dict[tuple[ResponseCatalog, int, int], KnowledgeBaseIndex] = {}
_KNOWLEDGE_INDEX_LOCK = Lock()
_MAX_KNOWLEDGE_INDEX_CACHE_ITEMS = 1
_MAX_KNOWLEDGE_RULE_CANDIDATES = 3500
_MAX_KNOWLEDGE_MESSAGE_CANDIDATES = 3500


def _trim_knowledge_index_cache() -> None:
    """Русский комментарий: не даёт тестам накопить десятки больших regex-index объектов."""

    while len(_KNOWLEDGE_INDEX_CACHE) > _MAX_KNOWLEDGE_INDEX_CACHE_ITEMS:
        _KNOWLEDGE_INDEX_CACHE.pop(next(iter(_KNOWLEDGE_INDEX_CACHE)))


def _knowledge_cache_key(catalog: ResponseCatalog) -> tuple[ResponseCatalog, int, int]:
    """Русский комментарий: формирует ключ кэша индекса по объекту и размеру каталога."""

    return (catalog, len(catalog.messages), len(catalog.intents))


def _build_index(catalog: ResponseCatalog) -> KnowledgeBaseIndex:
    """Русский комментарий: строит token/regex индекс один раз для большого каталога.

    Stage 7.8 расширяет базу до тысяч ответов. Кэш не меняет результат поиска, но
    устраняет повторную компиляцию regex и пересчёт токенов в тестах, runtime handlers
    и smoke scripts.
    """

    key = _knowledge_cache_key(catalog)
    cached = _KNOWLEDGE_INDEX_CACHE.get(key)
    if cached is not None:
        return cached
    # Ответы без связанного правила доступны для поиска по тексту и ключу.
    # Для остальных кандидатов индексируем ключи и шаблоны правил.
    intent_response_keys = {rule.response_key for rule in catalog.intents}
    message_tokens = {}
    for key, text in catalog.messages.items():
        tokens = LocalKnowledgeBaseService._tokens(key)
        if key not in intent_response_keys and key != DEFAULT_UNKNOWN_RESPONSE_KEY:
            tokens.update(LocalKnowledgeBaseService._tokens(text))
        message_tokens[key] = tokens
    token_to_keys: dict[str, list[str]] = {}
    for message_key, tokens in message_tokens.items():
        for token in tokens:
            token_to_keys.setdefault(token, []).append(message_key)
    # Русский комментарий: здесь храним строки patterns, а не compiled regex, чтобы
    # большая база Stage 7.9 не раздувала память при каждом запуске тестов/runtime.
    rules: list[KnowledgeBaseRule] = []
    token_to_rule_indexes: dict[str, list[int]] = {}
    tokens_by_pattern: dict[str, set[str]] = {}
    for index_number, rule in enumerate(catalog.intents):
        patterns = tuple(str(pattern) for pattern in rule.patterns)
        response_tokens = message_tokens.get(rule.response_key)
        if rule.intent == rule.response_key and response_tokens is not None:
            ranking_tokens = response_tokens
        else:
            ranking_tokens = LocalKnowledgeBaseService._tokens(f"{rule.intent} {rule.response_key}")
        rules.append(KnowledgeBaseRule(rule, patterns, ranking_tokens))
        # Русский комментарий: message body intentionally skipped here; иначе
        # build-index становится линейно дорогим по суммарному размеру каталога.
        rule_tokens = ranking_tokens.union(response_tokens or ())
        for pattern in patterns:
            pattern_tokens = tokens_by_pattern.get(pattern)
            if pattern_tokens is None:
                pattern_tokens = LocalKnowledgeBaseService._tokens(pattern)
                tokens_by_pattern[pattern] = pattern_tokens
            rule_tokens.update(pattern_tokens)
        for token in rule_tokens:
            token_to_rule_indexes.setdefault(token, []).append(index_number)
    index = KnowledgeBaseIndex(
        message_tokens=message_tokens,
        token_to_keys={token: tuple(sorted(keys)) for token, keys in token_to_keys.items()},
        token_to_rule_indexes={token: tuple(indexes) for token, indexes in token_to_rule_indexes.items()},
        rules=tuple(rules),
    )
    _KNOWLEDGE_INDEX_CACHE[key] = index
    _trim_knowledge_index_cache()
    return index


class LocalKnowledgeBaseService:
    """Русский комментарий: поиск и аудит локальной базы ответов.

    Сервис намеренно не делает сетевые запросы сам. Внешний AI можно подключить
    только через `external_summary_provider` и только при явном разрешении
    `allow_external_ai=True`, включённом `ALLOW_LIVE_AI_CALLS` и provider=openai.
    """

    def __init__(self, catalog: ResponseCatalog | None = None, router: LocalIntentRouter | None = None):
        """Русский комментарий: подготовить каталог, intent router и ссылочные множества."""
        self.catalog = catalog or get_catalog()
        self.router = router or LocalIntentRouter()
        self._index: KnowledgeBaseIndex | None = None

    def _get_index(self) -> KnowledgeBaseIndex:
        """Собирает индекс мягкого поиска только при первом обращении."""
        if self._index is None:
            with _KNOWLEDGE_INDEX_LOCK:
                if self._index is None:
                    self._index = _build_index(self.catalog)
        return self._index

    async def prepare_search(self) -> None:
        """Подготавливает мягкий поиск в фоне при запуске Telegram."""
        if self._index is None:
            await run_catalog_lookup(self._get_index)

    def search(self, question: str | None, *, limit: int = 5) -> list[KnowledgeBaseHit]:
        """Русский комментарий: найти наиболее близкие локальные ответы без OpenAI."""
        normalized = self._normalize(question)
        if not normalized:
            return []
        index = self._get_index()
        query_tokens = self._tokens(normalized)
        candidates: dict[str, KnowledgeBaseHit] = {}

        # Русский комментарий: regex-интенты дают высокий score, но проверяются только
        # по кандидатам из token-index. Это сохраняет качество поиска и не заставляет
        # компилировать тысячи regex на каждый неизвестный вопрос.
        candidate_rule_indexes: set[int] = self._ranked_rule_candidates(query_tokens, index)
        pattern_matches: dict[str, bool] = {}
        for rule_index in candidate_rule_indexes:
            entry = index.rules[rule_index]
            rule = entry.intent
            matched_patterns = []
            for pattern in entry.patterns:
                matches = pattern_matches.get(pattern)
                if matches is None:
                    matches = self._safe_pattern_match(pattern, normalized)
                    pattern_matches[pattern] = matches
                if matches:
                    matched_patterns.append(pattern)
            response_tokens = index.message_tokens.get(rule.response_key, set())
            overlap = len(query_tokens & response_tokens)
            intent_overlap = len(query_tokens & entry.tokens)
            score = overlap * 6 + intent_overlap * 10
            if matched_patterns:
                score += 100 + 15 * len(matched_patterns)
            if score <= 0:
                continue
            self._remember_best(
                candidates,
                KnowledgeBaseHit(
                    intent=rule.intent,
                    response_key=rule.response_key,
                    text="",
                    score=float(score),
                    source="regex_indexed" if matched_patterns else "intent_tokens_indexed",
                    matched_patterns=tuple(matched_patterns),
                ),
            )

        # Русский комментарий: message-search тоже идёт по inverted index, а не по всем
        # тысячам ответов. Это позволяет расширять каталог без линейного замедления.
        candidate_keys: set[str] = self._ranked_message_candidates(query_tokens, index)
        for key in candidate_keys:
            if key == DEFAULT_UNKNOWN_RESPONSE_KEY:
                continue
            text_tokens = index.message_tokens.get(key, set())
            overlap = query_tokens & text_tokens
            if not overlap:
                continue
            score = float(len(overlap) * 4 + (len(overlap) / max(len(query_tokens), 1)) * 10)
            if score < 6:
                continue
            self._remember_best(
                candidates,
                KnowledgeBaseHit(
                    intent=f"message:{key}",
                    response_key=key,
                    text="",
                    score=score,
                    source="message_tokens_indexed",
                ),
            )

        best = sorted(candidates.values(), key=lambda hit: hit.score, reverse=True)[: max(limit, 1)]
        return [replace(hit, text=self.catalog.get(hit.response_key)) for hit in best]


    def _ranked_rule_candidates(self, query_tokens: set[str], index: KnowledgeBaseIndex) -> set[int]:
        """Русский комментарий: выбрать regex/intents кандидаты через самые редкие токены.

        Без ограничения слово «отчёт» или «payment» может подтянуть десятки тысяч
        правил. Для пользовательского вопроса более информативны редкие токены
        вроде `yookassa`, `signature`, `alembic`, поэтому они добавляются первыми.
        """

        ranked: list[tuple[int, tuple[int, ...]]] = []
        for token in query_tokens:
            indexes = index.token_to_rule_indexes.get(token)
            if indexes:
                ranked.append((len(indexes), indexes))
        candidates: set[int] = set()
        for _, indexes in sorted(ranked, key=lambda item: item[0]):
            # Хвост отсортированного списка уже дальше любого из первых кандидатов.
            candidates.update(indexes[:_MAX_KNOWLEDGE_RULE_CANDIDATES])
            if len(candidates) >= _MAX_KNOWLEDGE_RULE_CANDIDATES:
                break
        return set(sorted(candidates)[:_MAX_KNOWLEDGE_RULE_CANDIDATES])

    def _ranked_message_candidates(self, query_tokens: set[str], index: KnowledgeBaseIndex) -> set[str]:
        """Русский комментарий: выбрать message candidates через редкие токены."""

        ranked: list[tuple[int, tuple[str, ...]]] = []
        for token in query_tokens:
            keys = index.token_to_keys.get(token)
            if keys:
                ranked.append((len(keys), keys))
        candidates: set[str] = set()
        for _, keys in sorted(ranked, key=lambda item: item[0]):
            candidates.update(keys[:_MAX_KNOWLEDGE_MESSAGE_CANDIDATES])
            if len(candidates) >= _MAX_KNOWLEDGE_MESSAGE_CANDIDATES:
                break
        return set(sorted(candidates)[:_MAX_KNOWLEDGE_MESSAGE_CANDIDATES])

    async def answer(
        self,
        question: str | None,
        *,
        allow_external_ai: bool = False,
        external_summary_provider: ExternalSummaryProvider | None = None,
        local_intent: LocalIntent | None = None,
    ) -> KnowledgeBaseAnswer:
        """Русский комментарий: вернуть безопасный ответ, с AI-резюме только при явном разрешении."""
        local = local_intent if local_intent is not None else await run_catalog_lookup(self.router.classify, question)
        matches = await run_catalog_lookup(self.search, question, limit=5)
        hits = tuple(matches)
        if local.intent != "unknown":
            answer_text = local.text
            confidence = 1.0
            intent = local.intent
            response_key = local.response_key
        elif hits and hits[0].score >= 14:
            answer_text = hits[0].text
            confidence = min(0.95, hits[0].score / 120)
            intent = hits[0].intent
            response_key = hits[0].response_key
        else:
            answer_text = self.catalog.get(DEFAULT_UNKNOWN_RESPONSE_KEY)
            confidence = 0.0
            intent = "unknown"
            response_key = DEFAULT_UNKNOWN_RESPONSE_KEY

        used_external_ai = False
        if self._external_ai_allowed(allow_external_ai, external_summary_provider):
            # Русский комментарий: внешний AI получает только вопрос и локальный ответ; решение
            # о статусах/платежах/готовности остаётся локальным и воспроизводимым.
            answer_text = await external_summary_provider.summarize(question or "", answer_text, list(hits))
            used_external_ai = True

        return KnowledgeBaseAnswer(
            question=question or "",
            answer_text=answer_text,
            intent=intent,
            response_key=response_key,
            confidence=confidence,
            used_external_ai=used_external_ai,
            hits=hits,
        )

    def audit_coverage(self, required_topics: list[str] | tuple[str, ...] | None = None) -> CatalogCoverageReport:
        """Русский комментарий: проверить, покрывает ли каталог ключевые темы MVP."""
        topics = tuple(required_topics or REQUIRED_RESPONSE_TOPICS)
        # Русский комментарий: для аудита нельзя использовать `_normalize`, потому что
        # пользовательская нормализация намеренно обрезает длинный ввод, а каталог
        # может содержать сотни записей. Здесь нормализуем весь индекс без обрезки.
        searchable_blob = self._normalize_full_index(
            " ".join(
                [*self.catalog.messages.keys(), *(message for message in self.catalog.messages.values()), *(rule.intent for rule in self.catalog.intents)]
            )
        )
        covered = tuple(topic for topic in topics if self._normalize_full_index(topic) in searchable_blob)
        missing = tuple(topic for topic in topics if topic not in covered)
        pattern_count = sum(len(rule.patterns) for rule in self.catalog.intents)
        return CatalogCoverageReport(
            message_count=len(self.catalog.messages),
            intent_count=len(self.catalog.intents),
            pattern_count=pattern_count,
            required_topics=topics,
            covered_topics=covered,
            missing_topics=missing,
            is_sufficient_for_mvp=not missing and len(self.catalog.messages) >= 500 and len(self.catalog.intents) >= 450,
        )

    def _external_ai_allowed(self, allow_external_ai: bool, provider: ExternalSummaryProvider | None) -> bool:
        """Русский комментарий: единая защита от случайного сетевого AI-вызова."""
        return bool(
            allow_external_ai
            and provider is not None
            and settings.allow_live_ai_calls
            and settings.ai_provider == "openai"
        )


    @staticmethod
    def _safe_pattern_match(pattern: str, normalized: str) -> bool:
        """Русский комментарий: отсекает regex-совпадения, начавшиеся внутри слова.

        Это важно для коротких терминов («рак», «лев», «дом»): запрос «абракадабра
        12345» не должен превращаться в справку про Рак в 1-м доме только потому,
        что подстрока находится внутри случайного слова. Regex компилируется лениво,
        чтобы большой каталог не занимал лишнюю память в CI/sandbox.
        """

        compiled = compile_catalog_pattern(pattern)
        if compiled is None:
            return False
        match = compiled.search(normalized)
        if not match:
            return False
        return match.start() == 0 or not normalized[match.start() - 1].isalnum()

    @staticmethod
    def _normalize_full_index(value: str | None) -> str:
        """Русский комментарий: нормализовать большой служебный индекс без обрезки."""
        text = (value or "").lower().replace("ё", "е")
        return _SPACES.sub(" ", _NON_SEARCH_CHARACTERS.sub(" ", text)).strip()

    @staticmethod
    def _normalize(value: str | None) -> str:
        """Русский комментарий: привести текст к виду, удобному для regex и token-search."""
        text = (value or "")[:2000].lower().replace("ё", "е")
        return _SPACES.sub(" ", _NON_SEARCH_CHARACTERS.sub(" ", text)).strip()

    @classmethod
    def _tokens(cls, value: str | None) -> set[str]:
        """Русский комментарий: получить значимые поисковые токены длиной от трёх символов."""
        normalized = cls._normalize(value)
        return {
            token
            for token in normalized.split()
            if len(token) >= 3 and token not in _STOP_WORDS
        }

    @staticmethod
    def _remember_best(candidates: dict[str, KnowledgeBaseHit], hit: KnowledgeBaseHit) -> None:
        """Русский комментарий: хранить лучший вариант ответа для одного response_key."""
        current = candidates.get(hit.response_key)
        if current is None or hit.score > current.score:
            candidates[hit.response_key] = hit


REQUIRED_RESPONSE_TOPICS: tuple[str, ...] = (
    "onboarding",
    "profile",
    "birth",
    "payment",
    "refund",
    "report",
    "pdf",
    "privacy",
    "delete",
    "openai",
    "cache",
    "yookassa",
    "prodamus",
    "telegram",
    "stars",
    "staging",
    "production",
    "backup",
    "restore",
    "rollback",
    "docker",
    "alembic",
    "health",
    "webhook",
    "zodiac",
    "planet",
    "house",
    "aspect",
    "finance",
    "relationship",
    "child",
    "solar",
    "vip",
)
