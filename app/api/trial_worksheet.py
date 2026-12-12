"""Выдаёт приватные листы бесплатных проб через общую очередь PDF."""

import logging

from fastapi import HTTPException, Request
from fastapi.responses import Response
from playwright.async_api import Error as PlaywrightError
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.reports.trial_pdf import render_trial_worksheet

logger = logging.getLogger(__name__)


async def trial_pdf_response(
    request: Request, session: AsyncSession, snapshot: dict, *, private_headers: dict[str, str],
) -> Response:
    """Освобождает подключение перед печатью и ограничивает параллельные пробы."""
    await session.rollback()
    slot = request.app.state.trial_pdf_slot
    if slot.locked():
        raise HTTPException(429, "Другой лист ещё готовится. Попробуй через несколько секунд.", headers=private_headers)
    try:
        async with slot:
            pdf = await render_trial_worksheet(snapshot)
    except (PlaywrightError, TimeoutError) as exc:
        logger.warning("Trial worksheet PDF unavailable (%s)", type(exc).__name__)
        raise HTTPException(
            503, "Лист PDF временно недоступен. Попробуй немного позже.", headers=private_headers,
        ) from exc
    return Response(pdf, media_type="application/pdf", headers={
        **private_headers, "X-Content-Type-Options": "nosniff",
        "Content-Disposition": 'attachment; filename="astro-ai-trial-worksheet.pdf"',
    })
