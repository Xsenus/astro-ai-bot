#!/usr/bin/env python
"""Русский комментарий: офлайн-evaluation набор для анализа сообщений ASTRO AI.

Скрипт проверяет, что типовые пользовательские формулировки закрываются локально:
OpenAI не используется, ответ не пустой, intent/source соответствуют ожиданиям, а
неизвестный текст безопасно уходит в fallback/поддержку.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.services.analysis import AnswerRequest, ScenarioPlanner

EVAL_PATH = Path("docs/analysis_eval_cases.json")
REPORT_PATH = Path("docs/ANALYSIS_EVALUATION_SUITE.md")


@dataclass(frozen=True)
class EvalCase:
    """Русский комментарий: один кейс оценки локального анализатора."""

    code: str
    text: str
    expected_any: tuple[str, ...]
    expect_ai_used: bool = False
    expect_support: bool | None = None
    channel: str = "telegram"
    product_code: str | None = None


DEFAULT_CASES: tuple[EvalCase, ...] = (
    EvalCase("payment_pending_ru", "Оплатил, но отчёт не пришёл", ("payment", "оплат")),
    EvalCase("payment_duplicate_ru", "Списали деньги два раза", ("duplicate", "payment", "оплат"), expect_support=True),
    EvalCase("report_resend_ru", "Пришлите PDF ещё раз", ("report", "pdf", "отч")),
    EvalCase("privacy_delete_ru", "Хочу удалить все персональные данные", ("privacy", "delete", "аноним"), expect_support=True),
    EvalCase("ai_cost_ru", "Как сократить расходы OpenAI и использовать кэш?", ("ai", "openai", "cache")),
    EvalCase("birth_time_ru", "Я не знаю точное время рождения", ("birth", "time", "рожден")),
    EvalCase("city_error_ru", "Бот не принимает город рождения", ("city", "город")),
    EvalCase("ascendant_ru", "Что такое асцендент?", ("ascendant", "асцендент")),
    EvalCase("yookassa_ru", "YooKassa webhook вернул ошибку подписи", ("yookassa", "webhook", "signature"), channel="admin"),
    EvalCase("prodamus_ru", "Prodamus оплата pending", ("prodamus", "payment", "pending"), channel="admin"),
    EvalCase("telegram_stars_ru", "Telegram Stars successful_payment не обработался", ("telegram", "stars", "payment"), channel="admin"),
    EvalCase("docker_health_ru", "health/db падает в docker compose", ("docker", "health", "db"), channel="admin"),
    EvalCase("alembic_ru", "alembic upgrade head падает", ("alembic", "migration"), channel="admin"),
    EvalCase("staging_ready_ru", "Можно ли ставить staging-ready без Docker?", ("staging", "docker"), channel="admin"),
    EvalCase("finance_product_ru", "Что входит в финансовый отчёт?", ("finance", "финанс"), product_code="finance_report"),
    EvalCase("relationship_product_ru", "Расскажи про совместимость и отношения", ("relationship", "отнош"), product_code="relationship_report"),
    EvalCase("child_product_ru", "Безопасен ли детский отчёт?", ("child", "дет"), product_code="child_report"),
    EvalCase("solar_product_ru", "Что такое соляр на год?", ("solar", "соляр"), product_code="solar_year_report"),
    EvalCase("vip_product_ru", "Чем VIP отличается от обычного отчёта?", ("vip", "all"), product_code="vip_all_reports"),
    EvalCase("unknown_safe_ru", "зеленый камертон 4815162342", ("unknown",), expect_support=True),
)


def ensure_eval_file(path: Path = EVAL_PATH) -> list[EvalCase]:
    """Русский комментарий: создать eval JSON, если его ещё нет, и вернуть кейсы."""

    if not path.exists():
        payload = [
            {
                **asdict(case),
                "expected_any": list(case.expected_any),
            }
            for case in DEFAULT_CASES
        ]
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    raw = json.loads(path.read_text(encoding="utf-8"))
    return [
        EvalCase(
            code=str(item["code"]),
            text=str(item["text"]),
            expected_any=tuple(str(value) for value in item.get("expected_any", [])),
            expect_ai_used=bool(item.get("expect_ai_used", False)),
            expect_support=item.get("expect_support"),
            channel=str(item.get("channel") or "telegram"),
            product_code=item.get("product_code"),
        )
        for item in raw
    ]


async def run_eval(cases: list[EvalCase]) -> list[dict[str, Any]]:
    """Русский комментарий: выполнить evaluation через реальный ScenarioPlanner без сети."""

    planner = ScenarioPlanner()
    results: list[dict[str, Any]] = []
    for case in cases:
        plan = await planner.plan_for_request(
            AnswerRequest(
                text=case.text,
                channel=case.channel,
                context={"product_code": case.product_code} if case.product_code else {},
                allow_external_ai=False,
            )
        )
        payload = plan.to_dict()
        haystack = json.dumps(payload, ensure_ascii=False).lower()
        matched = any(expected.lower() in haystack for expected in case.expected_any)
        ok = matched and bool(payload.get("primary_text")) and payload.get("ai_used") is case.expect_ai_used
        if case.expect_support is not None:
            ok = ok and bool(payload.get("needs_human_support")) is bool(case.expect_support)
        results.append({"case": asdict(case), "ok": ok, "plan": payload})
    return results


def render_report(results: list[dict[str, Any]]) -> str:
    """Русский комментарий: сформировать Markdown-отчёт по offline evaluation."""

    passed = sum(1 for item in results if item["ok"])
    lines = [
        "# Offline/Online analysis evaluation suite",
        "",
        "Документ генерируется командой `python scripts/analysis_eval_suite.py`.",
        "Evaluation подтверждает, что типовые обращения закрываются локально и не используют OpenAI.",
        "",
        f"- Кейсов: `{len(results)}`",
        f"- Успешно: `{passed}`",
        f"- AI used: `{sum(1 for item in results if item['plan'].get('ai_used'))}`",
        "",
        "## Кейсы",
        "",
    ]
    for item in results:
        case = item["case"]
        plan = item["plan"]
        lines.extend(
            [
                f"### `{case['code']}` — {'OK' if item['ok'] else 'FAIL'}",
                "",
                f"- text: {case['text']}",
                f"- source: `{plan.get('source')}`",
                f"- next_step: `{plan.get('next_step', {}).get('code')}`",
                f"- ai_used: `{plan.get('ai_used')}`",
                f"- support: `{plan.get('needs_human_support')}`",
                "",
            ]
        )
    return "\n".join(lines).rstrip() + "\n"


def main() -> int:
    """Русский комментарий: CLI entrypoint для evaluation и CI quality gate."""

    parser = argparse.ArgumentParser(description="Run local ASTRO analysis evaluation suite.")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    cases = ensure_eval_file()
    results = asyncio.run(run_eval(cases))
    if args.json:
        print(json.dumps(results, ensure_ascii=False, indent=2))
    else:
        report = render_report(results)
        if args.check:
            if not REPORT_PATH.exists() or REPORT_PATH.read_text(encoding="utf-8") != report:
                raise SystemExit("docs/ANALYSIS_EVALUATION_SUITE.md is out of sync. Run: python scripts/analysis_eval_suite.py")
            print(f"[analysis-eval] passed {sum(1 for item in results if item['ok'])}/{len(results)}")
        else:
            REPORT_PATH.write_text(report, encoding="utf-8")
            print(f"[analysis-eval] generated {sum(1 for item in results if item['ok'])}/{len(results)}")
    failed = [item for item in results if not item["ok"]]
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
