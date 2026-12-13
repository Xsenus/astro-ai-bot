"""Печатает локализованные образцы и листы практики по вымышленным анкетам."""

import argparse
import asyncio
import hashlib
import json
import os
from datetime import date, datetime, time
from pathlib import Path
from types import SimpleNamespace
from zoneinfo import ZoneInfo

from playwright.async_api import async_playwright

from app.localization import LANGUAGES
from app.services.reports.international import edition
from app.services.reports.renderer import ReportRenderer
from scripts.build_report_samples import (
    ADULT, CHILD, DATE_ONLY_VARIANTS, PAIR_SAMPLE, PARTNER, SAMPLES, SAMPLE_VARIANTS,
    child_sample_focus, finance_sample_focus, natal_ephemeris, pair_report_snapshot, report_snapshot,
)


def sample_data(name: str, today: date) -> tuple[str, dict, dict]:
    """Рассчитывает тот же синтетический профиль, что и русская версия."""
    variant = SAMPLE_VARIANTS[name]
    pair = variant == PAIR_SAMPLE
    product = "relationship_report" if pair else variant
    child = product == "child_report"
    profile = dict(CHILD if child else ADULT)
    partner = dict(PARTNER)
    if name in DATE_ONLY_VARIANTS:
        profile["birth_time"] = partner["birth_time"] = None
    now = datetime.combine(today, time(12), ZoneInfo(profile["timezone"]))
    astro = natal_ephemeris(profile, product_code=product, as_of=today,
                            include_birth_time_comparison=product != "free_mini_report")
    snapshot = report_snapshot(astro, profile, product_code=product, now=now,
                               finance_focus=finance_sample_focus(name), child_focus=child_sample_focus(name))
    if pair:
        snapshot = pair_report_snapshot(snapshot, profile, partner, now=now)
        profile["partner_name"] = "Mikhail"
    profile.update(name="Lev" if child else "Anna", birth_city="Novosibirsk")
    return product, profile, snapshot


async def generate(directory: Path, today: date) -> None:
    """Собирает комплект отдельно от каталога, который уже обслуживает клиентов."""
    renderer = ReportRenderer()
    samples = {name: sample_data(name, today) for name in SAMPLE_VARIANTS}
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(executable_path=os.environ.get("ASTRO_QA_CHROMIUM") or None)
        page = await browser.new_page()
        await page.emulate_media(media="print")
        for code in LANGUAGES:
            if code == "ru":
                continue
            root = directory / code
            (root / "worksheets").mkdir(parents=True, exist_ok=True)
            index = {}
            for name, (product, profile, snapshot) in samples.items():
                book = edition(code, product, snapshot)
                record = index[name] = dict(title=book["title"], page_count=len(book["pages"]) + 1,
                    calculation=[[today.isoformat(), snapshot["source"]]], chapters=[
                        dict(heading=p["heading"], paragraphs=[p["lead"]] if p["lead"] else [],
                             bullets=[a + " — " + b for a, b in p["rows"]], page=i)
                        for i, p in enumerate(book["pages"], 2)
                    ])
                for sheet in (False, True):
                    if sheet:
                        if product == "free_mini_report":
                            continue
                        book = edition(code, product, snapshot, worksheet=True)
                        book["pages"] = [p for p in book["pages"] if p["kind"] in ("exercise", "journal")][:2]
                    book["sample"] = True
                    html = renderer.render_html(bot=SimpleNamespace(brand_name="AstroPocherk"), product_code=product,
                        title=book["title"], profile=profile, chart_data={"edition": book},
                        content_text="", visual_theme=SAMPLES[SAMPLE_VARIANTS[name]][0])
                    await page.set_content(html)
                    await page.evaluate("document.fonts.ready")
                    overflow = await page.evaluate("""Array.from(document.querySelectorAll('section')).map(s => {
                      const limit = s.querySelector('footer').getBoundingClientRect().top;
                      return Math.ceil(Math.max(...Array.from(s.children).filter(n => n.tagName !== 'FOOTER')
                        .map(n => n.getBoundingClientRect().bottom)) - limit);
                    })""")
                    if max(overflow) > 0:
                        raise ValueError((code, name, sheet, overflow))
                    pdf = await page.pdf(format="A4", print_background=True, outline=True)
                    target = root / "worksheets" if sheet else root
                    (target / f"{name}.pdf").write_bytes(pdf)
                    record["worksheet_sha256" if sheet else "pdf_sha256"] = hashlib.sha256(pdf).hexdigest()
            (root / "reading.json").write_text(json.dumps(index, ensure_ascii=False), encoding="utf-8")
            print(code, len(index), flush=True)
        await browser.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--date", type=date.fromisoformat, required=True)
    args = parser.parse_args()
    asyncio.run(generate(args.output, args.date))
