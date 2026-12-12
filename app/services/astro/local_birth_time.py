"""Проверка местных даты и времени по историческим правилам IANA."""

from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.utils.dates import ValidationError


@dataclass(frozen=True, slots=True)
class BirthTimeOption:
    """Смещение и подпись для выбора при повторе местного времени."""

    seconds: int
    label: str


class BirthTimeSelectionError(ValidationError):
    """Возвращает поле для исправления и допустимые смещения, если они известны."""

    def __init__(self, message: str, *, choices: tuple[BirthTimeOption, ...] = (), field: str = "birth_time"):
        """Сохраняет допустимые варианты и поле анкеты."""
        super().__init__(message)
        self.choices = choices
        self.field = field


def load_birth_zone(zone_name: str) -> ZoneInfo:
    """Загружает исторические правила часового пояса города."""
    try:
        return ZoneInfo(zone_name)
    except (ValueError, ZoneInfoNotFoundError) as exc:
        raise ValueError("Часовой пояс места рождения не удалось определить.") from exc


def format_utc_offset(seconds: int) -> str:
    """Форматирует смещение, включая секунды у некоторых исторических зон."""
    hours, remainder = divmod(abs(seconds), 3600)
    minutes, second = divmod(remainder, 60)
    sign = "+" if seconds >= 0 else "−"
    label = f"UTC{sign}{hours:02d}:{minutes:02d}"
    return f"{label}:{second:02d}" if second else label


def birth_day_utc(day: date, zone: ZoneInfo) -> tuple[datetime, datetime]:
    """Возвращает границы местной даты и обнаруживает целиком пропущенный день."""
    start = datetime.combine(day, time(), zone).astimezone(UTC)
    end = datetime.combine(day + timedelta(days=1), time(), zone).astimezone(UTC)
    if end <= start:
        raise BirthTimeSelectionError(
            "Этой местной даты в выбранном городе не было из-за смены часового пояса. Проверь дату рождения.",
            field="birth_date",
        )
    return start, end


def resolve_birth_time(day: date, clock: time, zone: ZoneInfo, offset_seconds: int | None = None) -> datetime:
    """Сверяет оба варианта местного времени обратным переводом из UTC."""
    birth_day_utc(day, zone)
    wall = datetime.combine(day, clock)
    if wall.tzinfo is not None:
        raise BirthTimeSelectionError("Введи часы и минуты по местному времени рождения.")
    candidates: dict[int, datetime] = {}
    for fold in (0, 1):
        utc = wall.replace(tzinfo=zone, fold=fold).astimezone(UTC)
        if utc.astimezone(zone).replace(tzinfo=None) == wall:
            candidates[int((wall - utc.replace(tzinfo=None)).total_seconds())] = utc
    if not candidates:
        raise BirthTimeSelectionError(
            "В этот день часы перевели вперёд, и такого местного времени не было. Проверь часы и минуты."
        )
    if type(offset_seconds) is int and offset_seconds in candidates:
        return candidates[offset_seconds]
    if offset_seconds is None and len(candidates) == 1:
        return next(iter(candidates.values()))

    ordered = sorted(candidates, key=candidates.__getitem__)
    labels = (" · до перевода", " · после перевода") if len(ordered) == 2 else ("",)
    choices = tuple(BirthTimeOption(seconds, format_utc_offset(seconds) + suffix)
                    for seconds, suffix in zip(ordered, labels, strict=True))
    if offset_seconds is not None:
        message = "Выбранное смещение не подходит для этой даты, времени и города. Уточни смещение UTC."
    else:
        message = "Из-за перевода часов это местное время встречалось дважды. Какое смещение было при рождении?"
    raise BirthTimeSelectionError(message, choices=choices)
