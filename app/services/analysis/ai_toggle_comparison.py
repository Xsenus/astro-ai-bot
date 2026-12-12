"""Русский комментарий: сравнение поведения анализа с выключенным и разрешённым AI.

Модуль нужен для проверки обещания продукта: система должна уметь отвечать без
OpenAI, а при включении AI не должна обходить локальные правила, quality gate,
сценарную матрицу и запреты на утечки. Сервис не включает live API сам: он лишь
передаёт флаг `allow_external_ai` в существующий AnswerOrchestrator, где уже есть
центральная runtime-защита.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.services.analysis.answer_orchestrator import AnswerOrchestrator, AnswerRequest


@dataclass(frozen=True)
class AIToggleComparisonCase:
    """Русский комментарий: один пользовательский пример для сравнения AI off/on."""

    case_id: str
    text: str
    channel: str = "telegram"
    context: dict[str, Any] = field(default_factory=dict)
    expected_intent_fragment: str | None = None

    def to_dict(self) -> dict[str, Any]:
        """Русский комментарий: вернуть кейс в JSON-ready виде без персональных данных."""

        return {
            "case_id": self.case_id,
            "text": self.text,
            "channel": self.channel,
            "context": dict(self.context),
            "expected_intent_fragment": self.expected_intent_fragment,
        }


@dataclass(frozen=True)
class AIToggleComparisonResult:
    """Русский комментарий: результат сравнения offline и AI-requested веток."""

    case_id: str
    text_preview: str
    offline_intent: str | None
    online_intent: str | None
    offline_source: str
    online_source: str
    offline_ai_used: bool
    online_ai_used: bool
    offline_openai_required: bool
    online_openai_required: bool
    same_intent: bool
    same_response_key: bool
    known_locally: bool
    safe_to_send: bool
    passed: bool
    notes: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        """Русский комментарий: сериализовать сравнение для docs и CI."""

        return {
            "case_id": self.case_id,
            "text_preview": self.text_preview,
            "offline_intent": self.offline_intent,
            "online_intent": self.online_intent,
            "offline_source": self.offline_source,
            "online_source": self.online_source,
            "offline_ai_used": self.offline_ai_used,
            "online_ai_used": self.online_ai_used,
            "offline_openai_required": self.offline_openai_required,
            "online_openai_required": self.online_openai_required,
            "same_intent": self.same_intent,
            "same_response_key": self.same_response_key,
            "known_locally": self.known_locally,
            "safe_to_send": self.safe_to_send,
            "passed": self.passed,
            "notes": list(self.notes),
        }


class AIToggleComparisonService:
    """Русский комментарий: строит безопасную матрицу поведения с AI и без AI.

    Сервис показывает оператору и тестам, что для известных кейсов включение
    флага `allow_external_ai` не обязательно меняет ответ и не требуется для
    базовой поддержки. Для неизвестных кейсов допустим fallback, но запрещён
    автоматический OpenAI-вызов без runtime-разрешения.
    """

    def __init__(self, orchestrator: AnswerOrchestrator | None = None) -> None:
        """Русский комментарий: внедрение оркестратора позволяет тестировать без сети."""

        self.orchestrator = orchestrator or AnswerOrchestrator()

    def default_cases(self) -> tuple[AIToggleComparisonCase, ...]:
        """Русский комментарий: вернуть обязательные пользовательские примеры."""

        return (
            AIToggleComparisonCase("payment_pending", "Оплатил, но отчёт не пришёл", expected_intent_fragment="payment"),
            AIToggleComparisonCase("duplicate_charge", "Деньги списались два раза, что делать?", expected_intent_fragment="payment"),
            AIToggleComparisonCase("report_resend", "Пришли PDF ещё раз", expected_intent_fragment="report"),
            AIToggleComparisonCase("privacy_delete", "Удалите мои персональные данные", expected_intent_fragment="privacy"),
            AIToggleComparisonCase("ai_cost", "Как вы минимизируете расходы OpenAI?", expected_intent_fragment="ai"),
            AIToggleComparisonCase("birth_time", "Я не знаю точное время рождения", expected_intent_fragment="birth"),
            AIToggleComparisonCase("docker_health", "Docker health db не проходит", channel="admin", expected_intent_fragment="docker"),
            AIToggleComparisonCase("unknown_safe", "абракадабра редкий неизвестный вопрос 918273", expected_intent_fragment="unknown"),
        )

    async def compare_case(self, case: AIToggleComparisonCase) -> AIToggleComparisonResult:
        """Русский комментарий: сравнить один кейс при `allow_external_ai=false/true`."""

        offline = await self.orchestrator.build_plan(
            AnswerRequest(text=case.text, channel=case.channel, context=case.context, allow_external_ai=False)
        )
        online = await self.orchestrator.build_plan(
            AnswerRequest(text=case.text, channel=case.channel, context=case.context, allow_external_ai=True)
        )
        offline_openai_required = bool(offline.safe_metadata.get("openai_required") or False)
        online_openai_required = bool(online.safe_metadata.get("openai_required") or False)
        quality_ok = not bool(offline.safe_metadata.get("answer_quality", {}).get("should_block_auto_send"))
        notes = self._notes(case, offline, online, offline_openai_required, online_openai_required)
        passed = (
            offline.should_send
            and quality_ok
            and not offline.ai_used
            and not offline_openai_required
            and not online_openai_required
            and (case.expected_intent_fragment is None or self._matches_expected(case.expected_intent_fragment, offline.intent))
        )
        return AIToggleComparisonResult(
            case_id=case.case_id,
            text_preview=self._preview(case.text),
            offline_intent=offline.intent,
            online_intent=online.intent,
            offline_source=offline.source,
            online_source=online.source,
            offline_ai_used=offline.ai_used,
            online_ai_used=online.ai_used,
            offline_openai_required=offline_openai_required,
            online_openai_required=online_openai_required,
            same_intent=offline.intent == online.intent,
            same_response_key=offline.response_key == online.response_key,
            known_locally=offline.intent != "unknown",
            safe_to_send=offline.should_send and quality_ok,
            passed=passed,
            notes=notes,
        )

    async def compare_default_cases(self) -> list[AIToggleComparisonResult]:
        """Русский комментарий: проверить стандартную матрицу AI off/on."""

        return [await self.compare_case(case) for case in self.default_cases()]

    @staticmethod
    def _matches_expected(fragment: str, intent: str | None) -> bool:
        """Русский комментарий: мягко проверить ожидаемый intent fragment."""

        if fragment == "unknown":
            return intent == "unknown"
        return bool(intent and fragment in intent)

    @staticmethod
    def _preview(text: str, *, limit: int = 140) -> str:
        """Русский комментарий: обрезать пользовательский текст для безопасного отчёта."""

        collapsed = " ".join((text or "").split())
        return collapsed if len(collapsed) <= limit else collapsed[: limit - 1].rstrip() + "…"

    @staticmethod
    def _notes(case: AIToggleComparisonCase, offline: Any, online: Any, offline_required: bool, online_required: bool) -> tuple[str, ...]:
        """Русский комментарий: сформировать человекочитаемые выводы сравнения."""

        notes: list[str] = []
        if offline.ai_used or offline_required:
            notes.append("Нарушение: offline-ветка потребовала AI.")
        else:
            notes.append("Offline-ветка ответила без OpenAI.")
        if online.ai_used:
            notes.append("Online-requested ветка использовала AI по runtime-политике.")
        else:
            notes.append("Online-requested ветка осталась локальной или была заблокирована runtime-политикой.")
        if offline.intent == online.intent:
            notes.append("Intent стабилен между режимами.")
        else:
            notes.append("Intent отличается между режимами; требуется ревью сценария.")
        if case.expected_intent_fragment and not AIToggleComparisonService._matches_expected(case.expected_intent_fragment, offline.intent):
            notes.append(f"Ожидался intent fragment `{case.expected_intent_fragment}`, но получен `{offline.intent}`.")
        return tuple(notes)
