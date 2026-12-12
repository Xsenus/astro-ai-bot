"""Собирает ближайшие сверки отчётов и бесплатных проб."""

from collections.abc import Sequence
from datetime import UTC, datetime

from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import load_only

from app.models.order import Order
from app.models.report import Report
from app.models.report_practice import ReportPracticeProgress
from app.services.reports.aspect_notes import pending_aspect_reviews
from app.services.reports.interactive_practice import (
    finance_repeat_target,
    issued_practice,
    next_practice_child_support,
    next_practice_finance_followup,
    next_practice_pair_checkin,
    next_practice_finance_review,
    pending_practice_repeat,
    practice_summary,
)
from app.services.reports.month_journal import month_journal_purchase, report_month_reviews
from app.services.reports.saved_trials import pending_trial_reviews
from app.services.reports.solar_goal_measurements import next_solar_measurements
from app.services.reports.solar_journal import next_solar_reviews
from app.services.reports.solar_review import get_solar_months


def sort_practice_queue(items: list[dict]) -> list[dict]:
    """Сначала показывает назначенные даты, сохраняя порядок для одинаковых сроков."""
    return sorted(items, key=lambda item: (
        item["next_review_on"] or "9999-99-99", item["kind"] == "trial",
        -(item["trial"]["id"] if item["kind"] == "trial" else item["order"].id), item["kind"],
    ))


def trial_reviews_in_queue(reviews: list[dict]) -> list[dict]:
    """Показывает сохранённые пробы рядом с другими назначенными сверками."""
    return [
        {"kind": "trial", "trial": trial, "next_title": trial["step_title"], "next_review_on": trial["review_on"]}
        for trial in reviews
    ]


def practice_queue_query():
    """Берёт готовый отчёт или сохранённый расчёт оплаченного заказа вместе с прогрессом."""
    published_pdf = and_(Order.status.in_(("paid", "completed")), Report.status == "ready", Report.pdf_file_path != "")
    saved_months = and_(month_journal_purchase(), Report.status.in_(("ready", "pdf_failed")))
    return (
        select(Report, ReportPracticeProgress, Order).select_from(Order)
        .join(Report, and_(Report.order_id == Order.id, Report.bot_id == Order.bot_id, Report.user_id == Order.user_id))
        .outerjoin(ReportPracticeProgress, ReportPracticeProgress.report_id == Report.id)
        .where(Order.amount > 0, published_pdf | saved_months)
        .options(
            load_only(Report.order_id, Report.status, Report.pdf_file_path, Report.product_code, Report.chart_data,
                      Report.title, Report.content_text, Report.quality_status, Report.created_at, Report.bot_id,
                      Report.user_id),
            load_only(ReportPracticeProgress.plan_key, ReportPracticeProgress.starts_on, ReportPracticeProgress.completed_mask,
                      ReportPracticeProgress.extra_steps, ReportPracticeProgress.week_results,
                      ReportPracticeProgress.child_support_results, ReportPracticeProgress.repeat_reviews),
            load_only(Order.partner_profile_id, Order.status, Order.birth_profile_id, Order.child_focus),
        )
    )


async def collect_practice_queue(
    session: AsyncSession, rows: Sequence[tuple[Report, ReportPracticeProgress | None, Order]], *,
    now: datetime | None = None, suggest_start: bool = False,
) -> list[dict]:
    """Показывает одну открытую сверку каждого вида и при необходимости первый шаг."""
    if not rows:
        return []
    instant = now or datetime.now(UTC)
    solar_planners = {
        report.id: planner for report, _, order in rows
        if order.status in {"paid", "completed"} and (planner := get_solar_months(report))
    }
    solar_reviews = await next_solar_reviews(session, solar_planners, now=instant)
    measurement_reviews = await next_solar_measurements(session, solar_planners)
    month_reviews = await report_month_reviews(session, (
        report for report, _, order in rows if order.status in {"completed", "pdf_failed"}
    ), now=instant)
    queue = []
    unstarted = []
    for report, progress, order in rows:
        paired = order.partner_profile_id is not None
        context = {"order": order, "report": report}
        if solar := solar_reviews.get(report.id):
            queue.append({**context, "kind": "solar", **solar})
        if measurement := measurement_reviews.get(report.id):
            queue.append({**context, "kind": "solar-measurement", **measurement})
        if months := month_reviews.get(report.id):
            if months.upcoming:
                queue.append({**context, "kind": "report-month", "paired": paired, **months.upcoming})
            if months.unfinished:
                queue.append({**context, "kind": "unfinished-month", **months.unfinished[0]})
            if months.year_due:
                queue.append({**context, "kind": "report-year", **months.year_due})
            if months.year_followup:
                queue.append({**context, "kind": "report-year-followup", **months.year_followup})
        plan = await issued_practice(session, report, order, progress)
        if plan is None:
            continue
        if finance := next_practice_finance_review(plan, progress, now=instant):
            queue.append({**context, "kind": "finance", **finance})
        if followup := next_practice_finance_followup(plan, progress):
            queue.append({**context, "kind": "finance-followup", **followup})
        if support := next_practice_child_support(plan, progress):
            queue.append({**context, "kind": "child-support", **support})
        if checkin := next_practice_pair_checkin(plan, progress):
            queue.append({**context, "kind": "pair-checkin", **checkin})
        if revisit := pending_practice_repeat(plan, progress):
            number = revisit["week"]
            queue.append({**context, "kind": "practice-revisit", "next_review_on": revisit["day"],
                          "next_title": f"Повтор · {plan.steps[number - 1]['title']}"})
        repeat = finance_repeat_target(plan, progress) if (
            order.status in {"paid", "completed"} and progress and progress.starts_on
        ) else None
        if repeat:
            queue.append({
                **context, "kind": "finance-repeat", "next_week": repeat["week"],
                "next_title": "Повторный замер", "next_review_on": repeat["review_on"],
            })
        summary = practice_summary(plan, progress)
        if summary["next_week"] and (not repeat or summary["next_week"] != repeat["week"]):
            item = {**context, "kind": "practice", **summary}
            if summary["started"]:
                queue.append(item)
            elif suggest_start:
                unstarted.append(item)
    if not queue and unstarted:
        return [max(unstarted, key=lambda item: item["order"].id)]
    return sort_practice_queue(queue)


async def telegram_practice_queue(
    session: AsyncSession, *, bot_id: int, user_id: int, profile_id: int | None = None, report_id: int | None = None,
) -> list[dict]:
    """Подбирает сверки среди заказов и сохранённых проб этого аккаунта и бота."""
    query = practice_queue_query().where(Order.bot_id == bot_id, Order.user_id == user_id)
    if report_id is not None:
        query = query.where(Report.id == report_id, Order.web_payment_method.is_(None))
    if profile_id is not None:
        query = query.where(or_(Order.birth_profile_id == profile_id, Order.partner_profile_id == profile_id))
    rows = (await session.execute(query)).all()
    aspects = await pending_aspect_reviews(session, bot_id=bot_id, user_id=user_id, report_id=report_id)
    trials = await pending_trial_reviews(session, bot_id=bot_id, user_id=user_id) if report_id is None else []
    if profile_id is not None:
        aspects = [item for item in aspects if item["aspect_review"]["profile_id"] == profile_id]
        trials = [trial for trial in trials if profile_id in (trial["profile_id"], trial["partner_profile_id"])]
    paid = await collect_practice_queue(session, rows, suggest_start=report_id is None and not (aspects or trials))
    return sort_practice_queue([*paid, *aspects, *trial_reviews_in_queue(trials)])
