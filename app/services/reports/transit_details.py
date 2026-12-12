"""Читает сохранённый момент аспекта для PDF и личных календарей."""

from datetime import datetime

from app.services.astro.chart import longitude_aspect
from app.services.astro.local_birth_time import format_utc_offset
from app.services.astro.sky import sky_aspect_comparison_query, sky_event_query


def transit_details(event: dict | None, *, birth_at: datetime | None = None) -> dict | None:
    """Показывает время только при наличии сохранённого момента со смещением UTC."""
    if not isinstance(event, dict) or not isinstance(event.get("local_time"), str):
        return None
    try:
        moment = datetime.fromisoformat(event["local_time"])
    except ValueError:
        return None
    offset = moment.utcoffset()
    if offset is None or event.get("local_date") != moment.date().isoformat():
        return None
    aspect = event.get("aspect", event.get("type"))
    degrees = event.get("degrees", event.get("target_degrees"))
    transit, natal = event.get("transit"), event.get("natal")
    if not all(isinstance(value, str) and value for value in (transit, natal, aspect)) or type(degrees) is not int:
        return None
    details = {
        "local_time": event["local_time"], "clock": moment.strftime("%H:%M"),
        "offset": format_utc_offset(int(offset.total_seconds())),
        "label": f"{transit} · {aspect} {degrees}° к натальной точке «{natal}»",
        "sky_query": sky_event_query(moment),
    }
    if trace := _longitude_note(event.get("longitudes"), aspect, degrees):
        details["longitude_note"] = trace
        if birth_at and (query := sky_aspect_comparison_query(birth_at, moment, natal=natal, transit=transit)):
            details["comparison_query"] = query
    return details


def _longitude_note(pair: object, aspect: str, degrees: int) -> str | None:
    """Подписывает две сохранённые долготы, согласующиеся с заявленным углом."""
    if not isinstance(pair, dict):
        return None
    transit, natal = pair.get("transit"), pair.get("natal")
    if not all(type(value) in {int, float} and 0 <= value < 360 for value in (transit, natal)):
        return None
    match = longitude_aspect(transit, natal)
    if not match or match["type"] != aspect or match["target_degrees"] != degrees or match["orb"] > .01:
        return None
    transit_label, natal_label = (f"{round(value, 2) % 360:.2f}".replace(".", ",") for value in (transit, natal))
    return f"Долготы · {transit_label}° в момент аспекта, {natal_label}° при рождении."
