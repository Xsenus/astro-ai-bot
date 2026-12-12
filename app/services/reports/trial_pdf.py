"""Собирает рабочий лист по снимку бесплатной пробы."""

import asyncio
import json
from base64 import urlsafe_b64decode, urlsafe_b64encode
from dataclasses import asdict
from hmac import compare_digest, digest
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

from app.config import settings
from app.services.reports.celestial import celestial_art
from app.services.reports.pdf_generator import pdf_rendering_runtime
from app.services.reports.trial import ReportTrial


_templates = Environment(
    loader=FileSystemLoader(Path(__file__).resolve().parents[3] / "templates/reports"),
    autoescape=select_autoescape(["html"]),
)

TRIAL_WORKSHEET_TOKEN_LIMIT = 24_000
INVALID_WEB_TRIAL = "Лист недоступен. Открой бесплатную пробу заново."


def _web_trial_signature(payload: str, *, bot_id: int, product_id: int, browser_token: str) -> str:
    """Привязывает подпись листа к витрине, программе и текущему браузеру."""
    message = f"web-trial-worksheet:v1:{bot_id}:{product_id}:{browser_token}:{payload}"
    return digest(settings.secret_key.encode(), message.encode(), "sha256").hex()


def issue_web_trial_worksheet_token(
    trial: ReportTrial, *, bot_id: int, product_id: int, browser_token: str, title: str, paired: bool,
    form_key: str | None = None,
) -> str:
    """Подписывает показанную пробу, не включая исходную анкету или cookie."""
    snapshot = {"title": title, "trial": asdict(trial), "paired": paired}
    if form_key is not None:
        snapshot["form_key"] = form_key
    payload = urlsafe_b64encode(json.dumps(snapshot, ensure_ascii=False, separators=(",", ":")).encode()).decode()
    signature = _web_trial_signature(payload, bot_id=bot_id, product_id=product_id, browser_token=browser_token)
    return f"{payload}.{signature}"


def verify_web_trial_worksheet_token(token: str, *, bot_id: int, product_id: int, browser_token: str) -> dict:
    """Восстанавливает только лист, подписанный для той же страницы и сессии."""
    payload, separator, signature = token.partition(".")
    expected = _web_trial_signature(payload, bot_id=bot_id, product_id=product_id, browser_token=browser_token)
    if not separator or not signature.isascii() or not compare_digest(expected, signature):
        raise ValueError(INVALID_WEB_TRIAL)
    return json.loads(urlsafe_b64decode(payload))


def trial_worksheet_html(snapshot: dict, *, sample_theme: str | None = None) -> str:
    """Берёт только показанное упражнение, общие расчёты и пустые поля для наблюдений."""
    trial = snapshot["trial"]
    step = trial["step"]
    title = snapshot["title"]
    paired = snapshot.get("paired", bool(snapshot.get("selection", {}).get("partner_profile_id")))
    worksheet = trial.get("worksheet")
    return _templates.get_template("trial-worksheet.html").render(
        title=title, step=step, context=trial.get("context", ()), sample=sample_theme is not None,
        month_practice=trial.get("month_practice"), worksheet=worksheet,
        review_in_fields=bool(worksheet and any(label.casefold().startswith("дата") for label, _ in worksheet["fields"])),
        art=celestial_art(sample_theme or ("binary" if paired else "orbit"), f"{title}|{step['title']}"),
    )


async def render_trial_worksheet(snapshot: dict) -> bytes:
    """Печатает лист в общей очереди Chromium и возвращает байты без временного файла."""
    timeout = max(settings.pdf_generation_timeout_seconds, 1)
    html = trial_worksheet_html(snapshot)
    async with asyncio.timeout(timeout + 2), pdf_rendering_runtime() as renderer:
        return await renderer.render(html, timeout * 1000)
