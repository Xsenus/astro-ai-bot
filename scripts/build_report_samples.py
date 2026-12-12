"""Собирает образцы по вымышленным анкетам и сверяет ссылки с PDF."""

import argparse
import asyncio
import os
import re
from dataclasses import asdict
from datetime import date, datetime, time
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from zoneinfo import ZoneInfo

from app.services.ai.base import AIReportRequest
from app.services.ai.mock_provider import MockAIProvider
from app.services.astro.ephemeris import natal_ephemeris
from app.services.astro.numerology import month_review_day
from app.services.reports.calculation_facts import with_report_text_origin
from app.services.reports.career import CAREER_PRODUCT
from app.services.reports.child_observations import CHILD_FOCUS_LABELS, CHILD_PRODUCT
from app.services.reports.order_report_service import REPORT_TITLES
from app.services.reports.pdf_generator import PDFGenerator, pdf_rendering_runtime
from app.services.reports.quality_checker import ReportQualityChecker
from app.services.reports.renderer import ReportRenderer
from app.services.reports.finance_focus import FINANCE_FOCUS_LABELS, FINANCE_PRODUCT
from app.services.reports.samples import (
    CHILD_SAMPLE_CODES, DATE_ONLY_SAMPLES, FINANCE_SAMPLE_CODES, PAIR_SAMPLE, SAMPLES_DIRECTORY,
    child_sample_focus, finance_sample_focus,
)
from app.services.reports.snapshot import pair_report_snapshot, report_snapshot
from app.services.reports.trial import TRIAL_STEPS, trial_from_report_snapshot
from app.services.reports.trial_pdf import trial_worksheet_html
from scripts.publish_report_samples import publish_samples, read_sample_index, write_sample_index

SAMPLES = {
    "free_mini_report": ("mars", ("3 персональных инсайта", "Проба на 7 дней")),
    "finance_report": ("saturn", ("Разбор источников дохода", "Как оценить пробу")),
    CAREER_PRODUCT: ("atlas", ("Роли, которые хочется проверить", "Навык, который можно показать")),
    "relationship_report": ("comet", ("Потребности в отношениях", "Сценарий разговора", "Проверка договорённостей")),
    PAIR_SAMPLE: ("orion", ()),
    "child_report": ("dawn", ("Обучение и мотивация", "Как проверить способ поддержки")),
    "solar_year_report": ("corona", ("Главная тема года", "Солнечное возвращение")),
    "vip_all_reports": ("galaxy", ("Общая карта действий", "Проверка через месяц")),
}
FULL_SAMPLES = {
    **{code: code for code in SAMPLES},
    **dict.fromkeys(FINANCE_SAMPLE_CODES.values(), FINANCE_PRODUCT),
    **dict.fromkeys(CHILD_SAMPLE_CODES.values(), CHILD_PRODUCT),
}
SAMPLE_VARIANTS = {**FULL_SAMPLES, **{variant: FULL_SAMPLES[code] for code, variant in DATE_ONLY_SAMPLES.items()}}
DATE_ONLY_VARIANTS = frozenset(DATE_ONLY_SAMPLES.values())
ADULT = {
    "name": "Анна", "birth_date": date(1992, 8, 14), "birth_time": time(8, 45),
    "birth_city": "Новосибирск", "timezone": "Asia/Novosibirsk",
}
PARTNER = {
    "name": "Михаил", "birth_date": date(1991, 5, 23), "birth_time": time(16, 20),
    "birth_city": "Томск", "timezone": "Asia/Tomsk",
}
CHILD = {
    "name": "Лёва", "birth_date": date(2017, 2, 2), "birth_time": time(15, 20),
    "birth_city": "Новосибирск", "timezone": "Asia/Novosibirsk",
}


async def render_samples(output: Path, report_date: date, samples: tuple[str, ...] | None = None) -> None:
    """Готовит образцы штатными расчётами и печатает весь комплект в одном браузере."""
    os.environ["PDF_RENDER_ENGINE"] = "playwright"
    async with pdf_rendering_runtime():
        await _render_samples(output, report_date, samples)


async def _render_samples(output: Path, report_date: date, samples: tuple[str, ...] | None) -> None:
    """Собирает проверенные PDF и фрагменты читалки для выбранных примеров."""
    renderer = ReportRenderer(pdf_generator=PDFGenerator(storage_root=output))
    provider = MockAIProvider()
    checker = ReportQualityChecker()
    bot = SimpleNamespace(brand_name="ASTRO AI")
    branding = SimpleNamespace(cover_title="Пример отчёта", cover_subtitle="Расчёт и упражнения по вымышленной анкете.")
    for sample_code in samples or SAMPLE_VARIANTS:
        code = SAMPLE_VARIANTS[sample_code]
        date_only = sample_code in DATE_ONLY_VARIANTS
        theme, _ = SAMPLES[code]
        finance_focus = finance_sample_focus(sample_code)
        child_focus = child_sample_focus(sample_code)
        paired = code == PAIR_SAMPLE
        product_code = "relationship_report" if paired else code
        profile = CHILD if code == "child_report" else ADULT
        if date_only:
            profile = {**profile, "birth_time": None}
        partner = {**PARTNER, "birth_time": None} if date_only else PARTNER
        issued = datetime.combine(report_date, time(12), ZoneInfo(profile["timezone"]))
        astro = natal_ephemeris(
            profile, product_code=product_code, as_of=report_date,
            include_birth_time_comparison=product_code != "free_mini_report",
        )
        snapshot = report_snapshot(
            astro, profile, product_code=product_code, now=issued,
            finance_focus=finance_focus,
            child_focus=child_focus,
        )
        if paired:
            snapshot = pair_report_snapshot(snapshot or {}, profile, partner, now=issued)
            profile = {**profile, "partner_name": partner["name"]}
        if not snapshot or not snapshot.get("natal"):
            raise ValueError(f"{code}: карта для образца не рассчитана")
        astro.pop("finance_calendar", None)
        astro.pop("birth_time_comparison", None)
        response = await provider.generate_report(AIReportRequest(
            bot_id=0, product_code=product_code, language="ru", prompt="",
            context={"profile": profile, "astro": astro},
        ))
        quality = checker.check(text=response.text, product_code=product_code, user_name=profile["name"])
        if not quality.passed:
            raise ValueError(f"{code}: {quality.errors}")
        subtitle = branding.cover_subtitle
        if finance_focus and sample_code not in (FINANCE_PRODUCT, DATE_ONLY_SAMPLES[FINANCE_PRODUCT]):
            subtitle += f" Задача · {FINANCE_FOCUS_LABELS[finance_focus]}."
        if child_focus:
            subtitle += f" Ситуация · {CHILD_FOCUS_LABELS[child_focus]}."
        if date_only:
            subtitle += " Время рождения неизвестно."
        document = renderer.render_html(
            bot=bot, product_code=product_code,
            title="Парный отчёт об отношениях" if paired else REPORT_TITLES[product_code],
            content_text=response.text, profile=profile,
            chart_data=with_report_text_origin(snapshot, response.provider, response.raw_payload),
            report_settings=SimpleNamespace(cover_title=branding.cover_title, cover_subtitle=subtitle),
            generated_at=issued, visual_theme=theme,
        )
        (output / f"{sample_code}.html").write_text(document, encoding="utf-8")
        await renderer.pdf_generator.generate_from_html(document, output / f"{sample_code}.pdf")
        if product_code in TRIAL_STEPS:
            trial = trial_from_report_snapshot(product_code, snapshot, paired=paired, finance_focus=finance_focus)
            worksheet_root = output / "worksheets"
            worksheet_root.mkdir(exist_ok=True)
            worksheet = trial_worksheet_html({
                "title": "Отношения для двоих" if paired else REPORT_TITLES[product_code],
                "trial": asdict(trial),
            }, sample_theme=theme)
            (worksheet_root / f"{sample_code}.html").write_text(worksheet, encoding="utf-8")
            await renderer.pdf_generator.generate_from_html(worksheet, worksheet_root / f"{sample_code}.pdf")


def text(node) -> str:
    """Убирает переносы и лишние пробелы HTML."""
    return " ".join(node.text_content().split())


def selector(name: str) -> str:
    """Проверяет отдельное имя класса в XPath."""
    return f"contains(concat(' ', normalize-space(@class), ' '), ' {name} ')"


def chapter_title(node) -> str:
    """Читает заголовок отдельно от ссылки на содержание."""
    path = f"./h2 | ./h3 | ./div[{selector('chapter-title')}]/*[self::h2 or self::h3]"
    return text(node.xpath(path)[0])


def find(tree, tag: str, class_name: str, heading: str | None = None):
    """Находит выбранную карточку или главу исходного отчёта."""
    nodes = tree.xpath(f"//{tag}[{selector(class_name)}]")
    if heading:
        nodes = [node for node in nodes if chapter_title(node) == heading]
    node, = nodes
    return node


def chapter(node, entries=()) -> dict:
    """Возвращает заголовок и видимый текст фрагмента."""
    return {
        "heading": chapter_title(node),
        "paragraphs": [text(paragraph) for paragraph in node.xpath("./p") if text(paragraph)],
        "bullets": [text(item) for item in node.xpath("./ul/li") if text(item)],
        **({"entries": list(entries)} if entries else {}),
    }


def titled_entries(nodes, heading: str = "./h3") -> list[dict]:
    """Переносит видимые блоки задания в читалку примера."""
    return [{"heading": text(node.xpath(heading)[0]), "paragraphs": [text(p) for p in node.xpath("./p")]}
            for node in nodes]


def finance_calendar_preview(tree) -> dict:
    """Показывает дату, расчёт и вопрос каждой карточки финансового календаря."""
    calendar = find(tree, "section", "finance-calendar")
    cards = calendar.xpath(f".//article[{selector('finance-calendar-card')}]")
    dates = titled_entries(cards)
    for card, entry in zip(cards, dates, strict=True):
        entry["formula"] = text(card.xpath("./time")[0])
    return chapter(calendar, dates)


def solar_calendar_preview(tree) -> dict:
    """Переносит все квартальные сверки, даже если они на разных страницах."""
    calendar = find(tree, "section", "solar-reviews")
    quarters = calendar.xpath(f".//article[{selector('solar-review-card')}]")
    return chapter(calendar, titled_entries(quarters))


def natal_house_preview(tree) -> dict:
    """Переносит обзор домов первой карты и практику по Солнцу."""
    guide, = tree.xpath(f"//*[@aria-labelledby='chart-natal-title']/*[{selector('chart-house-guide')}]")
    cards = [
        {"heading": text(item.xpath("./strong")[0]), "paragraphs": [text(item.xpath("./span")[0])]}
        for item in guide.xpath("./ol/li")
    ]
    if len(cards) != 12:
        raise ValueError("В примере карты рождения должно быть двенадцать домов")
    return {**chapter(guide, cards), "pdf_anchor": "/chart-natal-title"}


def sample_chapters(sample_code: str, tree) -> list[dict]:
    """Выбирает характерные разделы и одну числовую практику программы."""
    code = SAMPLE_VARIANTS[sample_code]
    date_only = sample_code in DATE_ONLY_VARIANTS
    result = [chapter(find(tree, "article", "section-card", name)) for name in SAMPLES[code][1]]
    if code == "finance_report":
        if not date_only:
            result.insert(1, finance_calendar_preview(tree))
        worksheet = find(tree, "section", "finance-worksheet")
        metrics = [{"heading": cell.xpath("normalize-space(./text()[1])"),
                    "paragraphs": [text(cell.xpath("./small")[0])]}
                   for cell in worksheet.xpath("./table/tbody/tr/th")]
        preview = chapter(worksheet, [*metrics, *titled_entries(worksheet.xpath("./aside"))])
        preview["paragraphs"] = preview["paragraphs"][:2]
        result.append(preview)
    elif code == CAREER_PRODUCT:
        worksheet, = tree.xpath("//section[@aria-labelledby='career-worksheet']")
        rows = [
            {"heading": cell.xpath("normalize-space(./text()[1])"), "paragraphs": [text(cell.xpath("./small")[0])]}
            for cell in worksheet.xpath("./table/tbody/tr/th")
        ]
        result.insert(0, chapter(worksheet, [*rows, *titled_entries(worksheet.xpath("./aside"))]))
    elif code == "child_report":
        exercise = find(tree, "section", "child-observations")
        guide = [{"heading": text(term), "paragraphs": [text(term.getnext())]} for term in exercise.xpath("./dl/dt")]
        example = exercise.xpath(f"./p[{selector('child-observation-example')}]/text()")
        guide.append({"heading": "Пример записи", "paragraphs": [" ".join(part.strip() for part in example if part.strip())]})
        preview = chapter(exercise, guide)
        preview["paragraphs"] = preview["paragraphs"][:2]
        result.insert(1, preview)
        comparison = find(tree, "section", "child-comparison-example")
        rows = [
            {"heading": text(row.xpath("./th/span")[0]),
             "paragraphs": [text(cell) for cell in row.xpath("./th/small | ./td")]}
            for row in comparison.xpath("./table/tbody/tr")
        ]
        conclusions = titled_entries(comparison.xpath(f"./aside[{selector('child-comparison-conclusion')}]"))
        example = chapter(comparison, [*rows, *conclusions])
        example["paragraphs"] = [
            text(paragraph) for paragraph in comparison.xpath(f"./p[{selector('lead')}] | ./aside[{selector('child-comparison-setting')}]/p")
        ]
        example["pdf_anchor"] = "/child-comparison-example-title"
        result.insert(2, example)
        result.append(chapter(find(tree, "aside", "child-support-review")))
    elif code == "relationship_report":
        for page, anchor in (("relationship-request-sheet", "relationship-request-title"),
                             ("relationship-request-review", "relationship-request-review-title")):
            worksheet = find(tree, "section", page)
            rows = [
                {"heading": row.xpath("normalize-space(./th/text()[1])"),
                 "paragraphs": [text(row.xpath("./th/small")[0]), text(row.xpath("./td[1]")[0])]}
                for row in worksheet.xpath("./table/tbody/tr")
            ]
            preview = chapter(worksheet, [*rows, *titled_entries(worksheet.xpath("./aside"))])
            preview["paragraphs"].extend(text(caption) for caption in worksheet.xpath("./table/caption"))
            preview["pdf_anchor"] = "/" + anchor
            result.append(preview)
    elif code == PAIR_SAMPLE:
        conversation = find(tree, "section", "pair-conversation-sheet")
        result.append(chapter(conversation, titled_entries(conversation.xpath("./ol/li"))))
        if examples := tree.xpath(f"//section[{selector('pair-worked-example')}]"):
            example = examples[0]
            preview = chapter(example, titled_entries(example.xpath("./div/article"), heading="./h4"))
            preview["bullets"] = [text(paragraph) for paragraph in example.xpath("./aside/p")]
            result.append(preview)
        perspectives = find(tree, "section", "pair-perspectives")
        entries = [
            {"heading": text(topic.xpath("./h3")[0]), "paragraphs": [
                *(text(person) for person in topic.xpath("./div/div")),
                text(topic.xpath("./p")[0]),
            ]}
            for topic in perspectives.xpath("./article")
        ]
        result.append(chapter(perspectives, entries))
        exercises = find(tree, "section", "pair-exercises")
        result.append(chapter(exercises, titled_entries(exercises.xpath("./article"))))
        numbers = find(tree, "section", "pair-numbers")
        month = numbers.xpath(f".//article[{selector('pair-numbers-month')}]")[0]
        entries = [
            {"heading": text(person.xpath("./p[1]")[0]),
             "paragraphs": [text(p) for p in person.xpath("./p[position() > 1]")]}
            for person in month.xpath("./div/div")
        ]
        birthdays = [
            {"heading": text(person.xpath('./p[1]')[0]), "paragraphs": [text(person.xpath('./p[2]')[0])]}
            for person in numbers.xpath(f".//div[{selector('pair-birthday')}]")
        ]
        preview = chapter(numbers, [*birthdays, *entries])
        preview["paragraphs"].extend(text(item) for item in month.xpath("./header/*"))
        preview["paragraphs"].extend(text(p) for p in numbers.xpath("./aside/p[last()]"))
        result.append(preview)
        for guide in numbers.xpath(f".//aside[{selector('pair-birthday-exercise')}]"):
            practice = chapter(guide)
            practice["bullets"] = [text(step) for step in guide.xpath("./ol/li")]
            result.append(practice)
        result.append(chapter(find(tree, "aside", "relationship-check-in")))
    elif code == "solar_year_report":
        result.append(solar_calendar_preview(tree))
    elif code == "vip_all_reports":
        start = find(tree, "section", "vip-start")
        result.insert(0, chapter(start, titled_entries(start.xpath("./article | ./aside"))))
        goal = find(tree, "section", "vip-goal")
        result.insert(1, chapter(goal, titled_entries(goal.xpath(".//article"))))
        worksheet = find(tree, "section", "finance-worksheet")
        result.append(chapter(worksheet, titled_entries(worksheet.xpath("./aside"))))
        result.extend((finance_calendar_preview(tree), solar_calendar_preview(tree)))

    if code in {"solar_year_report", "vip_all_reports"}:
        examples = tree.xpath(f"//section[{selector('solar-goal-example')}]")
        if examples:
            example, = examples
            preview = chapter(example, titled_entries(example.xpath(f".//article[{selector('solar-goal-stage')}]")))
            preview["paragraphs"].extend(text(item) for item in example.xpath(f"./aside[{selector('solar-goal-case')}]/h3 | ./aside[{selector('solar-goal-case')}]/p"))
            preview["pdf_anchor"] = "/solar-goal-example-title"
            result.append(preview)
        roadmap = find(tree, "section", "solar-roadmap")
        steps = roadmap.xpath(f".//article[{selector('solar-roadmap-quarter')}]/ol/li")
        result.append(chapter(roadmap, titled_entries(steps, heading="./h4")))
        for half in tree.xpath(f"//section[{selector('solar-month-page')}]"):
            cards = half.xpath(f".//article[{selector('solar-month-card')}]")
            entries = []
            for card in cards:
                period, *paragraphs = card.xpath("./p")
                entries.append({
                    "heading": text(period),
                    "paragraphs": [text(card.xpath("./h3")[0]), *map(text, paragraphs)],
                })
            result.append(chapter(half, entries))
    if code != "free_mini_report":
        index = len(result) - 1 if code == PAIR_SAMPLE else len(result)
        if sections := tree.xpath(f"//section[{selector('aspect-practices')}]"):
            section, = sections
            cards = section.xpath("./article")
            entries = titled_entries(cards, heading="./div/h3")
            for card, entry in zip(cards, entries, strict=True):
                entry["bullets"] = [text(evidence) for evidence in card.xpath("./dl/div/dd")]
            result.insert(index, chapter(section, entries))
            index += 1
        if not date_only:
            result.insert(index, natal_house_preview(tree))
    if date_only:
        chart_previews = []
        for chart in tree.xpath(f"//section[{selector('chart-section')}]"):
            if chart.xpath(f".//*[{selector('chart-wheel')}]"):
                raise ValueError(f"{sample_code}: в примере по дате обнаружено колесо карты")
            preview = chapter(chart)
            preview["paragraphs"].extend(text(line) for line in chart.xpath(".//figcaption/span"))
            preview["bullets"] = [text(row) for row in chart.xpath(".//tbody/tr")]
            chart_previews.append(preview)
        result = chart_previews + result
    birthdays = tree.xpath(f"//aside[{selector('number-birthday')}]")
    if code == "free_mini_report":
        result.extend(chapter(birthday) for birthday in birthdays)
    elif code != PAIR_SAMPLE:
        numbers = find(tree, "section", "number-section")
        first_month = numbers.xpath(f".//article[{selector('number-month')}]/div[h4]")
        entries = [*titled_entries(birthdays), *titled_entries(first_month[:1], heading="./h4")]
        preview = chapter(numbers, entries)
        result.append(preview)
    if sections := tree.xpath(f"//section[{selector('number-year')}]"):
        year = sections[0]
        months = year.xpath(f".//article[{selector('number-year-month')}]")
        entries = []
        for month in months:
            entries.append({
                "heading": text(month.xpath("./h3")[0]),
                "paragraphs": [text(node) for node in month.xpath("./dl/div | ./p")],
            })
        preview = chapter(year, entries)
        preview["paragraphs"] = [text(node) for node in year.xpath(f"./div[{selector('number-year-intro')}]/p")]
        result.append(preview)
    for continuation in tree.xpath(f"//section[{selector('pair-year-practice')} or {selector('personal-year-practice')}]"):
        entries = [
            {"heading": text(card.xpath("./header/h3")[0]), "paragraphs": [
                text(line) for line in card.xpath(f"./header/p | ./h4 | ./p | ./div[{selector('pair-year-question')}]/*")
            ]}
            for card in continuation.xpath("./article")
        ]
        preview = chapter(continuation, entries)
        preview["paragraphs"] = preview["paragraphs"][:2]
        preview["pdf_anchor"] = "/" + continuation.get("aria-labelledby")
        result.append(preview)
    if examples := tree.xpath(f"//section[{selector('quarter-review-example')}]"):
        example, = examples
        entries = [
            {"heading": text(row.xpath("./strong")[0]), "paragraphs": [text(row.xpath("./p")[0])]}
            for row in example.xpath(f".//ol[{selector('quarter-example-observations')}]/li")
        ]
        entries.extend(
            {"heading": text(term), "paragraphs": [text(term.getnext())]}
            for term in example.xpath(f".//dl[{selector('quarter-example-results')}]/div/dt")
        )
        preview = chapter(example, entries)
        preview["paragraphs"].append(text(example.xpath("./article/h3")[0]))
        preview["pdf_anchor"] = "/quarter-example-title"
        result.append(preview)
    if selected := tree.xpath(f"//section[{selector('numerology-cycle')}]"):
        cycle, = selected
        practice, = cycle.xpath("./aside")
        preview = chapter(cycle, titled_entries([practice]))
        preview["bullets"] = [text(card.xpath("./h3")[0]) + " " + text(card.xpath("./p[1]")[0])
                              for card in cycle.xpath("./div/article")]
        result.append(preview)
    if plans := tree.xpath(f"//section[{selector('practice-section')}][.//*[@id='report-practice-plan']]"):
        plan, = plans
        entries = [
            {"heading": text(step.xpath("./h3")[0]), "paragraphs": [text(node) for node in step.xpath("./p")]}
            for step in plan.xpath(f".//div[{selector('plan-step-body')}]")
        ]
        result.append(chapter(plan, entries))
    return result


def compact(value: str) -> str:
    """Сопоставляет текст HTML и PDF при разных переносах строк."""
    return re.sub(r"\s+|\u00ad|\u200b", "", value)


def chapter_page(pages: list[str], heading: str, lines: list[str]) -> int:
    """Привязывает ссылку к самому фрагменту, учитывая повтор заголовка в оглавлении."""
    title = compact(heading)
    anchors = {compact(line) for line in lines if line.strip() and compact(line) != title}
    candidates = []
    for index, page in enumerate(pages):
        _, found, rest = page.partition(title)
        if not found:
            continue
        following = rest + (pages[index + 1] if index + 1 < len(pages) else "")
        here = sum(anchor in rest for anchor in anchors)
        continued = sum(anchor in following for anchor in anchors)
        if continued:
            candidates.append((here, continued, -index))
    if not candidates:
        raise ValueError(f"Не найдена страница фрагмента {heading!r}")
    return 1 - max(candidates)[2]


def sample_entry_page(pages: list[str], entry: dict, first_page: int) -> int | None:
    """Проверяет страницу карточки по заголовку и её тексту на той же странице."""
    heading = compact(entry["heading"])
    lines = [*entry.get("paragraphs", []), *entry.get("bullets", [])]
    evidence = {compact(line) for line in lines if line.strip()}
    evidence.discard(heading)
    candidates = []
    for number, page in enumerate(pages[first_page - 1:], first_page):
        _, found, rest = page.partition(heading)
        if found:
            count = sum(line in rest for line in evidence)
            if count:
                candidates.append((count, number))
    candidates.sort(reverse=True)
    if candidates and (len(candidates) == 1 or candidates[0][0] > candidates[1][0]):
        return candidates[0][1]
    return None


def verify_sample_navigation(code: str, pdf, tree, pages: list[str]) -> dict[str, int]:
    """Проверяет двусторонние переходы и названия закладок внутри файла."""
    def bookmarks(entries):
        """Обходит закладки вместе с их дочерними главами."""
        for entry in entries:
            if isinstance(entry, list):
                yield from bookmarks(entry)
            else:
                yield compact(entry.title), pdf.get_destination_page_number(entry), entry.top

    outline = set(bookmarks(pdf.outline))
    if not outline or "/StructTreeRoot" not in pdf.trailer["/Root"]:
        raise ValueError(f"{code}: в PDF отсутствуют закладки или структура заголовков")
    headings = {compact(text(heading)) for heading in tree.xpath("//h1 | //h2 | //h3 | //h4")}
    for title, page, _ in outline:
        half = len(title) // 2
        if title not in headings and title[:half] == title[half:] and title[:half] in headings:
            raise ValueError(f"{code}: название закладки {title[:half]!r} повторяется на странице {page + 1}")
    if code == "free_mini_report":
        return {}
    links = tree.xpath('//nav[@aria-labelledby="report-contents"]//a')
    destinations = pdf.named_destinations
    contents = destinations.get("/report-contents")
    if not links or contents is None:
        raise ValueError(f"{code}: не найдено содержание PDF")
    contents_page = pdf.get_destination_page_number(contents)
    annotations = [[ref.get_object() for ref in page.get("/Annots", ())] for page in pdf.pages]
    linked = {str(link.get("/Dest")) for link in annotations[contents_page]}
    chapter_pages = {}
    for link in links:
        anchor = link.attrib["href"].removeprefix("#")
        heading, = tree.xpath('//*[@id=$anchor]', anchor=anchor)
        target = destinations.get("/" + anchor)
        if target is None or "/" + anchor not in linked:
            raise ValueError(f"{code}: переход к {anchor} отсутствует в содержании")
        page = pdf.get_destination_page_number(target)
        title = compact(text(heading))
        if page < 0 or title not in pages[page]:
            raise ValueError(f"{code}: переход к {anchor} ведёт вне страницы раздела")
        tops = [top for name, number, top in outline if (name, number) == (title, page)]
        if not tops:
            raise ValueError(f"{code}: у {anchor} отсутствует точная закладка на странице {page + 1}")
        if not any(link.get("/Dest") == "/report-contents" and any(abs(link["/Rect"][3] - top) < 14 for top in tops)
                   for link in annotations[page]):
            raise ValueError(f"{code}: у {anchor} отсутствует ссылка обратно к содержанию")
        chapter_pages[text(heading)] = page + 1
    if start := tree.xpath(f"//aside[{selector('first-practice')}]//a[starts-with(@href, '#')]"):
        aside, = start[0].xpath("ancestor::aside[1]")
        guide = chapter_page(pages, text(aside.xpath("./h3")[0]), [text(start[0])]) - 1
        anchor = "/" + start[0].attrib["href"].removeprefix("#")
        targets = {str(ref.get_object().get("/Dest")) for ref in pdf.pages[guide].get("/Annots", ())}
        if anchor not in targets or anchor not in destinations:
            raise ValueError(f"{code}: ссылка на первую неделю не работает")
    if code == "relationship_report":
        request = "/relationship-request-title"
        review = "/relationship-request-review-title"
        for source, target in ((request, review), (review, request)):
            page = pdf.get_destination_page_number(destinations[source])
            if not any(link.get("/Dest") == target for link in annotations[page]):
                raise ValueError(f"{code}: отсутствует переход с {source} на {target}")
    if calendars := tree.xpath(f"//section[{selector('number-year')}]"):
        overview_page = pdf.get_destination_page_number(destinations["/report-number-year"])
        links_to_months = {link.get("/Dest") for link in annotations[overview_page]}
        prefix = "pair" if code == PAIR_SAMPLE else "personal"
        for month in calendars[0].xpath(".//article[@data-number-period]"):
            period = month.get("data-number-period")
            anchor = f"/report-{prefix}-month-{period}"
            if anchor not in destinations or anchor not in links_to_months:
                raise ValueError(f"{code}: не работает переход к вопросам за {period}")
            page = pdf.get_destination_page_number(destinations[anchor])
            card, = tree.xpath("//*[@id=$anchor]", anchor=anchor[1:])
            title = compact(text(month.xpath("./h3/time")[0])).casefold()
            review = month_review_day(period).strftime("%d.%m.%Y")
            if page == overview_page or title not in pages[page].casefold() or review not in pages[page]:
                raise ValueError(f"{code}: переход к {period} ведёт мимо карточки месяца")
            month_links = {link.get("/Dest") for link in annotations[page]}
            if "/report-number-year" not in month_links:
                raise ValueError(f"{code}: нет возврата из {period} к годовому обзору")
            if prefix == "personal":
                question, = card.xpath(f".//p[{selector('number-question')}]")
                if compact(text(question)) not in pages[page]:
                    raise ValueError(f"{code}: вопрос за {period} не напечатан в карточке")
                for link in card.xpath('.//a[starts-with(@href, "#report-personal-month-")]'):
                    previous = "/" + link.get("href")[1:]
                    if previous not in month_links or previous not in destinations:
                        raise ValueError(f"{code}: не работает переход из {period} к предыдущей пробе")
    if code == PAIR_SAMPLE:
        conversation, example = "/pair-conversation-title", "/pair-worked-example-title"
        if example in destinations:
            for source, target in ((conversation, example), (example, conversation)):
                page = pdf.get_destination_page_number(destinations[source])
                if not any(link.get("/Dest") == target for link in annotations[page]):
                    raise ValueError(f"{code}: отсутствует переход с {source} на {target}")
        cards = tree.xpath(f"//article[{selector('pair-exercise')}]")
        for card in cards:
            link, = card.xpath("./a[starts-with(@href, '#pair-source-')]")
            row_id = link.attrib["href"][1:]
            card_id = card.attrib["id"]
            row, = tree.xpath("//tr[.//a[@id=$row_id and @href=$card_link]]",
                              row_id=row_id, card_link=f"#{card_id}")
            row_anchor, card_anchor = f"/{row_id}", f"/{card_id}"
            if row_anchor not in destinations or card_anchor not in destinations:
                raise ValueError(f"{code}: не найдены переходы к {card_id}")
            row_page = pdf.get_destination_page_number(destinations[row_anchor])
            card_page = pdf.get_destination_page_number(destinations[card_anchor])
            if not (any(item.get("/Dest") == row_anchor for item in annotations[card_page])
                    and any(item.get("/Dest") == card_anchor for item in annotations[row_page])):
                raise ValueError(f"{code}: переход для {card_id} не связан со страницами сравнения и упражнений")
            title = compact(text(card.xpath("./h3")[0]))
            if title not in pages[card_page] or any(compact(text(cell)) not in pages[row_page] for cell in row.xpath("./td")):
                raise ValueError(f"{code}: ссылка для {card_id} ведёт мимо расчёта или карточки")
    return chapter_pages


def build_index(output: Path, samples: tuple[str, ...] | None = None) -> None:
    """Сверяет каждый фрагмент с печатным текстом и прописывает номер страницы."""
    from lxml import html
    from pypdf import PdfReader

    index = read_sample_index(output, allow_missing=True) if samples else {}
    for code in samples or SAMPLE_VARIANTS:
        base_code = SAMPLE_VARIANTS[code]
        pdf = output / f"{code}.pdf"
        tree = html.parse(str(pdf.with_suffix(".html")), parser=html.HTMLParser(encoding="utf-8"))
        chapters = sample_chapters(code, tree)
        document = PdfReader(pdf)
        pages = [compact(page.extract_text()) for page in document.pages]
        chapter_pages = verify_sample_navigation(base_code, document, tree, pages)
        printed = "".join(pages)
        if compact("Расчёт и упражнения по вымышленной анкете.") not in pages[0]:
            raise ValueError(f"{code}: на обложке нужна отметка о вымышленной анкете")
        facts = tree.xpath(f"//dl[{selector('calculation-facts')}]")
        calculation = [(text(label), text(value)) for block in facts for label, value in
                       zip(block.xpath("./dt"), block.xpath("./dd"), strict=True)]
        if any(compact(part) not in printed for fact in calculation for part in fact):
            raise ValueError(f"{code}: в PDF отсутствует часть сведений о расчёте")
        for item in chapters:
            anchor = item.pop("pdf_anchor", None)
            heading = item["heading"]
            lines = []
            for section in [item, *item.get("entries", [])]:
                fields = [section["heading"], *section.get("paragraphs", []), *section.get("bullets", []),
                          section.get("formula", "")]
                for line in fields:
                    if compact(line) not in printed:
                        raise ValueError(f"{code}: в PDF нет фрагмента {line!r}")
                lines.extend(fields)
            if anchor is None:
                item["page"] = chapter_pages.get(heading) or chapter_page(pages, heading, lines)
            else:
                destination = document.named_destinations.get(anchor)
                page = document.get_destination_page_number(destination) if destination is not None else -1
                if page < 0 or any(compact(line) not in pages[page] for line in lines):
                    raise ValueError(f"{code}: фрагмент {item['heading']!r} не совпадает со страницей {anchor}")
                item["page"] = page + 1
            for entry in item.get("entries", []):
                page = sample_entry_page(pages, entry, item["page"])
                if page is not None and page != item["page"]:
                    entry["page"] = page
        index[code] = {"title": text(tree.xpath("//h1")[0]), "pdf_sha256": sha256(pdf.read_bytes()).hexdigest(),
                       "page_count": len(pages), "chapters": chapters, "calculation": calculation}
        worksheet = output / "worksheets" / pdf.name
        if worksheet.is_file():
            sheet = PdfReader(worksheet)
            if len(sheet.pages) != 1:
                raise ValueError(f"{code}: рабочий лист должен занимать одну страницу")
            sheet_html = html.parse(str(worksheet.with_suffix(".html")), parser=html.HTMLParser(encoding="utf-8"))
            printed_sheet = compact(sheet.pages[0].extract_text())
            for node in sheet_html.xpath("//h1 | //h2 | //h3 | //div[@class='guidance']//p"):
                if compact(text(node)) not in printed_sheet:
                    raise ValueError(f"{code}: на листе не напечатано {text(node)!r}")
            index[code]["worksheet_sha256"] = sha256(worksheet.read_bytes()).hexdigest()
        print(f"{code}: {len(pages)} стр., {len(chapters)} проверенных фрагментов")
    write_sample_index(output, index)


def main() -> None:
    """Собирает и проверяет комплект в указанной папке предпросмотра."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="Папка для HTML, PDF и индекса фрагментов")
    parser.add_argument("--date", type=date.fromisoformat, default=date.today(), help="Дата примера, ГГГГ-ММ-ДД")
    parser.add_argument("--index-only", action="store_true", help="Сверить уже собранные PDF и HTML")
    parser.add_argument("--sample", action="append", choices=tuple(SAMPLE_VARIANTS), help="Вариант для сборки и проверки")
    args = parser.parse_args()
    samples = tuple(dict.fromkeys(args.sample)) if args.sample else None
    if args.output.resolve() == SAMPLES_DIRECTORY or (args.output / "versions").is_dir():
        if args.index_only:
            parser.error("--index-only сверяет HTML и PDF в папке предпросмотра.")
        with TemporaryDirectory(prefix="astro-sample-build-") as directory:
            preview = Path(directory)
            asyncio.run(render_samples(preview, args.date, samples))
            build_index(preview, samples)
            publish_samples(preview, args.output, samples)
        return
    if not args.index_only:
        args.output.mkdir(parents=True, exist_ok=True)
        asyncio.run(render_samples(args.output, args.date, samples))
    build_index(args.output, samples)


if __name__ == "__main__":
    main()
