"""Проверяет нумерологию по анкете и её сохранение в оплаченных отчётах."""

from datetime import UTC, date, datetime
from types import SimpleNamespace

from app.models.report import Report
from app.services.ai.report_generator import ReportGenerator
from app.services.astro.ephemeris import natal_ephemeris
from app.services.astro.interpretation import SIGN_PRACTICES
from app.services.astro.numerology import numerology_snapshot, pair_following_months, pair_numerology_snapshot, recent_day_practices
from app.services.reports.child_observations import (
    CHILD_FOCUS_LABELS, child_observation_examples, child_observation_practice, child_observation_sheet,
)
from app.services.reports.finance_focus import FINANCE_FOCUS_BY_POINT, FINANCE_FOCUS_LABELS
from app.services.reports.interactive_practice import interactive_practice, practice_payload
from app.services.reports.month_journal import report_months
from app.services.reports.month_practice import REPORT_MONTH_EXERCISES, report_numerology
from app.services.reports.practice_links import PracticeLink
from app.services.reports.quality_checker import ReportQualityChecker
from app.services.reports.quarter_examples import QUARTER_EXAMPLE_TITLE, quarter_review_example
from app.services.reports.relationship_practice import relationship_practice, request_review
from app.services.reports.renderer import ReportRenderer
from app.services.reports.snapshot import report_snapshot


def test_numerology_at_local_month_and_year_boundary():
    """При одинаковом UTC показывает месяц анкеты и следующий год без пропусков."""
    instant = datetime(2026, 12, 31, 18, tzinfo=UTC)
    local = numerology_snapshot(date(1996, 2, 2), "Asia/Novosibirsk", now=instant, product_code="finance_report")
    earlier = numerology_snapshot(date(1996, 2, 2), "UTC", now=instant, product_code="free_mini_report")
    assert local["life_path"] == 11
    assert local["formula"] == "2 + 2 + 7 = 11"
    assert [month["period"] for month in local["months"]] == ["2027-01", "2027-02", "2027-03"]
    assert local["months"][0]["year_number"] == 6 and local["months"][0]["number"] == 7
    years = local["year_cycle"]
    assert years["reference_year"] == 2027 and years["start_year"] == 2022 and years["end_year"] == 2030
    assert [year["number"] for year in years["years"]] == list(range(1, 10))
    assert years["years"][5]["formula"] == local["months"][0]["year_formula"]
    assert len({year["evidence"] for year in years["years"]}) == 9
    assert earlier["months"][0]["period"] == "2026-12" and earlier["months"][0]["number"] == 8
    assert len(earlier["months"]) == 1 and earlier["exercise"] is None
    assert numerology_snapshot("30.02.2026", "UTC", now=instant) is None
    assert numerology_snapshot(date(2027, 2, 2), "UTC", now=instant) is None


def test_birthday_numbers_keep_all_calendar_days_and_select_distinct_practices():
    """День рождения остаётся целым, а каждый день получает своё упражнение."""
    instant = datetime(2026, 12, 31, 18, tzinfo=UTC)
    numbers = [numerology_snapshot(date(1992, 1, day), "UTC", now=instant)["birthday"] for day in range(1, 32)]
    assert [item["number"] for item in numbers] == list(range(1, 32))
    assert len({item["practice"] for item in numbers}) == 31
    leap = numerology_snapshot("29.02.2020", "Asia/Novosibirsk", now=instant)["birthday"]
    assert leap == numbers[28]
    assert numerology_snapshot("29.02.2021", "UTC", now=instant) is None


def test_repeated_cycle_number_shows_a_different_practice():
    """Повтор числа на стыке года не дублирует вопросы в одном календаре."""
    snapshot = numerology_snapshot(
        date(1992, 8, 14), "UTC", now=datetime(2026, 11, 15, tzinfo=UTC), product_code="finance_report",
    )
    november, _, january = snapshot["months"]
    assert november["number"] == january["number"] == 7
    assert november["action"] != january["action"] and november["question"] != january["question"]


def test_twelve_month_plan_uses_the_same_current_cycle_and_shows_the_year_change():
    """Сверяет подстановку даты и полные 12 месяцев при переходе через январь."""
    birth_date = date(1992, 8, 14)
    instant = datetime(2026, 11, 30, 18, tzinfo=UTC)
    current = numerology_snapshot(birth_date, "Asia/Novosibirsk", now=instant)["months"][0]
    plan = numerology_snapshot(birth_date, "Asia/Novosibirsk", now=instant, month_count=12)["months"]
    assert len(plan) == 12 and plan[-1]["period"] == "2027-11"
    assert plan[0] == current
    assert current["year_formula"] == "14 + 8 + 2026 = 2048 → 5"
    assert current["formula"] == "5 + 12 = 17 → 8"
    assert plan[1]["period"] == "2027-01"
    assert plan[1]["year_formula"] == "14 + 8 + 2027 = 2049 → 6"
    assert plan[1]["formula"] == "6 + 1 = 7"


def test_report_year_preserves_published_months_and_extends_each_paid_theme():
    """Сопоставляет новые и старые версии всех платных планов на переходе года."""
    birthday = date(1996, 2, 6)
    instant = datetime(2026, 11, 30, 18, tzinfo=UTC)
    zone = "Asia/Novosibirsk"
    actions = set()
    for code in REPORT_MONTH_EXERCISES:
        legacy = numerology_snapshot(birthday, zone, product_code=code, now=instant)
        current = report_numerology(birthday, zone, code, now=instant)
        assert current["timezone"] == zone and len(current["months"]) == 3
        assert [month["year_number"] for month in current["months"]] == [9, 1, 1]
        first, _, third = current["months"]
        assert first["number"] == third["number"]
        assert first["question"] != third["question"] and first["label"].lower() in third["action"]
        assert current["following_months"][-1]["period"] == "2027-11"
        practice = Report(product_code=code, status="ready", pdf_file_path="demo.pdf", chart_data={"numerology": current})
        old_report = Report(product_code=code, status="ready", pdf_file_path="demo.pdf", chart_data={"numerology": legacy})
        new_months, old_months = report_months(practice), report_months(old_report)
        assert [month["from_pdf"] for month in new_months] == [True] * 3 + [False] * 9
        trial = new_months[0]["birthday"]
        assert current["birthday"]["practice"] in trial["step"]
        assert all("birthday" not in month for month in new_months[1:])
        assert ("сколько подсказок" in trial["instruction"]) == (code == "child_report")
        assert [month["action"] for month in old_months[:3]] == [month["action"] for month in legacy["months"]]
        assert [(m["period"], m["number"], m["formula"], m["action"]) for m in old_months[3:]] == [
            (m["period"], m["number"], m["formula"], m["action"]) for m in new_months[3:]
        ]
        assert old_months[3]["year_formula"] == legacy["months"][1]["year_formula"]
        assert old_months[3]["calculations"] == new_months[3]["calculations"]
        for source, expected in ((current, new_months), (legacy, old_months)):
            chapters = ReportRenderer().reading_chapters("## Обзор\nПример.", {"numerology": source}, None, product_code=code)
            named = {chapter["heading"]: chapter for chapter in chapters}
            entries = [
                entry for entry in named["Числа рождения и личные месяцы"]["entries"] if not entry.get("birthday_trial")
            ]
            for start in (4, 7, 10):
                entries.extend(named[f"Личные пробы · месяцы {start}-{start + 2}"]["entries"])
            for entry, month in zip(entries, expected, strict=True):
                assert entry["month_period"] == month["period"] and entry["month_label"] == month["label"]
                assert entry["paragraphs"] == [month["action"]] and entry["question"] == month["questions"][0]
                assert entry["formula"] == month["formula"] and entry["year_formula"] == month["year_formula"]
        assert entries[2]["previous_month"] == entries[0]["month_period"]
        arguments = {
            "bot": SimpleNamespace(brand_name="Astro AI"), "product_code": code, "title": "Отчёт",
            "content_text": "## Обзор\nПример.", "profile": {"name": "Анна", "birth_date": birthday},
            "practice_link": PracticeLink(None, web=True, report_months_url="https://astro.example/months"),
        }
        pdf_html = ReportRenderer().render_html(chart_data=practice.chart_data, **arguments)
        assert 'href="#report-number-year"' in pdf_html and pdf_html.count("data-number-period=") == 12
        assert pdf_html.count('class="report-section personal-year-practice"') == 4
        assert pdf_html.count("К обзору 12 месяцев") == 4
        assert f'href="#report-personal-month-{first["period"]}">К предыдущей пробе' in pdf_html
        example = quarter_review_example(code, current, paired=False)
        assert all(text in pdf_html for text in (example["title"], *example["observations"], example["summary"], example["next_step"]))
        assert QUARTER_EXAMPLE_TITLE in pdf_html and 'href="#quarter-example-title"' in pdf_html
        assert f'?period={new_months[0]["period"]}&amp;quarter_review=1#report-month-blocks' in pdf_html
        assert f'?period={new_months[-1]["period"]}&amp;year_review=1#report-year-review' in pdf_html
        if code != "child_report":
            year_cycle = current["year_cycle"]
            assert [year["number"] for year in year_cycle["years"]] == list(range(1, 10))
            assert year_cycle["reference_year"] == 2026 and year_cycle["end_year"] == 2026
            assert (year_cycle["next_cycle"]["year"], year_cycle["next_cycle"]["number"]) == (2027, 1)
            assert 'href="#report-numerology-cycle"' in pdf_html and pdf_html.count("data-personal-year=") == 9
            assert 'Записать шаг в дневник отчёта' in pdf_html
            first_period = new_months[0]["period"]
            assert f'href="https://astro.example/months?period={first_period}#report-month-year-practice"' in pdf_html
            action = year_cycle["years"][-1]
            assert new_months[0]["year_practice"]["step"] == f"{action['action']}\n{action['evidence']}"
            assert not any("year_practice" in month for month in new_months[1:])
            old_chart = {"numerology": {key: value for key, value in current.items() if key != "year_cycle"}}
            assert 'href="#report-numerology-cycle"' not in ReportRenderer().render_html(chart_data=old_chart, **arguments)
        else:
            assert 'href="#report-numerology-cycle"' not in pdf_html
        target = f"https://astro.example/months?period={new_months[0]['period']}#report-month-birthday"
        assert f'href="{target}"' in pdf_html
        for month in new_months:
            period = month["period"]
            assert f'data-number-period="{period}"' in pdf_html
            anchor = f'report-personal-month-{period}'
            assert f'href="#{anchor}"' in pdf_html and pdf_html.count(f'id="{anchor}"') == 1
            card = pdf_html.split(f'id="{anchor}"', 1)[1].split("</article>", 1)[0]
            assert month["questions"][0] in card and month["action"] in card and month["formula"] in card
            assert f'https://astro.example/months?period={period}' in card
            assert f'href="https://astro.example/months?period={month["period"]}"' in pdf_html
            assert month["action"] in pdf_html
        legacy_html = ReportRenderer().render_html(chart_data=old_report.chart_data, **arguments)
        assert legacy_html.count("data-number-period=") == 12 and "Сверка 30.11" in legacy_html
        actions.add(new_months[0]["action"])
    assert len(actions) == len(REPORT_MONTH_EXERCISES)
    from_february = report_numerology(birthday, zone, "finance_report", now=datetime(2026, 2, 1, tzinfo=UTC))
    reused = from_february["months"] + from_february["following_months"]
    assert reused[0]["number"] == reused[9]["number"] == reused[11]["number"]
    assert reused[0]["label"].lower() in reused[9]["action"]
    assert reused[9]["label"].lower() in reused[11]["action"]
    free = report_numerology(birthday, zone, "free_mini_report", now=instant)
    assert len(free["months"]) == 1 and "following_months" not in free


def test_quarter_examples_follow_the_saved_focus_and_cover_all_paid_programs():
    """Выбирает уникальные ситуации для программ и задач, включая самостоятельный и парный режимы."""
    examples = [quarter_review_example(code, {}, paired=False) for code in REPORT_MONTH_EXERCISES]
    examples.append(quarter_review_example("relationship_report", {}, paired=True))
    for code, focuses in (("finance_report", FINANCE_FOCUS_LABELS), ("child_report", CHILD_FOCUS_LABELS)):
        examples.extend(quarter_review_example(code, {"focus": {"code": focus}}, paired=False) for focus in focuses)
        assert quarter_review_example(code, {"focus": {"code": "unexpected"}}, paired=False) == (
            quarter_review_example(code, {}, paired=False)
        )
    assert len({example["title"] for example in examples}) == len(examples) == (
        len(REPORT_MONTH_EXERCISES) + 1 + len(FINANCE_FOCUS_LABELS) + len(CHILD_FOCUS_LABELS)
    )
    assert all(len(example["observations"]) == 3 and example["summary"] and example["next_step"] for example in examples)
    assert quarter_review_example("free_mini_report", {}, paired=False) is None


def test_selected_focus_shapes_all_months_and_survives_rebuilding_the_continuation():
    """Сверяет шесть вариантов с PDF, читалкой и продолжением по сохранённой теме."""
    instant = datetime(2026, 11, 30, 18, tzinfo=UTC)
    options = (
        ("finance_report", "finance_focus", date(1996, 2, 6), FINANCE_FOCUS_LABELS),
        ("child_report", "child_focus", date(2020, 2, 6), CHILD_FOCUS_LABELS),
    )
    for code, field, birthday, focuses in options:
        profile = {"name": "Анна", "birth_date": birthday, "timezone": "Asia/Novosibirsk"}
        baseline = report_snapshot({}, profile, product_code=code, now=instant)["numerology"]
        baseline_months = baseline["months"] + baseline["following_months"]
        assert "focus" not in baseline
        actions = set()
        questions = set()
        for focus, label in focuses.items():
            snapshot = report_snapshot({}, profile, product_code=code, now=instant, **{field: focus})
            numbers = snapshot["numerology"]
            months = numbers["months"] + numbers["following_months"]
            assert numbers["focus"] == {"code": focus, "label": label}
            assert len(months) == 12
            assert [(m["period"], m["number"], m["formula"]) for m in months] == [
                (m["period"], m["number"], m["formula"]) for m in baseline_months
            ]
            assert all(m["action"] != standard["action"] for m, standard in zip(months, baseline_months, strict=True))
            assert any(m["action"].startswith(("Вернись к заданию", "Вернитесь к заданию")) for m in months)
            actions.add(tuple(month["action"] for month in months))
            questions.add(tuple(month["question"] for month in months))
            report = Report(product_code=code, status="ready", pdf_file_path="demo.pdf", chart_data=snapshot)
            journal = report_months(report)
            assert [m["action"] for m in journal] == [m["action"] for m in months]
            fallback_numbers = {key: value for key, value in numbers.items() if key != "following_months"}
            recovered = report_months(Report(product_code=code, status="ready", pdf_file_path="demo.pdf",
                                             chart_data={"numerology": fallback_numbers}))
            fields = ("period", "number", "formula", "action", "questions")
            assert [tuple(m[key] for key in fields) for m in recovered] == [tuple(m[key] for key in fields) for m in journal]
            renderer = ReportRenderer()
            html = renderer.render_html(
                bot=SimpleNamespace(brand_name="Astro AI"), product_code=code, title="Отчёт",
                profile=profile, content_text="## Обзор\nПример.", chart_data=snapshot,
            )
            assert f"Тема заданий · <strong>{label}</strong>" in html
            assert all(month["action"] in html for month in months)
            chapters = renderer.reading_chapters("## Обзор\nПример.", snapshot, None)
            chapter = next(c for c in chapters if c["heading"] == "Числа рождения и личные месяцы")
            assert f"Тема заданий месяца · {label}." in chapter["paragraphs"]
        assert len(actions) == len(questions) == len(focuses)


def test_recent_day_practices_follow_the_local_date_and_recompute_the_previous_year():
    """Сверяет день в часовом поясе анкеты и пересчёт месяца и года для прошлых дат."""
    instant = datetime(2026, 12, 31, 18, tzinfo=UTC)
    birthday = date(1996, 2, 2)
    plan = recent_day_practices(birthday, "Asia/Novosibirsk", now=instant)
    assert plan["timezone"] == "Asia/Novosibirsk"
    assert [day["day"] for day in plan["days"]] == [
        "2027-01-01", "2026-12-31", "2026-12-30", "2026-12-29", "2026-12-28", "2026-12-27", "2026-12-26",
    ]
    today, yesterday = plan["days"][:2]
    assert today["number"] == 8 and today["formula"] == "7 + 1 = 8"
    assert today["year_formula"] == "2 + 2 + 2027 = 2031 → 6" and today["month_formula"] == "6 + 1 = 7"
    assert yesterday["number"] == 3 and yesterday["formula"] == "8 + 31 = 39 → 3"
    assert yesterday["year_formula"] == "2 + 2 + 2026 = 2030 → 5" and yesterday["month_formula"] == "5 + 12 = 17 → 8"
    assert today["action"] != yesterday["action"] and today["question"] != yesterday["question"]
    assert recent_day_practices(birthday, "unknown/zone", now=instant)["days"][0] == yesterday


def test_pair_numbers_share_calendar_and_change_with_each_birth_date():
    """Сохраняет независимый расчёт двоих и единые месяцы на границе года."""
    instant = datetime(2026, 12, 31, 18, tzinfo=UTC)
    first, second = date(1996, 2, 2), date(1980, 10, 22)
    pair = pair_numerology_snapshot(first, second, "Asia/Novosibirsk", now=instant)
    assert pair["first"]["life_path"] == 11 and pair["first"]["formula"] == "2 + 2 + 7 = 11"
    assert pair["second"]["life_path"] == 5 and pair["second"]["year_number"] == 7
    assert pair["first"]["birthday"]["number"] == 2 and pair["second"]["birthday"]["number"] == 22
    primary = {"numerology": numerology_snapshot(first, "Asia/Novosibirsk", now=instant), "pair_numerology": pair}
    chapters = {chapter["heading"]: chapter for chapter in ReportRenderer().reading_chapters("Разбор", primary, None)}
    reading, guide = chapters["Числа для двоих"], chapters["Как попробовать два подхода"]
    assert reading["heading"] == "Числа для двоих"
    assert [entry["heading"] for entry in reading["entries"][:2]] == [
        "Первая анкета · Число дня рождения · 2 · Два взгляда",
        "Вторая анкета · Число дня рождения · 22 · Быстрый прототип",
    ]
    assert guide["bullets"] == pair["birthday_practice"] and len(guide["bullets"]) == 3
    assert [month["period"] for month in pair["months"]] == ["2027-01", "2027-02", "2027-03"]
    january = pair["months"][0]
    first_reading_month = reading["entries"][2]
    assert first_reading_month["month_period"] == january["period"]
    assert [person["question"] for person in first_reading_month["people"]] == [
        january["first"]["question"], january["second"]["question"],
    ]
    assert (january["first"]["number"], january["second"]["number"]) == (7, 8)
    assert pair["first"]["year_formula"] == "2 + 2 + 2027 = 2031 → 6"
    assert january["first"]["formula"] == "6 + 1 = 7" and january["second"]["formula"] == "7 + 1 = 8"
    assert january["first"]["question"] != january["second"]["question"]
    assert [entry["month_period"] for entry in chapters["Вопросы для двоих · месяцы 10-12"]["entries"]] == [
        "2027-10", "2027-11", "2027-12",
    ]
    reverse = pair_numerology_snapshot(second, first, "Asia/Novosibirsk", now=instant)
    assert reverse["months"][0]["second"] == january["first"]
    assert reverse["first"] == pair["second"]
    assert pair_numerology_snapshot(first, "30.02.1988", "Asia/Novosibirsk", now=instant) is None

    year_end = datetime(2026, 11, 15, tzinfo=UTC)
    repeated = pair_numerology_snapshot(date(1992, 8, 14), second, "UTC", now=year_end)
    november, _, january = [month["first"] for month in repeated["months"]]
    assert november["number"] == january["number"] == 7 and november["question"] != january["question"]

    earlier_birth = date(1996, 2, 6)
    legacy = pair_numerology_snapshot(earlier_birth, second, "UTC", now=year_end)
    assert legacy["first"]["year_number"] == 9
    published = legacy.pop("timezone")
    assert published == "UTC"
    continuation = pair_following_months(legacy)
    assert len(continuation) == 9 and continuation[0]["period"] == "2027-02" and continuation[-1]["period"] == "2027-10"
    for side, birthday in (("first", earlier_birth), ("second", second)):
        direct = numerology_snapshot(birthday, "UTC", now=year_end, month_count=12)["months"][3:]
        assert [(entry[side]["number"], entry[side]["formula"]) for entry in continuation] == [
            (month["number"], month["formula"]) for month in direct
        ]
        assert continuation[0][side]["year_formula"] == legacy["months"][-1][side]["year_formula"]
        assert "year_from_snapshot" not in continuation[0][side]

    september = datetime(2026, 9, 3, tzinfo=UTC)
    new_pair = pair_numerology_snapshot(earlier_birth, second, "UTC", now=september)
    report = Report(
        product_code="relationship_report", status="ready", pdf_file_path="demo.pdf",
        chart_data={"pair_numerology": new_pair},
    )
    months = report_months(report)
    assert [month["period"] for month in months] == [
        *(f"2026-{month:02d}" for month in range(9, 13)),
        *(f"2027-{month:02d}" for month in range(1, 9)),
    ]
    assert months[4]["calculations"] == [
        {"label": "Участник 1 · Личный год", "formula": "6 + 2 + 2027 = 2035 → 1"},
        {"label": "Участник 1 · Личный месяц", "formula": "1 + 1 = 2"},
        {"label": "Участник 2 · Личный год", "formula": "22 + 10 + 2027 = 2059 → 7"},
        {"label": "Участник 2 · Личный месяц", "formula": "7 + 1 = 8"},
    ]
    old_pair = {key: value for key, value in new_pair.items() if key != "following_months"}
    report.chart_data = {"pair_numerology": old_pair}
    periods = {month["period"]: month for month in report_months(report)}
    assert [month["questions"] for month in periods.values()] == [month["questions"] for month in months]
    assert periods["2026-12"]["calculations"][0] == {
        "label": "Участник 1 · Личный год", "formula": old_pair["first"]["year_formula"],
    }
    january = periods["2027-01"]["calculations"]
    assert january[:2] == [
        {"label": "Участник 1 · Личный год по сохранённому числу", "formula": "9 + 1 = 10 → 1"},
        {"label": "Участник 1 · Личный месяц", "formula": "1 + 1 = 2"},
    ]
    assert january[2]["label"] == "Участник 2 · Личный год по сохранённому числу"
    assert january[3]["label"] == "Участник 2 · Личный месяц"


def test_child_observations_select_new_exercises_at_age_boundaries():
    """Проверяет разные упражнения, обе стороны границ возраста и отсутствие взрослого листа."""
    today = date(2026, 12, 1)
    by_age = [
        (date(2026, 12, 1), "до 3 лет"),
        (date(2023, 12, 2), "до 3 лет"),
        (date(2023, 12, 1), "от 3 до 5 лет"),
        (date(2020, 12, 2), "от 3 до 5 лет"),
        (date(2020, 12, 1), "от 6 до 11 лет"),
        (date(2014, 12, 2), "от 6 до 11 лет"),
        (date(2014, 12, 1), "от 12 до 17 лет"),
        (date(2008, 12, 2), "от 12 до 17 лет"),
    ]
    changes = set()
    comparison_cases = {}
    focused_observations = {"transition": {}, "rest": {}}
    focused_reviews = {"transition": {}, "rest": {}}
    examples = {group["label"]: {row["focus"]: row for row in group["situations"]}
                for group in child_observation_examples()}
    assert list(examples) == ["до 3 лет", "от 3 до 5 лет", "от 6 до 11 лет", "от 12 до 17 лет"]
    for birthday, label in by_age:
        sheet = child_observation_sheet(birthday, today=today)
        assert sheet["age_band"] == label
        changes.add(sheet["change"])
        followup = child_observation_practice(sheet)["support_review"]
        assert followup["activity"]["week"] == 4 and followup["action"] == sheet["followup"]["review"]["action"]
        old_sheet = {key: value for key, value in sheet.items() if key not in {"followup", "comparison_example"}}
        assert "support_review" not in child_observation_practice(old_sheet)
        assert "comparison_example" not in child_observation_practice(old_sheet)
        assert set(examples[label]) == set(CHILD_FOCUS_LABELS)
        for focus, example in examples[label].items():
            expected = child_observation_sheet(birthday, today=today, focus=focus)
            assert example["label"] == expected["focus_label"]
            for field in ("situation", "change", "observe", "example"):
                assert example[field] == expected[field]
            assert example["review"] == expected["followup"]["review"]["action"]
            practice = child_observation_practice(expected)
            comparison = practice["comparison_example"]
            assert tuple(row["heading"] for row in comparison["episodes"]) == practice["rows"]
            assert [row["different_setting"] for row in comparison["episodes"]] == [False, False, False, True]
            assert comparison["comparison"] and comparison["next_step"]
            comparison_cases[focus, label] = comparison["setting"]
        for focus, focus_label in (("transition", "Переход между делами"), ("rest", "Пауза после нагрузки")):
            selected = child_observation_sheet(birthday, today=today, focus=focus)
            assert selected["age_band"] == label and selected["focus_label"] == focus_label
            assert selected["change"] != sheet["change"]
            assert child_observation_practice(selected)["focus_label"] == focus_label
            focused_observations[focus][label] = selected["observe"]
            focused_reviews[focus][label] = selected["followup"]["review"]["action"]
    assert len(changes) == 4
    assert len(set(comparison_cases.values())) == 12
    assert all(len(set(items.values())) == 4 for items in focused_observations.values())
    assert all(len(set(items.values())) == 4 for items in focused_reviews.values())
    for birthday in (date(2026, 12, 2), date(2008, 12, 1), "31.11.2023", None):
        assert child_observation_sheet(birthday, today=today) is None


def test_paid_practice_plan_uses_calculated_calendar_sign_and_house():
    """Проверяет связь действий с календарём, устойчивыми знаками и домом соляра."""
    profiles = [
        {"birth_date": "1992-07-10", "birth_time": "08:45", "birth_city": "Санкт-Петербург", "timezone": "Europe/Moscow"},
        {"birth_date": "1992-08-14", "birth_time": "08:45", "birth_city": "Новосибирск", "timezone": "Asia/Novosibirsk"},
    ]
    day = date(2026, 11, 30)
    plans = []
    for profile in profiles:
        astro = natal_ephemeris(profile, product_code="vip_all_reports", as_of=day)
        first_event = astro["finance_calendar"]["events"][0]
        finance_snapshot = report_snapshot(astro, profile, product_code="finance_report")
        finance = finance_snapshot["practice_plan"]
        assert len(finance) == 4 and first_event["natal"] in finance[0]["basis"]
        assert first_event["aspect"] in finance[0]["basis"]
        plans.append(finance[1]["action"])

        for product in ("relationship_report", "child_report"):
            plan = report_snapshot(astro, profile, product_code=product)["practice_plan"]
            assert astro["chart"]["positions"]["Меркурий"]["sign"] in plan[1]["basis"]
        solar = report_snapshot(astro, profile, product_code="solar_year_report")["practice_plan"]
        assert f"дом {astro['solar_return']['chart']['positions']['Солнце']['house']}" in solar[0]["basis"]
        vip_snapshot = report_snapshot(astro, profile, product_code="vip_all_reports")
        vip = vip_snapshot["practice_plan"]
        expected_focus = FINANCE_FOCUS_BY_POINT[first_event["natal"]]
        assert vip_snapshot["finance_worksheet"]["focus"] == finance_snapshot["finance_worksheet"]["focus"] == expected_focus
        assert vip[2]["basis"] == solar[0]["basis"]
        report = Report(product_code="vip_all_reports", status="ready", pdf_file_path="vip.pdf", chart_data=vip_snapshot)
        interactive = interactive_practice(report, None, paired=False)
        start = practice_payload(interactive, None)["vip_start"]
        assert [choice["week"] for choice in start["choices"]] == [1, 2, 3]
        assert [choice["action"] for choice in start["choices"]] == [step["action"] for step in vip[:3]]
        month = vip_snapshot["numerology"]["months"][0]
        assert start["month"] == {field: month[field] for field in ("label", "formula", "question")}
        assert "Если не получится" in start["choices"][1]["note_template"]
        assert start["goal"]["step"] == vip[3] and start["goal"]["week"] == 4
        assert vip[3]["basis"] == vip[2]["basis"]
        html = ReportRenderer().render_html(
            bot=None, product_code="vip_all_reports", title="VIP", content_text="", profile=profile,
            chart_data=vip_snapshot, practice_link=PracticeLink(None, vip_start_url="https://example.com/plan#vip-start"),
        )
        assert "https://example.com/plan#vip-start" in html and month["question"] in html
        assert html.index("С чего начать") < html.index("Как читать отчёт")
        assert "План одной цели" in html and all(label in html for label, _ in start["goal"]["fields"])
    assert len(set(plans)) == len(profiles)

    date_only = {**profiles[0], "birth_time": None}
    astro = natal_ephemeris(date_only)
    finance = report_snapshot(astro, date_only, product_code="finance_report")["practice_plan"]
    assert "Календарь" not in finance[0].get("basis", "")
    assert finance[0]["title"] == "Расходы за неделю"
    relationship = report_snapshot(astro, date_only, product_code="relationship_report")
    personal = relationship["practice_plan"]
    assert astro["chart"]["positions"]["Меркурий"]["sign"] in personal[1]["basis"]
    request = relationship["relationship_practice"]
    assert request["basis"] == personal[1]["basis"] and request["intro"] == personal[1]["action"]
    assert request["activity"]["week"] == 2 and len(request["fields"]) == 4
    assert "Просьба" in request["activity"]["note_template"]


def test_relationship_examples_are_distinct_and_saved_for_both_worksheets():
    """Сопоставляет 12 тем, общий пример и те же записи в PDF, читалке и плане."""
    titles = set()
    for sign, action in SIGN_PRACTICES["relationship"].items():
        chart = {"natal": {"positions": {"Меркурий": {"sign": sign}}}}
        worksheet = relationship_practice({"action": action}, paired=False, chart_data=chart)
        review = request_review(worksheet)
        titles.add(worksheet["worked_case"]["title"])
        assert worksheet["worked_case"]["title"] == review["case_title"]
        assert all(field["example"] for field in (*worksheet["fields"], *review["fields"]))
    assert len(titles) == 12
    assert request_review()["case_title"] not in titles

    profile = {"name": "Анна", "birth_date": date(1992, 8, 14), "birth_city": "Новосибирск", "timezone": "Asia/Novosibirsk"}
    snapshot = report_snapshot(natal_ephemeris(profile), profile, product_code="relationship_report")
    stored = snapshot["relationship_practice"]
    review = request_review(stored)
    assert review["case_title"] in titles
    saved = {**snapshot, "natal": {}}
    report = Report(product_code="relationship_report", status="ready", pdf_file_path="relationship.pdf", chart_data=saved)
    practice = practice_payload(interactive_practice(report, None, paired=False), None)
    assert practice["relationship_practice"] == stored
    assert practice["request_review"] == {**review, "previous": []}
    renderer = ReportRenderer()
    chapters = {chapter["heading"]: chapter for chapter in renderer.reading_chapters("", saved, None)}
    html = renderer.render_html(
        bot=None, product_code="relationship_report", title="Отношения", content_text="", profile=profile,
        chart_data=saved, practice_link=PracticeLink("https://example.com/paid", web=True),
    )
    for chapter, worksheet in (("Одна ясная просьба", stored), ("Как сработала просьба", review)):
        assert all(field["example"] in html for field in worksheet["fields"])
        assert [entry["paragraphs"][-1] for entry in chapters[chapter]["entries"][:-1]] == [
            field["example"] for field in worksheet["fields"]
        ]
    assert 'href="https://example.com/paid?request=1#relationship-practice"' in html
    assert 'href="https://example.com/paid#relationship-request-review"' in html


async def test_generated_report_keeps_numbers_outside_ai_output(session, seeded_bot):
    """Сохраняет три месяца вместе с отчётом и рисует их из сохранённых чисел."""
    profile = {"birth_date": date(1980, 10, 22), "name": "Анна", "timezone": "Asia/Novosibirsk"}
    generator = ReportGenerator(session)
    reference = datetime(2026, 11, 30, 18, tzinfo=UTC)
    generated = await generator.generate(
        bot_id=seeded_bot.id, product_code="finance_report", language="ru", profile=profile, reference_at=reference,
    )
    numbers = generated.chart_data["numerology"]
    assert numbers["life_path"] == 5 and numbers["formula"] == "22 + 1 + 9 = 32 → 5"
    assert numbers["birthday"]["number"] == 22
    assert len(numbers["months"]) == 3
    assert "Число жизненного пути" not in generated.text
    arguments = dict(
        bot=seeded_bot, product_code="finance_report", title="Финансы",
        content_text=generated.text, profile=profile, chart_data=generated.chart_data,
        generated_at=datetime(2026, 12, 5, 18, tzinfo=UTC),
    )
    renderer = ReportRenderer()
    html = renderer.render_html(**arguments)
    assert "Числа рождения и личный месяц" in html and numbers["months"][0]["question"] in html
    assert "Число дня рождения · 22 · Быстрый прототип" in html and numbers["birthday"]["practice"] in html
    assert "Число дня рождения" not in generated.text
    chapters = renderer.reading_chapters(generated.text, generated.chart_data, None)
    reading = next(chapter for chapter in chapters if chapter["heading"] == "Числа рождения и личные месяцы")
    assert reading["entries"][0]["paragraphs"] == [numbers["birthday"]["practice"]]
    assert [entry["month_period"] for entry in reading["entries"][1:]] == [month["period"] for month in numbers["months"]]
    assert numbers["months"][0]["year_formula"] in html and numbers["months"][0]["formula"] in html
    assert "01.12.2026" in html
    assert [step["title"] for step in generated.chart_data["practice_plan"]] == [
        "Одна категория", "Один эксперимент", "Сверка", "Решение на месяц",
    ]
    assert "План на четыре недели" in html and "Какое правило попробовал" in html
    assert "Числа рождения и личный месяц" not in renderer.render_html(**{**arguments, "chart_data": None})
    assert "Недельное наблюдение за расходами" in renderer.render_html(
        **{**arguments, "chart_data": {"numerology": numbers}},
    )
    previous_numbers = {**numbers, "months": [
        {key: value for key, value in month.items() if key not in {"year_formula", "formula"}}
        for month in numbers["months"]
    ]}
    previous_numbers.pop("birthday")
    previous_html = renderer.render_html(**{**arguments, "chart_data": {"numerology": previous_numbers}})
    assert "Числа рождения и личный месяц" in previous_html
    first_card = previous_html.split(f'id="report-personal-month-{numbers["months"][0]["period"]}"', 1)[1].split("</article>", 1)[0]
    assert numbers["months"][0]["question"] in first_card
    assert "Личный месяц ·" not in first_card
    assert numbers["following_months"][0]["formula"] in previous_html
    assert "Число дня рождения" not in previous_html
    incomplete = {"months": [
        {key: value for key, value in month.items() if key != "year_number"}
        for month in previous_numbers["months"]
    ]}
    assert 'id="report-number-year"' not in renderer.render_html(
        **{**arguments, "chart_data": {"numerology": {**numbers, **incomplete, "following_months": []}}},
    )


async def test_child_report_retains_names_with_yo(session, seeded_bot):
    """Имя с Ё проверяется тем же способом, что и текст детского разбора."""
    profile = {"birth_date": date(2020, 2, 2), "name": "Лёва", "timezone": "UTC"}
    generated = await ReportGenerator(session).generate(
        bot_id=seeded_bot.id, product_code="child_report", language="ru", profile=profile,
    )
    assert ReportQualityChecker().check(
        text=generated.text, product_code="child_report", user_name=profile["name"],
    ).passed
    assert "Лёва" in generated.text
