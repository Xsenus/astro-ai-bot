"""Русский комментарий: доменный offline/online анализатор ASTRO AI.

Модуль нужен для безопасной диагностики сущностей без обязательного OpenAI: бот,
пользователь, заказ, платёж, отчёт, AI-генерация и системный health payload сначала
проверяются локальными правилами. Внешний AI может только дополнить краткое резюме,
если он явно разрешён настройками и параметром вызова.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from typing import Any

from app.config import settings
from app.services.ai.base import AIProvider
from app.services.ai.openai_provider import OpenAIProvider


@dataclass(frozen=True)
class DomainSignal:
    """Русский комментарий: один локальный диагностический сигнал анализа."""

    code: str
    severity: str
    message: str
    recommendation: str
    source: str = "offline_rules"


@dataclass(frozen=True)
class DomainAnalysisInput:
    """Русский комментарий: входные данные для анализа любой сущности MVP.

    `payload` специально остаётся обычным словарём, чтобы сервис можно было использовать
    из тестов, админки, smoke-скриптов и будущих API без привязки к ORM-сессии.
    """

    entity_type: str
    payload: dict[str, Any]
    context: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class DomainAnalysisReport:
    """Русский комментарий: нормализованный отчёт анализа для UI, логов и тестов."""

    entity_type: str
    status: str
    health_score: int
    summary: str
    signals: list[DomainSignal]
    ai_used: bool = False
    ai_skipped_reason: str | None = None
    ai_summary: str | None = None
    source: str = "offline_rules"
    safe_metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """Русский комментарий: возвращает JSON-ready словарь без секретов."""

        return {
            "entity_type": self.entity_type,
            "status": self.status,
            "health_score": self.health_score,
            "summary": self.summary,
            "signals": [signal.__dict__ for signal in self.signals],
            "ai_used": self.ai_used,
            "ai_skipped_reason": self.ai_skipped_reason,
            "ai_summary": self.ai_summary,
            "source": self.source,
            "safe_metadata": self.safe_metadata,
        }


class DomainAnalysisService:
    """Русский комментарий: анализирует данные проекта в offline-first режиме.

    Важное правило безопасности: локальные проверки всегда выполняются первыми и никогда
    не требуют сети. OpenAI-compatible provider можно использовать только как поясняющий
    слой, а не как источник критических решений по оплатам, приватности или статусам.
    """

    SUPPORTED_ENTITY_TYPES = {"bot", "user", "order", "payment", "report", "ai_generation", "system"}
    VALID_PAYMENT_PROVIDERS = {"mock", "yookassa", "prodamus", "telegram_stars"}
    VALID_ORDER_STATUSES = {
        "awaiting_payment",
        "pending_payment",
        "paid",
        "completed",
        "cancelled",
        "failed",
        "failed_quality_check",
    }
    VALID_PAYMENT_STATUSES = {"pending", "succeeded", "failed", "cancelled", "refunded"}
    VALID_REPORT_STATUSES = {"pending", "generating", "regenerating", "ready", "pdf_failed", "failed", "failed_quality_check"}
    CURRENCIES = {"RUB", "XTR", "USD", "EUR"}
    FORBIDDEN_TEXT_MARKERS = (
        "гарантированная прибыль",
        "точный диагноз",
        "неизбежная смерть",
        "обязательно разведетесь",
        "100% результат",
    )

    def __init__(self, provider: AIProvider | None = None):
        """Русский комментарий: provider внедряется в тестах; по умолчанию создаётся лениво."""

        self.provider = provider

    async def analyze(
        self,
        item: DomainAnalysisInput | dict[str, Any],
        *,
        entity_type: str | None = None,
        allow_external_ai: bool = False,
    ) -> DomainAnalysisReport:
        """Русский комментарий: выполняет offline-анализ и опциональное AI-резюме."""

        analysis_input = self._normalize_input(item, entity_type=entity_type)
        signals = self._offline_signals(analysis_input)
        status = self._status(signals)
        score = self._score(signals)
        summary = self._summary(analysis_input.entity_type, status, score, signals)
        metadata = self._safe_metadata(analysis_input)

        if not allow_external_ai:
            return DomainAnalysisReport(
                entity_type=analysis_input.entity_type,
                status=status,
                health_score=score,
                summary=summary,
                signals=signals,
                ai_used=False,
                ai_skipped_reason="external_ai_not_requested",
                source="offline_rules",
                safe_metadata=metadata,
            )

        if not self._external_ai_allowed():
            return DomainAnalysisReport(
                entity_type=analysis_input.entity_type,
                status=status,
                health_score=score,
                summary=summary,
                signals=signals,
                ai_used=False,
                ai_skipped_reason="external_ai_disabled_by_runtime_settings",
                source="offline_rules",
                safe_metadata=metadata,
            )

        ai_summary = await self._ai_summary(analysis_input, signals, summary)
        if not ai_summary:
            return DomainAnalysisReport(
                entity_type=analysis_input.entity_type,
                status=status,
                health_score=score,
                summary=summary,
                signals=signals,
                ai_used=False,
                ai_skipped_reason="ai_summary_failed",
                source="offline_rules",
                safe_metadata=metadata,
            )

        return DomainAnalysisReport(
            entity_type=analysis_input.entity_type,
            status=status,
            health_score=score,
            summary=summary,
            signals=signals,
            ai_used=True,
            ai_summary=ai_summary,
            source="offline_rules_plus_ai_summary",
            safe_metadata=metadata,
        )

    def _normalize_input(self, item: DomainAnalysisInput | dict[str, Any], *, entity_type: str | None) -> DomainAnalysisInput:
        """Русский комментарий: приводит разные входные формы к одному dataclass."""

        if isinstance(item, DomainAnalysisInput):
            return item
        normalized_type = (entity_type or item.get("entity_type") or "system").strip().lower()
        payload = dict(item.get("payload") or item)
        payload.pop("entity_type", None)
        payload.pop("payload", None)
        return DomainAnalysisInput(entity_type=normalized_type, payload=payload, context={})

    def _offline_signals(self, item: DomainAnalysisInput) -> list[DomainSignal]:
        """Русский комментарий: выбирает набор локальных правил по типу сущности."""

        entity_type = item.entity_type.strip().lower()
        payload = item.payload
        signals: list[DomainSignal] = []
        if entity_type not in self.SUPPORTED_ENTITY_TYPES:
            return [
                self._signal(
                    "unknown_entity_type",
                    "warning",
                    f"Тип сущности `{entity_type}` не входит в поддерживаемый набор.",
                    "Проверьте источник данных или добавьте отдельный rule-set для нового типа.",
                )
            ]

        if entity_type in {"bot", "user", "order", "payment", "report", "ai_generation"} and not payload.get("bot_id"):
            signals.append(self._signal("missing_bot_id", "error", "У сущности отсутствует bot_id.", "Сохраните bot_id для multi-bot изоляции."))

        method = getattr(self, f"_signals_for_{entity_type}")
        signals.extend(method(payload, item.context))
        if not signals:
            signals.append(self._signal("no_issues", "info", "Локальные правила не нашли проблем.", "Продолжайте стандартный workflow."))
        return signals

    def _signals_for_bot(self, payload: dict[str, Any], context: dict[str, Any]) -> list[DomainSignal]:
        """Русский комментарий: проверяет runtime-конфигурацию Telegram-бота."""

        signals: list[DomainSignal] = []
        if payload.get("status") == "active" and not payload.get("has_token") and payload.get("telegram_runtime_enabled"):
            signals.append(self._signal("active_bot_without_token", "warning", "Активный бот не имеет Telegram token.", "Добавьте token или отключите runtime для этого бота."))
        if not payload.get("active_payment_provider"):
            signals.append(self._signal("missing_payment_provider", "warning", "У бота нет активного payment provider.", "Включите mock для staging или sandbox/live provider для проверки."))
        if payload.get("active_payment_provider") == "mock" and payload.get("app_env") == "production":
            signals.append(self._signal("production_mock_provider", "critical", "В production активен mock provider.", "Отключите mock и настройте sandbox/live provider."))
        if payload.get("webhook_enabled") and not payload.get("webhook_secret_configured"):
            signals.append(self._signal("webhook_secret_missing", "error", "Webhook включён без секрета.", "Сгенерируйте и сохраните webhook secret."))
        return signals

    def _signals_for_user(self, payload: dict[str, Any], context: dict[str, Any]) -> list[DomainSignal]:
        """Русский комментарий: проверяет пользовательский профиль и приватность."""

        signals: list[DomainSignal] = []
        if not payload.get("telegram_id") and not payload.get("anonymized"):
            signals.append(self._signal("missing_telegram_id", "warning", "У пользователя нет telegram_id.", "Проверьте источник создания пользователя."))
        if int(payload.get("birth_profile_count") or 0) == 0 and not payload.get("anonymized"):
            signals.append(self._signal("missing_birth_profile", "info", "У пользователя ещё нет профиля рождения.", "Попросите пройти /profile перед покупкой отчёта."))
        if payload.get("deletion_requested") and not payload.get("anonymized"):
            signals.append(self._signal("pending_anonymization", "warning", "Запрошено удаление данных, но пользователь не анонимизирован.", "Запустите admin anonymize action и проверьте связанные отчёты/платежи."))
        return signals

    def _signals_for_order(self, payload: dict[str, Any], context: dict[str, Any]) -> list[DomainSignal]:
        """Русский комментарий: проверяет заказ, суммы, связи и lifecycle отчёта."""

        signals: list[DomainSignal] = []
        status = str(payload.get("status") or "")
        if status and status not in self.VALID_ORDER_STATUSES:
            signals.append(self._signal("unknown_order_status", "warning", f"Неизвестный статус заказа: {status}.", "Проверьте enum/status mapping."))
        amount = self._decimal(payload.get("amount"))
        if amount is not None and amount < 0:
            signals.append(self._signal("negative_order_amount", "critical", "Сумма заказа отрицательная.", "Заблокируйте обработку и проверьте источник суммы."))
        if str(payload.get("currency") or "RUB").upper() not in self.CURRENCIES:
            signals.append(self._signal("unknown_currency", "warning", "В заказе неизвестная валюта.", "Проверьте product/payment currency mapping."))
        if status == "completed" and not payload.get("completed_at"):
            signals.append(self._signal("completed_without_timestamp", "warning", "Заказ completed без completed_at.", "Заполните timestamp при финализации заказа."))
        if status in {"paid", "completed"} and int(payload.get("report_count") or 0) == 0:
            signals.append(self._signal("paid_order_without_report", "error", "Оплаченный заказ не имеет отчёта.", "Запустите report generation или проверьте failed_quality_check."))
        if int(payload.get("succeeded_payment_count") or 0) > 1:
            signals.append(self._signal("duplicate_successful_payments", "warning", "У заказа больше одного успешного платежа.", "Проверьте idempotency и возможный refund/support сценарий."))
        signals.extend(self._bot_consistency_signals(payload, ("user_bot_id", "product_bot_id", "birth_profile_bot_id")))
        return signals

    def _signals_for_payment(self, payload: dict[str, Any], context: dict[str, Any]) -> list[DomainSignal]:
        """Русский комментарий: проверяет платёж, provider и webhook-инварианты."""

        signals: list[DomainSignal] = []
        provider = str(payload.get("provider") or "")
        status = str(payload.get("status") or "")
        if provider and provider not in self.VALID_PAYMENT_PROVIDERS:
            signals.append(self._signal("unknown_payment_provider", "error", f"Неизвестный provider: {provider}.", "Не откатывайтесь к mock; исправьте настройку provider."))
        if status and status not in self.VALID_PAYMENT_STATUSES:
            signals.append(self._signal("unknown_payment_status", "warning", f"Неизвестный статус платежа: {status}.", "Проверьте normalize_status provider-а."))
        if status == "succeeded" and not payload.get("provider_payment_id"):
            signals.append(self._signal("succeeded_without_provider_id", "warning", "У успешного платежа нет provider_payment_id.", "Сохраняйте внешний идентификатор для сверки и support."))
        if payload.get("signature_valid") is False:
            signals.append(self._signal("invalid_webhook_signature", "critical", "Webhook подпись невалидна.", "Отклоните событие и проверьте webhook_secret."))
        expected_amount = self._decimal(payload.get("expected_amount"))
        actual_amount = self._decimal(payload.get("amount"))
        expected_currency = str(payload.get("expected_currency") or "").upper()
        actual_currency = str(payload.get("currency") or "").upper()
        computed_amount_mismatch = expected_amount is not None and actual_amount is not None and expected_amount != actual_amount
        computed_currency_mismatch = bool(expected_currency and actual_currency and expected_currency != actual_currency)
        if (
            payload.get("amount_mismatch")
            or payload.get("currency_mismatch")
            or payload.get("bot_mismatch")
            or payload.get("order_mismatch")
            or computed_amount_mismatch
            or computed_currency_mismatch
        ):
            signals.append(self._signal("payment_invariant_mismatch", "critical", "Платёж не совпал с заказом по сумме/валюте/bot/order.", "Не завершайте заказ; проверьте payload и настройки провайдера."))
        return signals

    def _signals_for_report(self, payload: dict[str, Any], context: dict[str, Any]) -> list[DomainSignal]:
        """Русский комментарий: проверяет готовность, качество и безопасность отчёта."""

        signals: list[DomainSignal] = []
        status = str(payload.get("status") or "")
        quality = str(payload.get("quality_status") or "")
        text = str(payload.get("content_text") or "")
        if status and status not in self.VALID_REPORT_STATUSES:
            signals.append(self._signal("unknown_report_status", "warning", f"Неизвестный статус отчёта: {status}.", "Проверьте lifecycle отчётов."))
        if status == "ready" and not payload.get("pdf_file_exists"):
            signals.append(self._signal("ready_report_without_pdf", "warning", "Отчёт ready, но PDF отсутствует.", "Пересоберите только PDF без нового AI-вызова."))
        if status == "pdf_failed" and text:
            signals.append(self._signal("pdf_rerender_available", "info", "Текст отчёта есть, но PDF не собран.", "Запустите PDF rerender без повторной генерации AI."))
        if quality == "failed" or status == "failed_quality_check":
            signals.append(self._signal("quality_failed", "critical", "Отчёт не прошёл quality check.", "Не отправляйте PDF пользователю; откройте report detail и исправьте prompt/контент."))
        if text and len(text) < 300 and payload.get("product_code") != "free_mini_report":
            signals.append(self._signal("report_too_short", "warning", "Текст платного отчёта слишком короткий.", "Проверьте prompt, provider output limit и fallback-шаблон."))
        lowered = text.lower()
        for marker in self.FORBIDDEN_TEXT_MARKERS:
            if marker in lowered:
                signals.append(self._signal("forbidden_report_claim", "critical", f"В отчёте найдена запрещённая формулировка: {marker}.", "Остановите доставку и перепроверьте safety rules."))
                break
        return signals

    def _signals_for_ai_generation(self, payload: dict[str, Any], context: dict[str, Any]) -> list[DomainSignal]:
        """Русский комментарий: проверяет AI/caching-cost события без обращения к OpenAI."""

        signals: list[DomainSignal] = []
        if payload.get("ai_used") and not payload.get("allow_live_ai_calls", settings.allow_live_ai_calls):
            signals.append(self._signal("ai_used_while_disabled", "critical", "AI-вызов отмечен при выключенных live AI calls.", "Проверьте роутинг provider и policy fail-closed."))
        if payload.get("generation_source") == "cache_hit" and (int(payload.get("input_tokens") or 0) or int(payload.get("output_tokens") or 0)):
            signals.append(self._signal("cache_hit_has_tokens", "warning", "Cache hit содержит новые токены.", "Для cache_hit fresh input/output tokens должны быть нулевыми."))
        if int(payload.get("input_tokens") or 0) > settings.ai_max_input_tokens:
            signals.append(self._signal("input_tokens_exceeded", "warning", "input_tokens превышают лимит настроек.", "Сократите prompt/context перед внешним AI."))
        if int(payload.get("output_tokens") or 0) > settings.ai_max_output_tokens:
            signals.append(self._signal("output_tokens_exceeded", "warning", "output_tokens превышают лимит настроек.", "Снизьте max output tokens для продукта."))
        cost = self._decimal(payload.get("cost_estimate")) or Decimal("0")
        if cost > Decimal("1.00"):
            signals.append(self._signal("high_ai_cost", "warning", "Оценка стоимости AI-генерации выше $1.", "Проверьте cache hit rate, product allowlist и output limits."))
        return signals

    def _signals_for_system(self, payload: dict[str, Any], context: dict[str, Any]) -> list[DomainSignal]:
        """Русский комментарий: проверяет health/smoke payload системы."""

        signals: list[DomainSignal] = []
        for key in ("health", "api_health", "db_health"):
            if payload.get(key) is False:
                signals.append(self._signal(f"{key}_failed", "critical", f"Проверка {key} не прошла.", "Остановите rollout и проверьте Docker logs."))
        if payload.get("docker_validation_passed") is False:
            signals.append(self._signal("docker_validation_missing", "warning", "Docker validation ещё не прошла.", "Не присваивайте staging-ready до зелёного staging_check.sh."))
        if payload.get("staging_ready") and not payload.get("docker_validation_passed"):
            signals.append(self._signal("staging_ready_without_docker", "critical", "staging-ready выставлен без Docker validation.", "Снимите статус и выполните ./scripts/staging_check.sh."))
        return signals

    def _bot_consistency_signals(self, payload: dict[str, Any], keys: tuple[str, ...]) -> list[DomainSignal]:
        """Русский комментарий: проверяет, что связанные сущности принадлежат тому же bot_id."""

        bot_id = payload.get("bot_id")
        signals: list[DomainSignal] = []
        if not bot_id:
            return signals
        for key in keys:
            linked = payload.get(key)
            if linked is not None and linked != bot_id:
                signals.append(self._signal("bot_id_mismatch", "critical", f"Поле {key}={linked} не совпадает с bot_id={bot_id}.", "Заблокируйте операцию и проверьте multi-bot изоляцию."))
        return signals

    def _external_ai_allowed(self) -> bool:
        """Русский комментарий: единая fail-closed проверка перед AI-резюме."""

        return bool(settings.allow_live_ai_calls and settings.ai_provider == "openai")

    async def _ai_summary(self, item: DomainAnalysisInput, signals: list[DomainSignal], summary: str) -> str | None:
        """Русский комментарий: создаёт необязательное пояснение AI поверх локальных сигналов."""

        provider = self.provider or OpenAIProvider()
        payload = {
            "entity_type": item.entity_type,
            "summary": summary,
            "signals": [signal.__dict__ for signal in signals],
            "context": self._safe_metadata(item),
        }
        result = await provider.generate_text(
            "Ты помощник эксплуатации ASTRO AI. Кратко объясни локальные диагностические сигналы. Не меняй статусы.",
            json.dumps(payload, ensure_ascii=False, sort_keys=True),
            metadata={"feature": "domain_analysis", "entity_type": item.entity_type},
        )
        if result.error_code or not result.content_text.strip():
            return None
        return result.content_text.strip()[:2000]

    def _safe_metadata(self, item: DomainAnalysisInput) -> dict[str, Any]:
        """Русский комментарий: оставляет только безопасные поля для логов и AI."""

        allowed = {"bot_id", "user_id", "order_id", "payment_id", "report_id", "product_code", "status"}
        safe = {key: item.payload.get(key) for key in allowed if key in item.payload}
        for key in ("environment", "source", "stage"):
            if key in item.context:
                safe[key] = item.context[key]
        return safe

    def _status(self, signals: list[DomainSignal]) -> str:
        """Русский комментарий: нормализует severity-список в общий статус."""

        severities = {signal.severity for signal in signals}
        if "critical" in severities or "error" in severities:
            return "critical"
        if "warning" in severities:
            return "warning"
        return "ok"

    def _score(self, signals: list[DomainSignal]) -> int:
        """Русский комментарий: считает простой health score для сортировки проблем."""

        penalty = {"critical": 35, "error": 25, "warning": 10, "info": 0}
        score = 100 - sum(penalty.get(signal.severity, 0) for signal in signals)
        return max(0, min(100, score))

    def _summary(self, entity_type: str, status: str, score: int, signals: list[DomainSignal]) -> str:
        """Русский комментарий: строит короткое человекочитаемое резюме."""

        if status == "ok":
            return f"{entity_type}: локальный анализ не нашёл блокирующих проблем, score={score}."
        top = next((signal for signal in signals if signal.severity in {"critical", "error", "warning"}), signals[0])
        return f"{entity_type}: статус {status}, score={score}. Главный сигнал: {top.message}"

    def _decimal(self, value: Any) -> Decimal | None:
        """Русский комментарий: безопасно приводит сумму к Decimal для локальных проверок."""

        if value is None or value == "":
            return None
        try:
            return Decimal(str(value))
        except (InvalidOperation, ValueError):
            return None

    def _signal(self, code: str, severity: str, message: str, recommendation: str) -> DomainSignal:
        """Русский комментарий: фабрика сигналов, чтобы сообщения были единообразными."""

        return DomainSignal(code=code, severity=severity, message=message, recommendation=recommendation)
