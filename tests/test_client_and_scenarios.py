"""Проверки общего адреса Mini App и матрицы совместимости."""

from hashlib import sha256
from itertools import product

import httpx
import pytest
from fastapi import FastAPI

from app.api.routes import miniapp
from app.api.routes.miniapp_catalog import ASSETS, SCRIPT_PARTS
from app.services.analysis.answer_matrix import AnswerScenarioMatrixService


async def test_miniapp_exposes_only_the_complete_script_and_styles():
    """Браузер получает весь код по старому адресу и проверяет ETag без повторной загрузки."""
    app = FastAPI()
    app.include_router(miniapp.router)
    root = "/miniapp/assets/"
    scripts = sorted((ASSETS / "features").glob("*.js"))
    assert tuple(p.name for p in scripts) == SCRIPT_PARTS
    expected = (ASSETS / "miniapp.js").read_bytes() + b"".join(p.read_bytes() for p in scripts)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://local"
    ) as client:
        script = (await client.get(root + "miniapp.js")).raise_for_status()
        assert script.content == expected
        assert "javascript" in script.headers["content-type"]
        assert script.headers["x-content-type-options"] == "nosniff"
        tag = script.headers["etag"]
        assert tag == f'"{sha256(expected).hexdigest()}"'
        cached = await client.get(root + "miniapp.js", headers={"If-None-Match": tag})
        assert cached.status_code == 304 and not cached.content
        fresh = await client.get(root + "miniapp.js", headers={"If-None-Match": '"older"'})
        assert fresh.status_code == 200 and fresh.content == expected
        assert (await client.get(root + "miniapp.css")).content == (
            ASSETS / "miniapp.css"
        ).read_bytes()
        for name in ("index.html", SCRIPT_PARTS[0], "features/" + SCRIPT_PARTS[0]):
            assert (await client.get(root + name)).status_code == 404


def test_legacy_scenario_ids_are_unique_across_all_intent_families():
    """Сценарии поддержки и общие ответы имеют разные ключи даже для одинакового продукта."""
    service = AnswerScenarioMatrixService()
    rows = service.build_matrix()
    expected = set(
        product(service.channels, service.products, service.intent_families, service.ai_policies)
    )
    assert {(r.channel, r.product_code, r.intent_family, r.ai_policy) for r in rows} == expected
    assert len({r.scenario_id for r in rows}) == len(rows) == len(expected)
    assert all(row.text and not row.to_dict()["openai_required"] for row in rows)
    assert service.build_matrix(limit=2) == rows[:2]
    audit = service.audit_matrix()
    assert audit.passed and audit.to_dict()["scenario_count"] == len(rows)
    service.channels = ()
    assert set(service.audit_matrix().missing_axes) == {"channels", "scenarios"}


@pytest.mark.parametrize(
    "intent,family,action",
    [
        ("refund", "payment", "open_my_orders"),
        ("resend_pdf", "report", "open_my_reports"),
        ("anonymize", "privacy", "show_privacy"),
        ("healthcheck", "ops", "show_main_menu"),
        ("planet", "astrology", "show_main_menu"),
        ("prompt", "ai", "show_main_menu"),
        (None, "unknown", "human_support"),
    ],
)
def test_failed_checkout_keeps_safe_actions(intent, family, action):
    """При возврате доступна поддержка, запуск модели и повторное списание не требуются."""
    item = AnswerScenarioMatrixService().select_scenario(
        intent=intent, product_code="unavailable", payment_status="refunded", ai_allowed=True
    )
    assert item.intent_family == family and action in item.ui_actions
    assert item.human_required and item.product_code == "generic" and not item.openai_required
    assert "payment_status:refunded" in item.audit_tags
