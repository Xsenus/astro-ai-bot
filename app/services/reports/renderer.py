"""Русский комментарий: модуль `app/services/reports/renderer.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from __future__ import annotations

import hashlib
import json
import re
from datetime import UTC, date, datetime
from functools import partial
from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader, Undefined, select_autoescape

from app.config import settings
from app.services.astro.ephemeris import DATE_ONLY_MODE
from app.services.astro.local_birth_time import format_utc_offset, load_birth_zone
from app.services.astro.numerology import REPORT_PDF_MONTH_COUNT
from app.services.astro.relationship import pair_exercise_cards, pair_practice_evidence
from app.services.reports.calculation_facts import (
    report_birth_at, report_calculation_at, report_calculation_facts, report_solar_at, report_solar_evidence,
)
from app.services.reports.career import CAREER_PRODUCT
from app.services.reports.celestial import THEME_KEYS, celestial_art, closing_art
from app.services.reports.chart_figure import (
    chart_figures,
    relationship_wheel,
    report_aspect_observations,
)
from app.services.reports.child_observations import child_comparison_example, child_observation_practice
from app.services.reports.finance_focus import FINANCE_PRODUCT
from app.services.reports.international import report_font, vocabulary
from app.services.reports.month_journal import (
    has_report_year,
    previous_months_by_number,
    published_report_months,
    report_month_end,
)
from app.services.reports.pdf_generator import PDFGenerator
from app.services.reports.practice_links import PracticeLink, report_sky_event_url, report_sky_query_url
from app.services.reports.practice_plan import saved_practice_steps
from app.services.reports.quarter_examples import QUARTER_EXAMPLE_TITLE, quarter_review_example
from app.services.reports.relationship_practice import request_review
from app.services.reports.solar_review import solar_quarter_overview
from app.services.reports.solar_roadmap import with_solar_roadmap
from app.services.reports.themes import AUTOMATIC_COVER_THEMES, ReportTheme, build_theme
from app.services.reports.transit_details import transit_details
from app.services.reports.vip_start import VIP_PRODUCT, vip_start

PRODUCT_TEMPLATE_MAP = {
    "free_mini_report": "free_mini_report.html",
    "finance_report": "finance_report.html",
    CAREER_PRODUCT: "career_report.html",
    "relationship_report": "relationship_report.html",
    "child_report": "child_report.html",
    "solar_year_report": "solar_year_report.html",
    "vip_all_reports": "vip_all_reports.html",
}

CALCULATION_HEADINGS = frozenset({
    "Положения на момент рождения", "Карта по дате рождения", "Дома целых знаков",
    "Натальные аспекты", "Солнечное возвращение", "Транзиты на дату отчёта",
})


class ReportRenderer:
    """Русский комментарий: класс `ReportRenderer` в `app/services/reports/renderer.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    def __init__(
        self, templates_dir: str | Path = "templates/reports", *, pdf_generator: PDFGenerator | None = None,
    ) -> None:
        """Русский комментарий: функция `__init__` в `app/services/reports/renderer.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        self.templates_dir = Path(templates_dir)
        self.env = Environment(
            loader=FileSystemLoader(str(self.templates_dir)),
            autoescape=select_autoescape(["html", "xml"]),
        )
        self.env.filters["date_ru"] = self._date_ru
        self.env.filters["time_ru"] = self._time_ru
        self.env.filters["transit_details"] = transit_details
        self.pdf_generator = pdf_generator if pdf_generator is not None else PDFGenerator(storage_root=settings.reports_storage_path)

    def render_html(
        self,
        *,
        bot: Any,
        product_code: str,
        title: str,
        content_text: str,
        profile: dict[str, Any],
        chart_data: dict[str, Any] | None = None,
        report_settings: Any | None = None,
        generated_at: datetime | None = None,
        visual_theme: str | None = None,
        practice_link: PracticeLink | None = None,
    ) -> str:
        """Русский комментарий: функция `render_html` в `app/services/reports/renderer.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        theme = build_theme(bot, report_settings)
        # Сохраняем рисунок при повторной выдаче и в предварительном просмотре.
        birth_fields = ("name", "birth_date", "birth_time", "birth_city")
        seed_values = [product_code, *(profile.get(key) for key in birth_fields)]
        serialized = json.dumps(seed_values, default=str, ensure_ascii=False).encode("utf-8")
        seed = hashlib.sha256(serialized).hexdigest()
        selected = visual_theme if visual_theme is not None else theme.pdf_theme
        if selected not in THEME_KEYS:
            selected = AUTOMATIC_COVER_THEMES[int(seed[:8], 16) % len(AUTOMATIC_COVER_THEMES)]
        if book := (chart_data or {}).get("edition"):
            return self.env.get_template("international.html").render(
                book=book, w=vocabulary(book["code"]), profile=profile, font=report_font(book["code"]),
                cover_art=celestial_art(selected, seed), closing_art=closing_art(selected, seed),
                practice_link=practice_link,
            )
        template_name = PRODUCT_TEMPLATE_MAP.get(product_code, "free_mini_report.html")
        template = self.env.get_template(template_name)
        comparison = (chart_data or {}).get("comparison")
        pair_numerology = (chart_data or {}).get("pair_numerology") if comparison else None
        numerology = (chart_data or {}).get("numerology")
        year_cycle = (numerology or {}).get("year_cycle") if not comparison else None
        year_months = published_report_months(
            product_code, pair_numerology or numerology, paired=bool(pair_numerology),
        ) if product_code != "free_mini_report" else []
        number_year = []
        if has_report_year(year_months):
            prior_months = previous_months_by_number(year_months)
            number_year = [
                {**month, "review_on": report_month_end(month["period"]),
                 "previous_period": prior_months.get(month["period"])}
                for month in year_months
            ]
        sections = self.build_sections(content_text, paired=bool(comparison))
        solar_reviews = (chart_data or {}).get("solar_reviews")
        solar_months = (chart_data or {}).get("solar_months")
        if solar_months:
            solar_months = with_solar_roadmap(solar_months, chart_data.get("solar"))
        if solar_reviews:
            dated_quarter = re.compile(r"Квартал [1-4] · \d{2}\.\d{2}\.\d{4} . \d{2}\.\d{2}\.\d{4}")
            sections = [
                section for section in sections
                if section["heading"] != "Календарь транзитов соляра"
                and not dated_quarter.fullmatch(section["heading"])
            ]
        offset = profile.get("birth_utc_offset_seconds")
        figures = chart_figures(chart_data, birth_city=profile.get("birth_city")) if product_code != "free_mini_report" else []
        calculation_sections = []
        if figures:
            personal_sections = [section for section in sections if section["heading"] not in CALCULATION_HEADINGS]
            if personal_sections:
                calculation_sections = [section for section in sections if section["heading"] in CALCULATION_HEADINGS]
                sections = personal_sections
        plan = saved_practice_steps((chart_data or {}).get("practice_plan"))
        purpose_sections = []
        if plan and product_code != VIP_PRODUCT:
            main_sections = [
                section for section in sections if section["heading"] != "О назначении отчёта"
            ]
            if main_sections:
                purpose_sections = [section for section in sections if section["heading"] == "О назначении отчёта"]
                sections = main_sections
        reference = report_calculation_at(chart_data)
        generated_at = reference or generated_at or datetime.now(UTC)
        zone = profile.get("timezone")
        if reference is None and generated_at.tzinfo is not None and isinstance(zone, str) and zone:
            try:
                generated_at = generated_at.astimezone(load_birth_zone(zone))
            except ValueError:
                pass
        pair_wheel = relationship_wheel(chart_data) if comparison else None
        pair_evidence = pair_practice_evidence(chart_data) if comparison else {}
        relationship = (chart_data or {}).get("relationship_practice") if product_code == "relationship_report" else None
        web = bool(practice_link and practice_link.web)
        sky_event_link = partial(report_sky_event_url, bot, web=web)
        sky_comparison_link = partial(report_sky_query_url, getattr(bot, "id", None), web=web)
        for figure in figures:
            if moment := report_birth_at(chart_data, figure["key"]):
                figure["birth_sky_link"] = sky_event_link(moment.isoformat())
        solar_moment = report_solar_at(chart_data)
        return template.render(
            title=title,
            product_code=product_code,
            profile=profile,
            birth_offset=format_utc_offset(offset) if offset is not None else None,
            generated_at=generated_at,
            calculation_zone=chart_data["calculation_reference"].get("timezone") if reference else None,
            theme=theme,
            visual_theme=selected,
            cover_art=celestial_art(selected, seed),
            closing_art=closing_art(selected, seed),
            report_css=self._load_css(theme, paired=bool(pair_wheel)),
            sections=sections,
            calculation_sections=calculation_sections,
            purpose_sections=purpose_sections,
            chart_figures=figures,
            aspect_observations=report_aspect_observations(product_code, chart_data),
            calculation_facts=report_calculation_facts(chart_data, include_solar_evidence=False),
            solar_evidence=report_solar_evidence(chart_data),
            solar_sky_link=sky_event_link(solar_moment.isoformat()) if solar_moment else None,
            comparison=comparison,
            pair_wheel=pair_wheel,
            pair_evidence=pair_evidence,
            pair_exercise_rows={source["row"]: title for title, source in pair_evidence.items()},
            pair_numerology=pair_numerology,
            pair_conversation=(chart_data or {}).get("pair_conversation") if comparison else None,
            relationship_practice=relationship,
            request_review=request_review(relationship) if relationship and not comparison else None,
            finance_calendar=(chart_data or {}).get("finance_calendar"),
            finance_birth_at=report_birth_at(chart_data, "natal"),
            finance_worksheet=(chart_data or {}).get("finance_worksheet")
            if product_code in (FINANCE_PRODUCT, VIP_PRODUCT) else None,
            career_worksheet=(chart_data or {}).get("career_worksheet"),
            solar_reviews=solar_reviews,
            solar_months=solar_months,
            solar_quarters=solar_quarter_overview(solar_reviews, (solar_months or {}).get("periods", [])),
            child_observations=(
                child_observation_practice((chart_data or {}).get("child_observations"))
                if product_code == "child_report" else None
            ),
            numerology=numerology,
            year_cycle=year_cycle,
            number_year=number_year,
            quarter_example=quarter_review_example(product_code, pair_numerology or numerology, paired=bool(pair_numerology))
            if number_year else None,
            quarter_example_title=QUARTER_EXAMPLE_TITLE,
            birthday_url=(practice_link.report_birthday_url(year_months[0]["period"])
                          if practice_link and year_months and year_months[0].get("birthday") else None),
            year_practice_url=(practice_link.report_year_practice_url(year_months[0]["period"])
                               if practice_link and year_months and year_months[0].get("year_practice") else None),
            practice_plan=plan,
            vip_start=vip_start(product_code, plan, (chart_data or {}).get("numerology")),
            practice_link=practice_link,
            sky_event_link=sky_event_link,
            sky_comparison_link=sky_comparison_link,
            insight_cards=self._build_insight_cards(sections),
            recommendations=self._build_recommendations(product_code, sections) if not plan else [],
            checklist=self._build_checklist(product_code) if not plan else [],
            upsell=self._build_upsell(product_code, mode=(chart_data or {}).get("mode")),
            calculation_note=(
                "Иллюстрации обложки декоративные. Тематические упражнения предназначены для саморефлексии."
            ),
        )

    @staticmethod
    def report_file_path(report_id: int | str, product_code: str) -> Path:
        """Возвращает путь к PDF и позволяет найти его HTML даже после сбоя рендера."""
        return settings.reports_storage_path / f"report_{report_id}_{product_code}.pdf"

    async def render_pdf(
        self,
        *,
        bot: Any,
        product_code: str,
        title: str,
        content_text: str,
        profile: dict[str, Any],
        report_id: int | str,
        chart_data: dict[str, Any] | None = None,
        report_settings: Any | None = None,
        visual_theme: str | None = None,
        practice_link: PracticeLink | None = None,
        generated_at: datetime | None = None,
    ) -> Path:
        """Русский комментарий: функция `render_pdf` в `app/services/reports/renderer.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        html = self.render_html(
            bot=bot,
            product_code=product_code,
            title=title,
            content_text=content_text,
            profile=profile,
            chart_data=chart_data,
            report_settings=report_settings,
            visual_theme=visual_theme,
            practice_link=practice_link,
            generated_at=generated_at,
        )
        output_path = self.report_file_path(report_id, product_code)
        html_path = output_path.with_suffix(".html")
        html_path.parent.mkdir(parents=True, exist_ok=True)
        html_path.write_text(html, encoding="utf-8")
        return await self.pdf_generator.generate_from_html(html, output_path)

    def _load_css(self, theme: ReportTheme, *, paired: bool = False) -> str:
        """Русский комментарий: функция `_load_css` в `app/services/reports/renderer.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        css_path = Path("templates/assets/report.css")
        css = css_path.read_text(encoding="utf-8") if css_path.exists() else ""
        if paired:
            css += "\n" + css_path.with_name("relationship-wheel.css").read_text(encoding="utf-8")
        return (
            css.replace("__PRIMARY_COLOR__", theme.primary_color)
            .replace("__SECONDARY_COLOR__", theme.secondary_color)
            .replace("__BRAND_NAME__", theme.brand_name)
        )

    def build_sections(self, content_text: str, *, paired: bool = False) -> list[dict[str, Any]]:
        """Разделяет сохранённый разбор на главы для PDF и чтения в Mini App."""
        if paired and content_text:
            content_text = content_text.replace("Отчёт использует одну анкету. ", "")
        lines = [line.rstrip() for line in (content_text or "").splitlines()]
        sections: list[dict[str, Any]] = []
        current: dict[str, Any] | None = None

        def flush() -> None:
            """Русский комментарий: функция `flush` в `app/services/reports/renderer.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
            nonlocal current
            if current is not None:
                if not current["paragraphs"] and not current["bullets"]:
                    current["paragraphs"].append("Этот раздел подготовлен как часть персонального отчёта.")
                current["insight"] = self._make_insight(current)
                sections.append(current)
            current = None

        for raw_line in lines:
            line = raw_line.strip()
            if not line:
                continue
            if line.casefold().startswith("мягкий дисклеймер:"):
                if current is None or current["heading"] != "О назначении отчёта":
                    flush()
                    current = {"number": len(sections) + 1, "heading": "О назначении отчёта",
                               "paragraphs": [], "bullets": [], "insight": ""}
                disclaimer = line.split(":", 1)[1].strip()
                current["paragraphs"].append(disclaimer[:1].upper() + disclaimer[1:])
                continue
            heading_match = re.match(r"^(#{1,3}\s*)?(?P<title>[^:]{3,90})$", line)
            is_heading = bool(line.startswith("#")) or (heading_match and len(line) < 90 and not line.endswith(".") and not line.startswith(("-", "•")) and not re.match(r"^\d+[.)]", line))
            if is_heading:
                flush()
                title = re.sub(r"^#+\s*", "", line).strip()
                if title == "Мягкий CTA купить полный отчёт":
                    title = "Если хочется продолжить"
                elif title == "Бережный disclaimer":
                    title = "О назначении отчёта"
                current = {"number": len(sections) + 1, "heading": title, "paragraphs": [], "bullets": [], "insight": ""}
                continue
            if current is None:
                current = {"number": len(sections) + 1, "heading": "Персональный фокус", "paragraphs": [], "bullets": [], "insight": ""}
            bullet = re.match(r"^(?:[-•*]|\d+[.)])\s*(.+)$", line)
            if bullet:
                current["bullets"].append(bullet.group(1).strip())
            else:
                current["paragraphs"].append(line)
        flush()

        if not sections:
            sections = [
                {
                    "number": 1,
                    "heading": "Персональный фокус",
                    "paragraphs": ["Ваш персональный отчёт построен на символическом astro-контексте и практических рекомендациях."],
                    "bullets": [],
                    "insight": "Используйте отчёт как карту внимания и мягких действий.",
                }
            ]
        return sections

    def reading_chapters(
        self, content_text: str, snapshot: dict, finance: dict | None, *, product_code: str = "",
    ) -> list[dict]:
        """Собирает главы и видимые покупателю выписки только из сохранённого отчёта."""
        continuation = []
        chapters = [
            {field: section[field] for field in ("heading", "paragraphs", "bullets")}
            for section in self.build_sections(content_text, paired=bool(snapshot.get("comparison")))
        ]
        if snapshot.get("edition"):
            return chapters
        if career := snapshot.get("career_worksheet"):
            chapters.append({
                "heading": career["title"], "paragraphs": [career["setup"]],
                "bullets": [f"{label} · {hint}" for label, hint in career["rows"]],
                "entries": [{"heading": "Вымышленный пример", "paragraphs": career["example"], "practice_week": 4}],
            })
        if comparison := snapshot.get("comparison"):
            chapters.extend(self._reading_pair_chapters(comparison, pair_practice_evidence(snapshot)))
            conversation = snapshot.get("pair_conversation") or {}
            if example := conversation.get("worked_example"):
                chapters.append({
                    "heading": "Пример разговора и сверки",
                    "paragraphs": [example["title"], f"Вымышленная ситуация по теме «{conversation['topic']}»."],
                    "bullets": [],
                    "entries": [
                        {"heading": "Первый разговор", "paragraphs": [],
                         "bullets": [f"{step['label']} · {value}" for step, value in
                                     zip(conversation["steps"], example["conversation"], strict=True)], "practice_week": 2},
                        {"heading": "Через неделю", "paragraphs": [],
                         "bullets": [f"{label} · {value}" for label, value in zip((
                             "Что заметил первый участник", "Что заметил второй участник", "Следующая проба",
                         ), example["review"], strict=True)], "practice_week": 4},
                    ],
                })
        elif (relationship := snapshot.get("relationship_practice")) and relationship["activity"]["week"] == 2:
            review = request_review(relationship)
            for exercise, worksheet in (("request", relationship), ("requestreview", review)):
                case_title = (relationship.get("worked_case") or {}).get("title") if exercise == "request" else review["case_title"]
                context = [part for part in (worksheet.get("basis"), worksheet.get("lead"), worksheet["intro"]) if part]
                if case_title:
                    context.append(f"Вымышленный пример · {case_title}")
                chapters.append({
                    "heading": worksheet["heading"], "paragraphs": context,
                    "bullets": [worksheet["decision"]] if worksheet.get("decision") else [],
                    "entries": [
                        *({"heading": field["label"],
                           "paragraphs": [text for text in (field["guidance"], field.get("example")) if text]}
                          for field in worksheet["fields"]),
                        {"heading": f"Запись недели {worksheet['activity']['week']}", "paragraphs": [],
                         "practice_week": worksheet["activity"]["week"], "practice_exercise": exercise},
                    ],
                })
        child_sheet = snapshot.get("child_observations")
        if isinstance(child_sheet, dict) and isinstance(child_sheet.get("change"), str) and (
            example := child_comparison_example(child_sheet.get("comparison_example"))
        ):
            chapters.append({
                "heading": example["heading"],
                "paragraphs": [example["intro"], example["setting"], child_sheet["change"]],
                "bullets": [],
                "entries": [
                    *({"heading": episode["heading"] + (" · Другая обстановка" if episode["different_setting"] else ""),
                       "paragraphs": [episode["context"], episode["action"]]} for episode in example["episodes"]),
                    {"heading": "Что можно сравнить", "paragraphs": [example["comparison"]]},
                    {"heading": "Следующая проба", "paragraphs": [example["next_step"]]},
                ],
            })
        numbers = snapshot.get("numerology")
        pair = snapshot.get("pair_numerology")
        if isinstance(pair, dict) and pair.get("first") and pair.get("second"):
            people = (("Первая анкета", pair["first"]), ("Вторая анкета", pair["second"]))
            birthday_entries = self._reading_birthdays(people)
            notes = ["Месяцы общие для обоих участников. Ответьте каждый на свой вопрос и выберите общий шаг."]
            for label, person in people:
                notes.extend(self._reading_life_path(person, label=label))
            if birthday_entries:
                notes.append("Число дня рождения равно дню месяца.")
            entries = []
            published = published_report_months("relationship_report", pair, paired=True)
            full_year = has_report_year(published)
            for month in published:
                if not full_year and not month["from_pdf"]:
                    continue
                members = [
                    {**person, "label": label, "question": question}
                    for (label, _), person, question in zip(people, month["people"], month["questions"], strict=True)
                ]
                entries.append({
                    "heading": month["label"], "paragraphs": [month["action"]], "people": members,
                    "month_period": month["period"],
                })
            chapters.append({
                "heading": "Числа для двоих",
                "paragraphs": notes,
                "bullets": [],
                "entries": [*birthday_entries, *(entries[:REPORT_PDF_MONTH_COUNT] if full_year else entries)],
            })
            if full_year:
                continuation = self._reading_month_continuation(entries, "Вопросы для двоих")
            practice = pair.get("birthday_practice")
            if isinstance(practice, list) and practice:
                chapter = {"heading": "Как попробовать два подхода", "paragraphs": [], "bullets": practice}
                if published and published[0].get("birthday"):
                    chapter["entries"] = [{
                        "heading": "Проба на неделю", "paragraphs": [],
                        "month_period": published[0]["period"], "birthday_trial": True,
                    }]
                chapters.append(chapter)
        elif isinstance(numbers, dict) and isinstance(numbers.get("life_path"), int):
            published = published_report_months(product_code, numbers, paired=False)
            full_year = has_report_year(published) and all(type(month.get("number")) is int for month in published)
            months = published if full_year else numbers.get("months")
            theme_key = "title" if full_year else "theme"
            prior_months = previous_months_by_number(published) if full_year else {}
            entries = [
                {
                    "heading": f"{month['label']} · {month[theme_key]} ({month['number']})",
                    "formula": month.get("formula"),
                    "paragraphs": [month["action"]] if isinstance(month.get("action"), str) else [],
                    "question": month["questions"][0] if full_year else month.get("question"),
                    **({"month_period": month["period"], "month_label": month["label"]}
                       if isinstance(month.get("period"), str) else {}),
                    **{key: month[key] for key in ("year_formula", "year_from_snapshot") if key in month},
                    **({"previous_month": prior_months[month["period"]]} if full_year and month["period"] in prior_months else {}),
                }
                for month in (months if isinstance(months, list) else [])
                if isinstance(month, dict) and all(key in month for key in ("label", theme_key, "number"))
            ]
            birthday_entries = self._reading_birthdays((("", numbers),))
            if birthday_entries and published and published[0].get("birthday"):
                birthday_entries[0].update(month_period=published[0]["period"], birthday_trial=True)
            notes = self._reading_life_path(numbers)
            focus = numbers.get("focus")
            if isinstance(focus, dict) and focus.get("label"):
                notes.append(f"Тема заданий месяца · {focus['label']}.")
            if birthday_entries:
                notes.append("Число дня рождения равно дню месяца. Двузначные числа сохраняем целиком.")
                if snapshot.get("child_observations"):
                    notes.append("Предложите ребёнку попробовать в знакомой игре или занятии, если ему интересно.")
            chapters.append({
                "heading": "Числа рождения и личные месяцы",
                "paragraphs": notes,
                "bullets": [],
                "entries": [*birthday_entries, *(entries[:REPORT_PDF_MONTH_COUNT] if full_year else entries)],
            })
            if full_year:
                continuation = self._reading_month_continuation(entries, "Личные пробы")
            if not snapshot.get("comparison") and (cycle := numbers.get("year_cycle")):
                current = next(year for year in cycle["years"] if year["year"] == cycle["reference_year"])
                introduction = [f"Календарные годы {cycle['start_year']}–{cycle['end_year']}."]
                if upcoming := cycle.get("next_cycle"):
                    introduction.append(f"Следующий цикл начнётся в {upcoming['year']} году. {upcoming['action']}")
                chapters.append({
                    "heading": "Личный год и девятилетний цикл",
                    "paragraphs": introduction,
                    "bullets": [f"{year['year']} · {year['number']} · {year['theme']}" for year in cycle["years"]],
                    "entries": [{
                        "heading": f"{current['year']} · {current['theme']}",
                        "paragraphs": [current["action"], current["evidence"]],
                        "formula": current["formula"], "question": current["question"],
                        **({"month_period": published[0]["period"], "year_practice": True}
                           if published and published[0].get("year_practice") else {}),
                    }],
                })
        if finance:
            chapters.append({
                "heading": "Финансовый календарь на 30 дней",
                "paragraphs": [
                    "Сохранённые даты сверки из отчёта. Выбери один вопрос и ответь на него по своим записям.",
                ],
                "bullets": [],
                "entries": [
                    {
                        "heading": f"{date.fromisoformat(event['day']):%d.%m.%Y} · {event['topic']}",
                        "paragraphs": [event["measure"]] if event["measure"] else [], "question": event["question"],
                        **({"finance_day": event["day"]} if event.get("week") else {}),
                        **({"repeat_of": event["repeat_of"]} if event.get("repeat_of") else {}),
                        **({"transit_details": event["transit_details"]} if event.get("transit_details") else {}),
                    }
                    for event in finance["events"]
                ],
            })
        solar_plan = snapshot.get("solar_months")
        if isinstance(solar_plan, dict) and (example := solar_plan.get("goal_example")):
            chapters.append({
                "heading": example["heading"], "paragraphs": [
                    example["intro"], example["title"], f"Тема соляра · {example['focus']}",
                ], "bullets": [],
                "entries": [
                    {"heading": stage["label"], "paragraphs": [
                        f"Период {stage['period']} · {date.fromisoformat(stage['date']):%d.%m.%Y}", stage["text"],
                    ], "solar_period": stage["period"]}
                    for stage in example["stages"]
                ],
            })
        if steps := saved_practice_steps(snapshot.get("practice_plan")):
            chapters.append({
                "heading": "План на четыре недели",
                "paragraphs": ["Для каждой недели есть действие и вопрос для записи результата."],
                "bullets": [],
                "entries": [
                    {"heading": f"Неделя {week} · {step['title']}", "formula": step.get("basis"),
                     "paragraphs": [step["action"]], "question": f"Что записать · {step['result']}", "practice_week": week}
                    for week, step in enumerate(steps, start=1)
                ],
            })
        return chapters + continuation

    @staticmethod
    def _reading_month_continuation(entries: list[dict], heading: str) -> list[dict]:
        """Группирует последующие пробы по три и оставляет прежние главы на своих местах."""
        size = REPORT_PDF_MONTH_COUNT
        return [
            {"heading": f"{heading} · месяцы {offset + 1}-{offset + size}",
             "paragraphs": [], "bullets": [], "entries": entries[offset:offset + size]}
            for offset in range(size, len(entries), size)
        ]

    def _reading_pair_chapters(self, comparison: dict, evidence: dict[str, dict]) -> list[dict]:
        """Открывает в читалке совместные упражнения из сохранённых карт."""
        chapters = []
        if practices := comparison.get("practices"):
            cards = pair_exercise_cards(comparison)
            entries = []
            for practice in practices:
                marker = f"Совместное упражнение · {practice['title']}"
                review = practice.get("review_question")
                detail = evidence.get(practice["title"], {}).get("detail")
                bullets = [f"Что записать вместе · {practice['result']}"]
                if review:
                    bullets.append(f"Через неделю · {review}")
                entries.append({
                    "heading": practice["title"], "formula": practice["basis"],
                    **({"calculation_detail": detail} if detail else {}),
                    "paragraphs": [f"{practice['situation']} {practice['step']}"],
                    "question": practice["question"], "bullets": bullets, "practice_week": 2,
                    **({"share_card": cards[practice["title"]]} if practice["title"] in cards else {}),
                    "pair_note": {
                        "week": 2, "note_marker": marker,
                        "note_template": "\n".join(filter(None, (
                            marker, "Что попробуем вместе —", "Дата сверки —", review, "Что получилось —",
                        ))),
                    },
                })
            chapters.append({
                "heading": "Совместные упражнения",
                "paragraphs": ["Выберите одну ситуацию и договоритесь о небольшом действии на неделю."],
                "bullets": [], "entries": entries,
            })
        if perspectives := comparison.get("perspectives"):
            labels = ("Первая карта", "Вторая карта")
            chapters.append({
                "heading": "Два взгляда на одну ситуацию",
                "paragraphs": ["Ответьте каждый на свой вопрос, а затем попробуйте общий шаг."],
                "bullets": [],
                "entries": [{
                    "heading": topic["title"], "paragraphs": [], "bullets": [topic["trial"]],
                    "people": [
                        {"label": label, "formula": person["basis"] or "Вопрос по вашему опыту",
                         "question": person["question"]}
                        for label, person in zip(labels, topic["people"], strict=True)
                    ],
                } for topic in perspectives],
            })
        return chapters

    def _reading_life_path(self, person: object, *, label: str = "") -> list[str]:
        """Добавляет сохранённый жизненный путь и его формулу в читалку."""
        if not isinstance(person, dict) or not isinstance(person.get("life_path"), int):
            return []
        title = f"Число жизненного пути · {person['life_path']}"
        if isinstance(theme := person.get("life_theme"), str):
            title += f" · {theme}"
        if label:
            title = f"{label} · {title}"
        formula = person.get("formula")
        return [title, formula] if isinstance(formula, str) and formula else [title]

    def _reading_birthdays(self, people: tuple[tuple[str, object], ...]) -> list[dict]:
        """Показывает сохранённое число и упражнение без пересчёта по анкете."""
        entries = []
        for label, person in people:
            birthday = person.get("birthday") if isinstance(person, dict) else None
            if isinstance(birthday, dict) and all(key in birthday for key in ("number", "theme", "practice")):
                heading = f"Число дня рождения · {birthday['number']} · {birthday['theme']}"
                entries.append({"heading": f"{label} · {heading}" if label else heading, "paragraphs": [birthday["practice"]]})
        return entries

    def _make_insight(self, section: dict[str, Any]) -> str:
        """Показывает связь с картой в обзоре, если она дана в разделе."""
        paragraphs = section["paragraphs"]
        for paragraph in paragraphs:
            if paragraph.startswith(("В карте рождения ", "В карте соляра ", "По дате рождения ", "Солнце в доме ")):
                return paragraph
        if choices := section["bullets"] or paragraphs:
            return choices[0]
        return "Главный смысл раздела — выбрать один ясный шаг и применить его бережно."

    def _build_insight_cards(self, sections: list[dict[str, Any]]) -> list[dict[str, str]]:
        """Русский комментарий: выбирает краткие фрагменты с заголовками исходных разделов."""
        cards = []
        for section in sections[:3]:
            insight = section["insight"]
            if len(insight) > 190:
                insight = insight[:189].rsplit(maxsplit=1)[0].rstrip(" ,;:") + "…"
            cards.append({"label": section["heading"], "text": insight})
        return cards

    def _build_recommendations(self, product_code: str, sections: list[dict[str, Any]]) -> list[str]:
        """Русский комментарий: функция `_build_recommendations` в `app/services/reports/renderer.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        if product_code == "free_mini_report":
            return [
                "Выберите две похожие задачи и начните пробную неделю в разделе «Анкеты» или командой /week в Telegram.",
                "Сравните два способа начала. В каждой задаче запишите время до первого действия и результат первых десяти минут работы.",
                "На седьмой день откройте свою запись, сравните обе попытки и выберите один способ для следующей задачи.",
            ]
        extracted = []
        for section in sections:
            heading = section["heading"].lower()
            if "рекоменда" in heading or "план действий" in heading:
                tips = section["bullets"] or section["paragraphs"]
                extracted.extend(
                    tip for tip in tips
                    if not tip.lower().startswith(("мягкий дисклеймер:", "о назначении отчёта:"))
                )
        common = [
            "Выберите один главный фокус на ближайшие 7 дней и закрепите его в календаре.",
            "Отмечайте повторяющиеся события: именно они чаще всего показывают ключевую тему периода.",
            "Возвращайтесь к отчёту после важных решений — он работает как карта смыслов, а не как жёсткий прогноз.",
        ]
        product_specific = {
            "finance_report": "Разделите финансовые решения на три группы: сохранить, усилить, протестировать.",
            "relationship_report": "Сформулируйте один честный разговор, который улучшит качество контакта.",
            "child_report": "Наблюдайте, где ребёнок проявляет естественный интерес без внешнего давления.",
            "solar_year_report": "Определите квартальный ритм: запуск, укрепление, корректировка, завершение.",
            "vip_all_reports": "Соберите общий план действий: личная энергия, отношения, деньги, годовой цикл.",
        }
        if extracted:
            return extracted[:3]
        if product_code in product_specific:
            return [product_specific[product_code], *common[:2]]
        return common

    def _build_checklist(self, product_code: str) -> list[str]:
        """Русский комментарий: функция `_build_checklist` в `app/services/reports/renderer.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        if product_code == "free_mini_report":
            return ["Выбрать две похожие задачи", "Записать две попытки", "Сверить заметки на седьмой день"]
        base = ["Выделить главный инсайт", "Записать один практический шаг", "Вернуться к отчёту через 7 дней"]
        extra = {
            "finance_report": ["Проверить бюджетный фокус", "Назначить дату финансового ревью"],
            "relationship_report": ["Сформулировать мягкую просьбу", "Договориться о спокойном разговоре"],
            "child_report": ["Отметить сильную сторону ребёнка", "Снизить давление в одном учебном процессе"],
            "solar_year_report": ["Разложить год на кварталы", "Выбрать тему ближайшего месяца"],
            "vip_all_reports": ["Собрать общий план", "Расставить приоритеты по сферам"],
        }
        return [*(extra.get(product_code, []) or []), *base]

    def _build_upsell(self, product_code: str, *, mode: str | None = None) -> str:
        """Готовит следующий шаг с учётом программы и доступной точности карты."""
        if product_code == "vip_all_reports":
            return "VIP-пакет уже включает максимальную глубину: сохраните отчёт и используйте его как персональную карту года."
        if product_code == "free_mini_report":
            return "Мини-разбор показывает фрагмент карты. Полный отчёт даст больше разделов, примеров и персональных рекомендаций."
        if product_code == CAREER_PRODUCT:
            return "На четвёртой неделе открой результаты обеих проб и выбери одну проверку с конкретной датой."
        if product_code == FINANCE_PRODUCT and mode == DATE_ONLY_MODE:
            return "Сохрани первый замер в личном плане. В конце второй недели вернись к нему и сравни результат по выбранному показателю."
        return "Для более глубокого разбора можно перейти к VIP-пакету с полной персональной картой."

    def _date_ru(self, value: Any) -> str:
        """Русский комментарий: функция `_date_ru` в `app/services/reports/renderer.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        if value is None or isinstance(value, Undefined):
            return "—"
        if isinstance(value, str):
            try:
                value = date.fromisoformat(value)
            except ValueError:
                return value
        try:
            if hasattr(value, "strftime"):
                return value.strftime("%d.%m.%Y")
        except Exception:
            return "—"
        return str(value)

    def _time_ru(self, value: Any) -> str:
        """Русский комментарий: функция `_time_ru` в `app/services/reports/renderer.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        if value is None or isinstance(value, Undefined):
            return "—"
        try:
            if hasattr(value, "strftime"):
                return value.strftime("%H:%M")
        except Exception:
            return "—"
        return str(value)
