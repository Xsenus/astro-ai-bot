"""Собирает текстовый файл личных наблюдений из доступных карт."""

from datetime import date
from io import StringIO
from typing import Literal

from fastapi import Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.bot import Bot
from app.models.order import Order
from app.services.reports.chart_note_search import iter_chart_notes
from app.services.reports.practice_links import report_practice_link, telegram_house_review_url, telegram_practice_link

CHART_NOTES_FILENAME = "astro-ai-chart-observations.txt"
NO_CHART_NOTES = "Нет сохранённых наблюдений для выгрузки."


async def chart_notes_attachment(
    session: AsyncSession, bot: Bot, user_id: int, *, query: str = "", state: str = "all",
    kind: Literal["all", "house", "aspect"] = "all", web_order: Order | None = None,
) -> Response | None:
    """Выдаёт полный текст выбранных записей с адресом в исходном канале."""
    output = StringIO()
    current_report = None
    link = None
    async for note in iter_chart_notes(
        session, bot_id=bot.id, user_id=user_id, query=query, state=state, kind=kind,
        web_order_id=web_order.id if web_order else None,
    ):
        if current_report != note["report_id"]:
            if current_report is None:
                output.write("Astro AI · Наблюдения по карте\n")
            current_report = note["report_id"]
            output.write(f"\n{note['report_title']} · заказ №{note['order_id']}\n")
            link = report_practice_link(bot, web_order, current_report) if web_order else telegram_practice_link(bot, current_report)
        output.write(f"\n{note['chart_title']} · {note['title']}\n")
        if note["review_on"]:
            output.write(f"Дата сверки · {date.fromisoformat(note['review_on']):%d.%m.%Y}\n")
        if note["initial"]:
            label = "Что попробовал" if note["kind"] == "aspect" else "Первая запись"
            output.write(f"{label}\n{note['initial']}\n")
        if note["follow_up"]:
            output.write(f"Итог сверки\n{note['follow_up']}\n")
        if note["kind"] == "aspect":
            url = link.aspect_url(note["key"]) if link else None
        else:
            url = None if web_order else telegram_house_review_url(bot, current_report, note["key"])
        if url:
            output.write(f"Открыть запись · {url}\n")
    if current_report is None:
        return None
    return Response(output.getvalue(), media_type="text/plain", headers={
        "Cache-Control": "private, no-store",
        "Content-Disposition": f'attachment; filename="{CHART_NOTES_FILENAME}"',
        "X-Content-Type-Options": "nosniff",
    })
