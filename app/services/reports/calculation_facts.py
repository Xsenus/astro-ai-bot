"""Показывает, на каких расчётах основан сохранённый отчёт."""

from datetime import UTC, date, datetime

from app.services.astro.chart import SIGNS, angular_separation
from app.services.astro.ephemeris import DATE_ONLY_MODE, EPHEMERIS_MODE
from app.services.astro.interpretation import SOLAR_HOUSE_FOCUSES
from app.services.astro.local_birth_time import format_utc_offset
from app.services.astro.sky import sky_event_query


def moon_transition_description(chart: dict | None) -> str | None:
    """Объясняет сохранённую смену знака местным временем без вывода знака рождения."""
    transition = chart.get("moon_sign_transition") if isinstance(chart, dict) else None
    if not isinstance(transition, dict):
        return None
    before, after = transition.get("before"), transition.get("after")
    if before not in SIGNS or after not in SIGNS or before == after:
        return None
    try:
        local = datetime.fromisoformat(transition["local_time"])
    except (KeyError, TypeError, ValueError):
        return None
    offset = local.utcoffset()
    if offset is None:
        return None
    return (
        f"В эту дату Луна сменила знак с «{before}» на «{after}» "
        f"около {local:%H:%M} ({format_utc_offset(int(offset.total_seconds()))}). "
        "Чтобы определить свой знак Луны, уточни время рождения."
    )


def with_report_text_origin(snapshot: dict | None, provider: str, metadata: dict | None = None) -> dict | None:
    """Фиксирует способ подготовки текста в отчёте, включая ответ из кэша."""
    metadata = metadata or {}
    if provider == "mock" or metadata.get("simulated") is True:
        origin = "local_materials"
    elif provider == "openai":
        origin = "external_ai"
    else:
        return snapshot
    return {**(snapshot or {}), "text_origin": origin}


def report_calculation_at(snapshot: dict | None) -> datetime | None:
    """Восстанавливает зафиксированный местный момент расчёта отчёта."""
    stored = snapshot.get("calculation_reference") if isinstance(snapshot, dict) else None
    if not isinstance(stored, dict):
        return None
    try:
        instant = datetime.fromisoformat(stored["at"])
    except (KeyError, TypeError, ValueError):
        return None
    return instant if instant.utcoffset() is not None else None


def report_transit_at(snapshot: dict) -> datetime | None:
    """Возвращает сохранённый момент среза транзитов в UTC."""
    try:
        instant = datetime.fromisoformat(snapshot["transit_reference"])
    except (KeyError, TypeError, ValueError):
        return None
    return instant.astimezone(UTC) if instant.utcoffset() is not None else None


def report_solar_at(snapshot: dict | None) -> datetime | None:
    """Читает момент соляра вместе со смещением из сохранённой карты."""
    solar = snapshot.get("solar") if isinstance(snapshot, dict) else None
    if not isinstance(solar, dict):
        return None
    try:
        instant = datetime.fromisoformat(solar["local_time"])
    except (KeyError, TypeError, ValueError):
        return None
    return instant if instant.utcoffset() is not None else None


def report_solar_sky(snapshot: dict | None) -> str | None:
    """Возвращает минуту UTC из сохранённого соляра для просмотра неба."""
    moment = report_solar_at(snapshot)
    return sky_event_query(moment) if moment else None


def report_birth_at(snapshot: dict | None, chart_key: str) -> datetime | None:
    """Читает момент рождения из точной сохранённой карты или её центрального снимка."""
    if not isinstance(snapshot, dict) or chart_key not in ("natal", "partner"):
        return None
    chart = snapshot.get(chart_key)
    if not isinstance(chart, dict) or chart.get("mode", snapshot.get("mode")) != EPHEMERIS_MODE:
        return None
    saved = chart.get("birth_utc")
    if not saved:
        comparison = chart.get("birth_time_comparison")
        if isinstance(comparison, dict) and isinstance(samples := comparison.get("samples"), list):
            for sample in samples:
                if isinstance(sample, dict) and sample.get("offset_minutes") == 0:
                    saved = sample.get("local_time")
                    break
    try:
        moment = datetime.fromisoformat(saved)
    except (TypeError, ValueError):
        return None
    return moment if moment.utcoffset() is not None else None


def report_birth_sky(snapshot: dict | None) -> dict[str, str]:
    """Готовит отдельную ссылку на общие положения неба для каждой точной карты рождения."""
    queries = {}
    for key in ("natal", "partner"):
        moment = report_birth_at(snapshot, key)
        if moment and (query := sky_event_query(moment)):
            queries[key] = query
    return queries


def report_solar_evidence(snapshot: dict | None) -> list[tuple[str, str]]:
    """Показывает, какой расчёт дал момент возвращения и тему солнечного дома."""
    if not report_solar_at(snapshot) or not isinstance(snapshot.get("natal"), dict):
        return []
    natal, solar = snapshot["natal"], snapshot["solar"]
    natal_sun = (natal.get("positions") or {}).get("Солнце") or {}
    positions = solar.get("positions") or {}
    sun = positions.get("Солнце") or {}
    before, current = natal_sun.get("longitude"), sun.get("longitude")
    rows = []
    if all(type(value) in {int, float} and 0 <= value < 360 for value in (before, current)):
        natal_label, solar_label = (f"{round(value, 4) % 360:.4f}".replace(".", ",") for value in (before, current))
        difference = angular_separation(before, current) * 3600
        gap = "меньше 1 угловой секунды" if difference < 1 else f"{difference:.1f}″".replace(".", ",")
        rows.append(("Долгота Солнца", f"{natal_label}° при рождении · {solar_label}° в соляре. Разница {gap}."))
    first = (positions.get("Асцендент") or {}).get("sign")
    sign, house = sun.get("sign"), sun.get("house")
    if first in SIGNS and sign in SIGNS and type(house) is int and house == (SIGNS.index(sign) - SIGNS.index(first)) % 12 + 1:
        rows.append((
            "Тема соляра",
            f"От знака «{first}» в первом доме до Солнца в знаке «{sign}» получается {house}-й дом "
            f"по системе целых знаков. Тема года · {SOLAR_HOUSE_FOCUSES[house - 1]}.",
        ))
    return rows


def report_sky_comparison(snapshot: dict | None) -> dict | None:
    """Открывает общие положения на момент расчёта по сохранённым данным отчёта."""
    if not isinstance(snapshot, dict) or not snapshot.get("source") or not snapshot.get("natal"):
        return None
    transit_at = report_transit_at(snapshot)
    moment = transit_at or report_calculation_at(snapshot)
    if moment and (query := sky_event_query(moment)):
        return {"query": query, "is_transit": transit_at is not None}
    return None


def _chart_method(chart: dict, mode: str | None) -> str | None:
    """Объясняет доступную точность для конкретной карты."""
    if mode == DATE_ONLY_MODE:
        method = "По местной дате рождения. В расчёт вошли знаки, устойчивые в течение суток."
        uncertain = chart.get("signs_uncertain")
        if isinstance(uncertain, list) and uncertain:
            method += " Время нужно уточнить для следующих положений: " + ", ".join(uncertain) + "."
        return method
    if mode == EPHEMERIS_MODE:
        method = "По дате и местному времени рождения. Рассчитаны долготы и аспекты."
        if "Асцендент" in chart.get("positions", {}):
            method += " Добавлены асцендент и дома целых знаков."
        return method
    return None


def _timing_facts(snapshot: dict) -> list[tuple[str, str]]:
    """Различает периоды финансового календаря, среза транзитов и соляра."""
    facts = []
    if calendar := snapshot.get("finance_calendar"):
        try:
            start = date.fromisoformat(calendar["start_date"])
            end = date.fromisoformat(calendar["end_date"])
            facts.append(("Финансовый календарь", f"{start:%d.%m.%Y} — {end:%d.%m.%Y} · {calendar['timezone']}"))
        except (KeyError, TypeError, ValueError):
            pass
    if moment := report_transit_at(snapshot):
        facts.append(("Срез транзитов", f"{moment:%d.%m.%Y, %H:%M} UTC"))
    if return_time := report_solar_at(snapshot):
        solar = snapshot["solar"]
        zone = solar.get("timezone") or format_utc_offset(int(return_time.utcoffset().total_seconds()))
        place = f"{solar['city']} · {zone}" if solar.get("city") else zone
        facts.append(("Момент соляра", f"{return_time:%d.%m.%Y, %H:%M:%S} · {place}"))
    return facts


def report_calculation_facts(snapshot: dict | None, *, include_solar_evidence: bool = True) -> list[tuple[str, str]]:
    """Берёт сведения из сохранённой карты без обращения к анкете или генератору."""
    if not isinstance(snapshot, dict):
        return []
    facts = []
    if reference := report_calculation_at(snapshot):
        zone = snapshot["calculation_reference"].get("timezone") or format_utc_offset(int(reference.utcoffset().total_seconds()))
        has_calculation = snapshot.get("natal") or snapshot.get("numerology") or snapshot.get("pair_numerology")
        facts.append(("Дата расчёта" if has_calculation else "Дата подготовки", f"{reference:%d.%m.%Y} · {zone}"))
    if snapshot.get("source") and snapshot.get("natal"):
        facts.append(("Источник положений", f"{snapshot['source']} · тропический зодиак"))
        partner = snapshot.get("partner")
        if method := _chart_method(snapshot["natal"], snapshot.get("mode")):
            facts.append(("Первая анкета" if partner else "Карта рождения", method))
        if partner and (method := _chart_method(partner, partner.get("mode"))):
            facts.append(("Вторая анкета", method))
        facts.extend(_timing_facts(snapshot))
        if include_solar_evidence:
            facts.extend(report_solar_evidence(snapshot))
    if snapshot.get("pair_numerology"):
        facts.append((
            "Нумерология", "Числа рассчитаны по обеим датам рождения. Для личных месяцев учтён календарный период.",
        ))
    elif snapshot.get("numerology"):
        facts.append((
            "Нумерология", "Числа рассчитаны по дате рождения. Для личного месяца учтены календарный год и месяц.",
        ))
    if snapshot.get("text_origin") == "local_materials":
        facts.append(("Пояснения", "Пояснения и упражнения собраны из материалов Astro AI."))
    elif snapshot.get("text_origin") == "external_ai":
        facts.append(("Пояснения", "Внешний ИИ подготовил пояснения по данным отчёта."))
    return facts
