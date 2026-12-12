"""Русский комментарий: динамический локальный конструктор ответов ASTRO AI.

Модуль закрывает промежуток между строгими regex-интентами и неизвестным fallback.
Когда пользователь формулирует вопрос свободно, но в нём есть узнаваемые сущности
проекта — продукт, платёжный провайдер, компонент Docker, астрологический термин
или privacy/AI-тема — сервис собирает безопасный ответ из локальных шаблонов. Он
не вызывает OpenAI, не читает секреты и не принимает критических решений по оплате;
его задача — объяснить следующий безопасный шаг и снизить число обращений к API.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Iterable


@dataclass(frozen=True)
class DynamicAnswer:
    """Русский комментарий: результат локальной сборки ответа без OpenAI."""

    intent: str
    response_key: str
    answer_text: str
    confidence: float
    topic: str
    entities: dict[str, str] = field(default_factory=dict)
    evidence: tuple[str, ...] = ()
    suggested_actions: tuple[str, ...] = ("show_main_menu",)

    def to_metadata(self) -> dict[str, Any]:
        """Русский комментарий: вернуть безопасные metadata для логов и тестов."""

        return {
            "topic": self.topic,
            "entities": dict(self.entities),
            "evidence": list(self.evidence),
            "confidence": self.confidence,
        }


@dataclass(frozen=True)
class EntityMatch:
    """Русский комментарий: найденная сущность в пользовательском тексте."""

    group: str
    code: str
    label: str
    matched: str


class DynamicAnswerBuilder:
    """Русский комментарий: строит локальный ответ из распознанных сущностей.

    Сервис работает после `LocalIntentRouter` и `LocalKnowledgeBaseService`. Если
    точного ответа нет, но текст содержит несколько сильных признаков, мы возвращаем
    объяснение без OpenAI. Если признаков мало, сервис честно отдаёт `None`, чтобы
    дальше сработал обычный unknown fallback или оператор.
    """

    PRODUCT_TERMS: dict[str, tuple[str, tuple[str, ...]]] = {
        "free_mini_report": ("мини-отчёт", ("мини", "бесплатн", "free", "mini")),
        "finance_report": ("финансовый отчёт", ("финанс", "деньг", "карьер", "доход", "работ")),
        "relationship_report": ("отчёт про отношения", ("отношен", "совместим", "любов", "партнер", "партнёр")),
        "child_report": ("детский отчёт", ("дет", "ребен", "ребён", "сын", "дочь")),
        "solar_year_report": ("соляр на год", ("соляр", "год", "солнечн")),
        "vip_all_reports": ("VIP-пакет", ("vip", "вип", "полный", "все отчет", "все отчёт")),
    }
    PROVIDER_TERMS: dict[str, tuple[str, tuple[str, ...]]] = {
        "mock": ("mock provider", ("mock", "тестов", "тестовая оплат")),
        "yookassa": ("YooKassa", ("yookassa", "юкас", "юкassa", "юмани")),
        "prodamus": ("Prodamus", ("prodamus", "продамус", "payform")),
        "telegram_stars": ("Telegram Stars", ("stars", "звезд", "звёзд", "xtr")),
    }
    COMPONENT_TERMS: dict[str, tuple[str, tuple[str, ...]]] = {
        "docker": ("Docker/Compose", ("docker", "compose", "контейнер", "image", "build")),
        "postgres": ("PostgreSQL", ("postgres", "postgresql", "database", "база", "sqlalchemy", "asyncpg")),
        "redis": ("Redis", ("redis", "кэш redis")),
        "alembic": ("Alembic migration", ("alembic", "миграц", "upgrade head")),
        "healthcheck": ("healthcheck", ("health", "healthcheck", "health/db", "curl")),
        "pdf": ("PDF/report renderer", ("pdf", "playwright", "chromium", "weasyprint")),
        "telegram_runtime": ("Telegram runtime", ("telegram", "телеграм", "webhook", "polling", "бот")),
        "openai": ("OpenAI/AI provider", ("openai", "gpt", "ии", "ai", "нейросет")),
        "storage": ("storage/reports", ("storage", "reports", "файл", "права", "permission")),
    }
    PROBLEM_TERMS: dict[str, tuple[str, tuple[str, ...]]] = {
        "not_working": ("не работает", ("не работает", "падает", "сломал", "ошибка", "error", "fail")),
        "timeout": ("таймаут", ("timeout", "таймаут", "долго", "завис")),
        "signature": ("ошибка подписи", ("signature", "подпис", "403", "invalid secret", "секрет")),
        "mismatch": ("несовпадение данных", ("mismatch", "не совпад", "amount", "currency", "bot_id", "order_id")),
        "duplicate": ("повторное событие", ("duplicate", "дубль", "повтор", "два раза", "дважды")),
        "missing": ("не хватает данных", ("missing", "нет", "не хватает", "пусто", "не найден")),
        "quality": ("quality gate", ("quality", "качество", "заблок", "unsafe", "опасн")),
        "privacy": ("персональные данные", ("privacy", "данн", "удал", "аноним", "персональн")),
        "cost": ("стоимость AI", ("стоим", "дорого", "токен", "token", "расход", "кэш", "cache")),
    }
    ZODIAC_TERMS: dict[str, tuple[str, tuple[str, ...]]] = {
        "aries": ("Овен", ("овен", "aries")),
        "taurus": ("Телец", ("телец", "taurus")),
        "gemini": ("Близнецы", ("близнец", "gemini")),
        "cancer": ("Рак", ("рак", "cancer")),
        "leo": ("Лев", ("лев", "leo")),
        "virgo": ("Дева", ("дева", "virgo")),
        "libra": ("Весы", ("весы", "libra")),
        "scorpio": ("Скорпион", ("скорпион", "scorpio")),
        "sagittarius": ("Стрелец", ("стрелец", "sagittarius")),
        "capricorn": ("Козерог", ("козерог", "capricorn")),
        "aquarius": ("Водолей", ("водолей", "aquarius")),
        "pisces": ("Рыбы", ("рыбы", "pisces")),
    }
    ASTRO_TERMS: dict[str, tuple[str, tuple[str, ...]]] = {
        "sun": ("Солнце", ("солнце", "sun")),
        "moon": ("Луна", ("луна", "moon")),
        "ascendant": ("асцендент", ("асценд", "ascendant", "asc")),
        "mercury": ("Меркурий", ("меркур", "mercury")),
        "venus": ("Венера", ("венер", "venus")),
        "mars": ("Марс", ("марс", "mars")),
        "jupiter": ("Юпитер", ("юпитер", "jupiter")),
        "saturn": ("Сатурн", ("сатурн", "saturn")),
        "house": ("дом гороскопа", ("дом", "house")),
        "aspect": ("аспект", ("аспект", "соединение", "квадрат", "трин", "оппозиц")),
        "retrograde": ("ретроградность", ("ретроград", "retrograde")),
        "transit": ("транзит", ("транзит", "transit")),
    }

    def build(self, text: str | None, *, context: dict[str, Any] | None = None) -> DynamicAnswer | None:
        """Русский комментарий: попробовать собрать ответ из локальных сущностей.

        Возвращает `None`, если в тексте недостаточно сигналов. Так мы не заменяем
        честный fallback фантазийным ответом и не создаём ложную уверенность.
        """

        normalized = self._normalize(text)
        if not normalized:
            return None
        matches = self._collect_matches(normalized)
        topic = self._resolve_topic(matches, normalized, context or {})
        if topic == "unknown":
            return None
        confidence = self._confidence(matches, topic)
        if confidence < 0.34:
            return None
        entities = self._entities(matches)
        answer_text = self._answer_text(topic=topic, entities=entities, context=context or {})
        if not answer_text:
            return None
        return DynamicAnswer(
            intent=f"dynamic_{topic}",
            response_key="dynamic_answer",
            answer_text=answer_text,
            confidence=confidence,
            topic=topic,
            entities=entities,
            evidence=tuple(sorted({match.matched for match in matches}))[:12],
            suggested_actions=tuple(self._suggest_actions(topic, entities)),
        )

    def _collect_matches(self, normalized: str) -> list[EntityMatch]:
        """Русский комментарий: найти все узнаваемые сущности по локальным словарям."""

        matches: list[EntityMatch] = []
        for group, dictionary in (
            ("product", self.PRODUCT_TERMS),
            ("provider", self.PROVIDER_TERMS),
            ("component", self.COMPONENT_TERMS),
            ("problem", self.PROBLEM_TERMS),
            ("zodiac", self.ZODIAC_TERMS),
            ("astro", self.ASTRO_TERMS),
        ):
            matches.extend(self._match_dictionary(group, dictionary, normalized))
        return matches

    def _match_dictionary(
        self,
        group: str,
        dictionary: dict[str, tuple[str, tuple[str, ...]]],
        normalized: str,
    ) -> list[EntityMatch]:
        """Русский комментарий: сопоставить текст с одним словарём терминов."""

        results: list[EntityMatch] = []
        for code, (label, terms) in dictionary.items():
            for term in terms:
                if self._term_in_text(term, normalized):
                    results.append(EntityMatch(group=group, code=code, label=label, matched=term))
                    break
        return results

    def _resolve_topic(self, matches: list[EntityMatch], normalized: str, context: dict[str, Any]) -> str:
        """Русский комментарий: выбрать главную тему ответа по сущностям и контексту."""

        groups = {match.group for match in matches}
        problems = {match.code for match in matches if match.group == "problem"}
        components = {match.code for match in matches if match.group == "component"}
        providers = {match.code for match in matches if match.group == "provider"}
        if "privacy" in problems:
            return "privacy"
        if "cost" in problems or "openai" in components:
            return "ai_cost"
        if providers or {"signature", "mismatch", "duplicate"} & problems:
            return "payment_operations"
        if components & {"docker", "postgres", "redis", "alembic", "healthcheck", "storage"}:
            return "runtime_operations"
        if components & {"pdf"} or "report" in str(context.get("conversation_stage") or ""):
            return "report_delivery"
        if "telegram_runtime" in components:
            return "telegram_runtime"
        if "zodiac" in groups or "astro" in groups:
            return "astro_explanation"
        if "product" in groups:
            return "product_guidance"
        return "unknown"

    def _confidence(self, matches: list[EntityMatch], topic: str) -> float:
        """Русский комментарий: оценить уверенность без машинного обучения и сетевых вызовов."""

        group_count = len({match.group for match in matches})
        problem_bonus = 0.12 if any(match.group == "problem" for match in matches) else 0.0
        core_bonus = 0.14 if topic in {"payment_operations", "runtime_operations", "ai_cost", "privacy"} else 0.0
        return min(0.82, 0.28 + group_count * 0.11 + len(matches) * 0.025 + problem_bonus + core_bonus)

    def _entities(self, matches: list[EntityMatch]) -> dict[str, str]:
        """Русский комментарий: оставить по одной самой понятной сущности каждого типа."""

        entities: dict[str, str] = {}
        for match in matches:
            entities.setdefault(match.group, match.label)
            entities.setdefault(f"{match.group}_code", match.code)
        return entities

    def _answer_text(self, *, topic: str, entities: dict[str, str], context: dict[str, Any]) -> str:
        """Русский комментарий: собрать финальный текст ответа по теме и сущностям."""

        product = entities.get("product", "нужный продукт")
        provider = entities.get("provider", "платёжный провайдер")
        component = entities.get("component", "компонент системы")
        problem = entities.get("problem", "ситуация")
        zodiac = entities.get("zodiac", "знак")
        astro = entities.get("astro", "астрологический фактор")
        if topic == "payment_operations":
            return (
                f"Похоже, вопрос про оплату: {provider}, симптом: {problem}. Проверь статус payment/order, "
                "bot_id, сумму, валюту и подпись webhook. Повторный webhook должен обрабатываться идемпотентно и не создавать второй отчёт. "
                "OpenAI для такого разбора не нужен: решение принимается локальными правилами и журналами платежей."
            )
        if topic == "runtime_operations":
            return (
                f"Похоже, вопрос про runtime: {component}, симптом: {problem}. Безопасный порядок: проверить healthchecks, env, права на storage, "
                "миграции Alembic и логи без вывода секретов. Статус staging-ready нельзя ставить, пока Docker-проверка не прошла полностью."
            )
        if topic == "ai_cost":
            return (
                "Расходы OpenAI минимизируются так: сначала команды/FSM, затем локальный intent-router, затем база ответов, затем application cache. "
                "Внешний AI допускается только при явном ALLOW_LIVE_AI_CALLS=true, provider=openai, разрешённом product_code и cache miss. "
                "Resend, status check и PDF rerender не должны вызывать OpenAI."
            )
        if topic == "privacy":
            return (
                "По персональным данным действует fail-closed подход: секреты не логируются, ответы проходят quality gate, а анонимизация должна очищать профиль рождения, "
                "текст отчётов, AI payloads, payment raw payloads и связанные audit payloads. OpenAI не требуется для удаления или объяснения privacy-процесса."
            )
        if topic == "report_delivery":
            return (
                f"Похоже, вопрос про отчёт/PDF для продукта «{product}». Сначала проверь существующий ready-report и файл в storage/reports. "
                "Если текст отчёта уже quality-approved, повторная отправка или PDF rerender не должны запускать новый AI-запрос."
            )
        if topic == "telegram_runtime":
            return (
                "Похоже, вопрос про Telegram runtime. Проверь bot_id, активность бота, наличие зашифрованного token, webhook secret и режим polling/webhook. "
                "При ALLOW_LIVE_TELEGRAM_CALLS=false доставка должна симулироваться и не ломать payment/report flow."
            )
        if topic == "astro_explanation":
            return (
                f"Астрологический контекст: {zodiac}, фактор: {astro}. В ASTRO AI это используется как символический контекст для отчёта, "
                "а не как медицинский, юридический или финансовый диагноз. Если время рождения неточное, часть выводов надо считать более общей."
            )
        if topic == "product_guidance":
            return (
                f"По продукту «{product}» безопасный порядок такой: проверить профиль рождения, выбрать продукт, создать order, оплатить через активный provider "
                "и получить quality-approved PDF. Базовые вопросы о составе и статусе продукта закрываются локально без OpenAI."
            )
        return ""

    def _suggest_actions(self, topic: str, entities: dict[str, str]) -> Iterable[str]:
        """Русский комментарий: выбрать безопасные UI-действия для динамического ответа."""

        if topic == "payment_operations":
            return ("open_my_orders", "contact_support")
        if topic in {"report_delivery", "product_guidance"}:
            return ("open_my_reports", "show_products", "contact_support")
        if topic in {"runtime_operations", "telegram_runtime"}:
            return ("open_admin_logs", "run_healthchecks")
        if topic in {"ai_cost", "privacy"}:
            return ("show_privacy", "contact_support")
        if topic == "astro_explanation":
            return ("show_products", "show_main_menu")
        return ("show_main_menu",)

    @staticmethod
    def _normalize(text: str | None) -> str:
        """Русский комментарий: привести ввод к безопасной короткой форме для поиска."""

        value = (text or "")[:1600].lower().replace("ё", "е")
        return re.sub(r"\s+", " ", value).strip()

    @staticmethod
    def _term_in_text(term: str, normalized: str) -> bool:
        """Русский комментарий: проверить термин с учётом русских словоформ и границ."""

        escaped = re.escape(term.lower().replace("ё", "е"))
        if "\\ " in escaped or " " in term:
            return term.lower().replace("ё", "е") in normalized
        return re.search(rf"(?<![0-9a-zа-я]){escaped}[0-9a-zа-я_-]*", normalized, flags=re.IGNORECASE) is not None
