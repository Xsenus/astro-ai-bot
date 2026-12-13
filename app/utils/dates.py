"""Русский комментарий: модуль `app/utils/dates.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

import re
from datetime import UTC, date, datetime, time, timedelta
from unicodedata import decimal, normalize
from zoneinfo import ZoneInfo

SUPPORTED_DATE_FORMATS = ("%d.%m.%Y", "%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y", "%d %m %Y")
SUPPORTED_TIME_FORMATS = ("%H:%M", "%H.%M", "%H:%M:%S", "%H:%M:%S.%f", "%H:%M:%S,%f")
MAX_BIRTH_TIME_INPUT_LENGTH = 80
MAX_BIRTH_DETAILS_INPUT_LENGTH = 420
MONTH_NAMES = (
    ("январь", "января", "янв"), ("февраль", "февраля", "фев"),
    ("март", "марта", "мар"), ("апрель", "апреля", "апр"), ("май", "мая"),
    ("июнь", "июня", "июн"), ("июль", "июля", "июл"), ("август", "августа", "авг"),
    ("сентябрь", "сентября", "сен", "сент"), ("октябрь", "октября", "окт"),
    ("ноябрь", "ноября", "ноя"), ("декабрь", "декабря", "дек"),
)
MONTHS = {name: number for number, forms in enumerate(MONTH_NAMES, 1) for name in forms}
_LOCAL_MONTHS = {
    word: number
    for line in (
        "januar februar märz april mai juni juli august september oktober november dezember",
        "janvier février mars avril mai juin juillet août septembre octobre novembre décembre",
        "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre",
    )
    for number, word in enumerate(line.split(), 1)
}
_LOCAL_MONTHS.update({"maerz": 3, "fevrier": 2, "aout": 8, "decembre": 12, "setiembre": 9})
_ENGLISH_MONTHS = {
    form: number
    for number, month in enumerate((
        "january", "february", "march", "april", "may", "june",
        "july", "august", "september", "october", "november", "december",
    ), 1)
    for form in (month, month[:3])
} | {"sept": 9}
DATE_INPUT_HINT = "Например, 10 июля 1992, 10.07.1992 или 1992-07-10."
TIME_INPUT_HINT = "Подойдут «08:45», «0845», «8:45 PM» и «без четверти девять утра»."
BIRTH_TIME_REQUIRED = "Укажи местное время рождения, например «08:45»."
DAY_PARTS = {"утро", "день", "вечер", "ночь", "после обеда", "до обеда", "жнем"}
_DASHES = "‐‑‒–—−-"
_DATE_SEPARATOR = rf"(?:\s*[.,/{_DASHES}]\s*|\s+)"
_CLIPBOARD_MARKS = str.maketrans("", "", "\u200b\u200e\u200f\u202a\u202b\u202c\u202d\u202e\u2060\u2066\u2067\u2068\u2069\ufeff")
_RUSSIAN_PERIODS = {
    "утра": "morning", "утром": "morning", "дня": "day", "днем": "day",
    "вечера": "evening", "вечером": "evening", "ночи": "night", "ночью": "night",
}
_DAY_PART_ONLY = DAY_PARTS | _RUSSIAN_PERIODS.keys()
_PERIOD_LABELS = "|".join(_RUSSIAN_PERIODS)
_CLOCK_PERIOD = rf"(?:{_PERIOD_LABELS}|[ap]\.?\s?m\.?)"
_CLOCK_SHIFT = r"[+−-](?:\d{1,2}:\d{2}(?::\d{2})?|\d{1,4})"
_CLOCK_ZONE = rf"(?:z|(?:utc|gmt)(?:\s*{_CLOCK_SHIFT})?|{_CLOCK_SHIFT})"
_OFFSET_CLOCK = re.compile(
    rf"(\d{{1,2}}[:.,]\d{{2}}(?::\d{{2}}(?:[.,]\d+)?)?)\s*,?\s*({_CLOCK_ZONE})"
)
_RANGE_CLOCK = r"(?:[01]?\d|2[0-3])(?:\s*[:.]\s*[0-5]?\d)?"
_DASH_CLOCK_RANGE = re.compile(
    rf"(?:с\s+)?{_RANGE_CLOCK}\s*[{_DASHES}]\s*{_RANGE_CLOCK}(?:\s*{_CLOCK_PERIOD})?",
)
_EXPLICIT_HOURS = {
    "morning": range(0, 12), "day": range(12, 18),
    "evening": range(18, 24), "night": (0, 22, 23),
}
_ORDINAL_HOURS = {
    name: hour for hour, name in enumerate((
        "первого", "второго", "третьего", "четвертого", "пятого", "шестого",
        "седьмого", "восьмого", "девятого", "десятого", "одиннадцатого", "двенадцатого",
    ), 1)
}
_CLOCK_NUMBERS = {
    **{word: number for number, word in enumerate((
        "ноль", "один", "два", "три", "четыре", "пять", "шесть", "семь", "восемь", "девять",
        "десять", "одиннадцать", "двенадцать", "тринадцать", "четырнадцать", "пятнадцать",
        "шестнадцать", "семнадцать", "восемнадцать", "девятнадцать",
    ))},
    **{word: number for number, word in enumerate((
        "нуля", "одной", "двух", "трех", "четырех", "пяти", "шести", "семи", "восьми", "девяти",
        "десяти", "одиннадцати", "двенадцати", "тринадцати", "четырнадцати", "пятнадцати",
        "шестнадцати", "семнадцати", "восемнадцати", "девятнадцати",
    ))},
    "одна": 1, "одного": 1, "две": 2, "нуль": 0,
}
_CLOCK_TENS = {
    "двадцать": 20, "двадцати": 20, "тридцать": 30, "тридцати": 30,
    "сорок": 40, "сорока": 40, "пятьдесят": 50, "пятидесяти": 50,
}
_HOUR_WORD = r"ч(?:ас(?:а|ов)?)?\.?"
_MINUTE_WORD = r"м(?:ин(?:ута|уты|ут)?)?\.?"
_BIRTH_FIELD_LABELS = {
    "дата рождения": "birth_date", "рождение": "birth_date", "д. р.": "birth_date", "д.р.": "birth_date",
    "date of birth": "birth_date", "dob": "birth_date",
    "время рождения": "birth_time", "местное время": "birth_time", "время": "birth_time",
    "birth time": "birth_time", "time of birth": "birth_time",
    "город рождения": "birth_city", "место рождения": "birth_city", "город": "birth_city",
    "birth city": "birth_city", "birthplace": "birth_city",
}
_BIRTH_LABEL = "|".join(re.escape(label).replace(r"\ ", r"\s+") for label in _BIRTH_FIELD_LABELS)
_BIRTH_LABEL_END = rf"\s*[:{_DASHES}]\s*"
_LABELED_BIRTH_VALUE = re.compile(rf"({_BIRTH_LABEL}){_BIRTH_LABEL_END}(.*)", re.I)
_LABELED_BIRTH_SEPARATOR = re.compile(rf"[;|\r\n]+|·(?=\s*(?:{_BIRTH_LABEL}){_BIRTH_LABEL_END})", re.I)
_BIRTH_DETAIL_SEPARATOR = re.compile(r"[,;|·\r\n]+")
_ISO_BIRTH_DATETIME = re.compile(r"(\d{4}-\d{2}-\d{2})t(\d{2}:\d{2}.*)")
_BIRTH_DATETIME = re.compile(
    r"(.+?)[ ,;|·]+(?:(?:в|at)\s+)?((?:время\b|time of birth\b|birth time\b|не знаю\b|неизвестно\b|"
    r"без\s+|пол[а-я]+\b|четверть\s+|\d{1,2}\s*[:h]\s*\d{2}(?!\d)).*)",
)
_APPROXIMATE_TIME = re.compile(
    r"^(?:примерно\b|около\b|приблизительно\b|где[‐‑–-]то\b|районе\b|[~≈]|с\s+.+\s+до\s+)",
)


def normalize_birth_input(value: str) -> str:
    """Приводит цифры и пробелы к обычной записи, удаляет невидимые метки копирования."""
    value = normalize("NFKC", value or "").translate(_CLIPBOARD_MARKS)
    value = "".join(str(decimal(char)) if char.isdecimal() else char for char in value)
    return " ".join(value.casefold().split())


class ValidationError(ValueError):
    """Русский комментарий: класс `ValidationError` в `app/utils/dates.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    pass


class BirthInputError(ValidationError):
    """Сообщение об ошибке даты или времени с именем поля формы."""

    field: str

    def __init__(self, message: str, *, field: str | None = None, suggestions: tuple[str, ...] = ()):
        """Позволяет указать поле второй анкеты на витрине."""
        super().__init__(message)
        self.suggestions = suggestions
        if field is not None:
            self.field = field


class DateParseError(BirthInputError):
    """Русский комментарий: класс `DateParseError` в `app/utils/dates.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    field = "birth_date"


class TimeParseError(BirthInputError):
    """Русский комментарий: класс `TimeParseError` в `app/utils/dates.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    field = "birth_time"


def split_birth_datetime(value: str) -> tuple[str, str | None]:
    """Отделяет часы, вставленные вместе с датой, перед проверкой каждого поля."""
    cleaned = normalize_birth_input(value)
    if iso := _ISO_BIRTH_DATETIME.fullmatch(cleaned):
        clock = iso[2]
        if (qualified := _OFFSET_CLOCK.fullmatch(clock)) and qualified[2].startswith(("-", "−")):
            # В записи с T после часов стоит смещение. Самостоятельное «08:30-09:00» может быть интервалом.
            clock = f"{qualified[1]} UTC{qualified[2]}"
        return iso[1], clock
    found = _BIRTH_DATETIME.fullmatch(cleaned)
    if found:
        return found[1].rstrip(" ,;|·"), found[2]
    if len(cleaned) > 2 * MAX_BIRTH_TIME_INPUT_LENGTH or _possible_birth_date(cleaned):
        return value, None
    for separator in re.finditer(r"[ ,;|·]+", cleaned):
        day, clock = cleaned[:separator.start()], cleaned[separator.end():]
        if not clock or len(clock) > MAX_BIRTH_TIME_INPUT_LENGTH or not _possible_birth_date(day):
            continue
        explicit_clock = clock.startswith(("в ", "at ")) or bool(separator.group().strip())
        if explicit_clock or not re.fullmatch(r"\d{1,2}", clock):
            try:
                parse_birth_time(clock)
            except TimeParseError as exc:
                local = re.sub(r"^(?:в|at)\s+", "", clock).replace("ё", "е").rstrip(" .!?,")
                if not (exc.suggestions or _APPROXIMATE_TIME.match(local) or _DASH_CLOCK_RANGE.fullmatch(local)
                        or local in _DAY_PART_ONLY
                        or re.match(r"\d{1,2}\s*[:.,hч]\s*\d", local)):
                    continue
            return day, clock
    return value, None


def _possible_birth_date(value: str) -> bool:
    """Подтверждает дату или наличие допустимых вариантов для уточнения."""
    try:
        parse_birth_date(value)
    except DateParseError as exc:
        return bool(exc.suggestions)
    return True


def _merge_birth_times(first: str, second: str) -> str | None:
    """Сверяет два значения и сохраняет запись с явно указанным смещением."""
    if normalize_birth_input(first) == normalize_birth_input(second):
        return first
    try:
        first_clock, first_offset = parse_birth_time_with_offset(first)
        second_clock, second_offset = parse_birth_time_with_offset(second)
    except TimeParseError:
        return None
    if first_clock != second_clock or (None not in (first_offset, second_offset) and first_offset != second_offset):
        return None
    return second if first_offset is None and second_offset is not None else first


def _labeled_birth_details(value: str) -> tuple[str, str | None, str | None] | None:
    """Разносит подписанные строки в любом порядке и обнаруживает повторы."""
    fields: dict[str, str] = {}
    for part in _LABELED_BIRTH_SEPARATOR.split(value):
        if not part.strip():
            continue
        match = _LABELED_BIRTH_VALUE.fullmatch(part.strip())
        if not match:
            return None
        label = normalize_birth_input(match[1])
        field = _BIRTH_FIELD_LABELS[label]
        detail = match[2].strip()
        if field in fields and normalize_birth_input(fields[field]) != normalize_birth_input(detail):
            raise DateParseError(f"В поле даты два значения с подписью «{label}». Оставь одно.")
        fields.setdefault(field, detail)
    if "birth_date" not in fields:
        return None
    day, embedded_time = split_birth_datetime(fields["birth_date"])
    clock = fields.get("birth_time")
    if embedded_time and clock:
        clock = _merge_birth_times(clock, embedded_time)
        if clock is None:
            raise DateParseError("В поле даты указано два разных времени рождения. Оставь одно.")
    return day, clock or embedded_time, fields.get("birth_city")


def split_birth_details(value: str) -> tuple[str, str | None, str | None]:
    """Читает дату с местом и, если указано, время из одной строки."""
    value = normalize("NFKC", value or "").translate(_CLIPBOARD_MARKS).strip()
    if labeled := _labeled_birth_details(value):
        return labeled
    for separator in _BIRTH_DETAIL_SEPARATOR.finditer(value):
        if separator.start() > 2 * MAX_BIRTH_TIME_INPUT_LENGTH:
            break
        date_time = value[:separator.start()].strip()
        city = value[separator.end():].strip()
        city = re.sub(r"^(?:(?:город|место) рождения|birth city|birthplace)\s*:\s*", "", city, flags=re.I)
        if not 2 <= len(city) <= 255 or not any(char.isalpha() for char in city):
            continue
        first_part = _BIRTH_DETAIL_SEPARATOR.split(city, maxsplit=1)[0]
        normalized_city = normalize_birth_input(first_part).replace("ё", "е").strip(". ")
        if (re.match(r"\d+\s*[,;]", city) or normalized_city in _DAY_PART_ONLY
                or re.fullmatch(rf"{_CLOCK_PERIOD}|{_CLOCK_ZONE}", normalized_city)):
            continue
        day, clock = split_birth_datetime(date_time)
        if not _possible_birth_date(day):
            continue
        if clock is None and (not normalized_city[:1].isalpha() or split_birth_datetime(f"{day}, {first_part}")[1] is not None):
            continue
        return day, clock, city
    day, clock = split_birth_datetime(value)
    return day, clock, None


def split_birth_form_fields(
    birth_date: str, birth_time: str, birth_city: str, *, use_unknown_time: bool = False,
) -> tuple[str, str, str]:
    """Разносит вставленные данные по полям и просит уточнить противоречия."""
    day, pasted_time, pasted_city = split_birth_details(birth_date)
    city = normalize_birth_input(birth_city).replace("ё", "е")
    if pasted_city and city and normalize_birth_input(pasted_city).replace("ё", "е") != city:
        raise BirthInputError("В строке с датой и в поле места указаны разные города. Оставь место в одном поле.",
                              field="birth_city")
    birth_city = birth_city if city else (pasted_city or "")
    if use_unknown_time:
        return day, "не знаю", birth_city
    if pasted_time is None:
        return day, birth_time, birth_city
    if not normalize_birth_input(birth_time):
        return day, pasted_time, birth_city
    if merged := _merge_birth_times(birth_time, pasted_time):
        return day, merged, birth_city
    raise TimeParseError("В строке с датой и в поле времени указаны разные значения. Оставь время в одном месте.")


def utc_now() -> datetime:
    """Русский комментарий: функция `utc_now` в `app/utils/dates.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    return datetime.now(UTC)


def to_timezone(value: datetime, timezone: str = "Europe/Amsterdam") -> datetime:
    """Русский комментарий: функция `to_timezone` в `app/utils/dates.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    return value.astimezone(ZoneInfo(timezone))


def age_on(birth: date, day: date) -> int:
    """Возвращает возраст в полных годах на указанную дату."""
    return day.year - birth.year - ((day.month, day.day) < (birth.month, birth.day))


def parse_practice_date(value: str, today: date) -> date:
    """Читает календарную дату старта, включая будущие и относительные дни."""
    cleaned = normalize_birth_input(value)
    if cleaned in {"сегодня", "завтра"}:
        return today + timedelta(days=int(cleaned == "завтра"))
    words = re.fullmatch(r"(\d{1,2}) ([а-яё]+)\.? (\d{4})", cleaned)
    if words and words[2] in MONTHS:
        cleaned = f"{words[1]}.{MONTHS[words[2]]}.{words[3]}"
    elif numeric := re.fullmatch(rf"(\d{{1,2}}){_DATE_SEPARATOR}(\d{{1,2}}){_DATE_SEPARATOR}(\d{{4}})", cleaned):
        cleaned = ".".join(numeric.groups())
    elif numeric := re.fullmatch(rf"(\d{{4}}){_DATE_SEPARATOR}(\d{{1,2}}){_DATE_SEPARATOR}(\d{{1,2}})", cleaned):
        cleaned = "-".join(numeric.groups())
    elif re.fullmatch(r"\d{8}", cleaned):
        cleaned = f"{cleaned[:2]}.{cleaned[2:4]}.{cleaned[4:]}"
    if re.fullmatch(r"\d{1,2}\.\d{1,2}\.\d{4}|\d{4}-\d{1,2}-\d{1,2}", cleaned):
        try:
            return datetime.strptime(cleaned, "%d.%m.%Y" if "." in cleaned else "%Y-%m-%d").date()
        except ValueError:
            pass
    raise ValueError("Проверь дату. Подойдёт «15.12.2026», «2026-12-15», «15 декабря 2026» или «завтра».")


def _numeric_birth_date(first: str, second: str, year: str, today: date, *, slash_order: bool) -> date:
    """Проверяет возможные даты и предлагает точный выбор при неоднозначной записи."""
    day, month = int(first), int(second)
    pairs = [(day, month)]
    if slash_order and day != month:
        pairs.append((month, day))
    years = range(1900 + int(year), today.year + 1, 100) if len(year) == 2 else (int(year),)
    calendar_dates = []
    for day, month in pairs:
        for full_year in years:
            try:
                calendar_dates.append(date(full_year, month, day))
            except ValueError:
                continue
    if not calendar_dates:
        raise DateParseError(f"Проверь день, месяц и год. {DATE_INPUT_HINT}")
    dates = list(dict.fromkeys(day for day in calendar_dates if date(1900, 1, 1) <= day <= today))
    if not dates:
        if calendar_dates[0].year < 1900:
            raise DateParseError("Укажите год рождения начиная с 1900.")
        raise DateParseError("Дата рождения не может быть в будущем.")
    if len(dates) > 1:
        if len({(day.day, day.month) for day in dates}) > 1:
            message = "В записи через / день и месяц могут стоять в разном порядке. Выбери дату в формате день.месяц.год."
        else:
            choices = " или ".join(str(day.year) for day in dates)
            message = f"Уточни полный год рождения. Это {choices}?"
        raise DateParseError(message, suggestions=tuple(day.strftime("%d.%m.%Y") for day in dates))
    return dates[0]


def parse_birth_date(value: str) -> date:
    """Русский комментарий: функция `parse_birth_date` в `app/utils/dates.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    cleaned = normalize_birth_input(value).rstrip(" .!?")
    east = re.fullmatch(r"(\d{4})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*日?", cleaned)
    local = re.fullmatch(r"(\d{1,2})(?:er|\.)?\s+(?:de )?([a-zéûä]+)\s+(?:de )?(\d{4})", cleaned)
    if east:
        cleaned = f"{east[3]}.{east[2]}.{east[1]}"
    elif local and local[2] in _LOCAL_MONTHS:
        cleaned = f"{local[1]}.{_LOCAL_MONTHS[local[2]]}.{local[3]}"
    today = date.today()
    cleaned = re.sub(
        rf"^(?:(?:дата рождения|д\.\s*р\.?|date of birth|dob)(?:\s*[:{_DASHES}]\s*|\s+)|родил(?:ся|ась)\s+)",
        "", cleaned,
    )
    cleaned = re.sub(r"\s*,?\s*(?:г\.?\s*р\.?|года рождения|г(?:од[ау]?)?\.?)$", "", cleaned).strip()
    words = re.fullmatch(rf"(\d{{1,2}}){_DATE_SEPARATOR}?([а-яёa-z]+){_DATE_SEPARATOR}?(\d{{4}}|\d{{2}})", cleaned)
    ordinal_first = re.fullmatch(r"(\d{1,2})(?:st|nd|rd|th) ([a-z]+)\.?,? (\d{4}|\d{2})", cleaned)
    english_first = re.fullmatch(r"([a-z]+)\.? (\d{1,2})(?:st|nd|rd|th)?,? (\d{4}|\d{2})", cleaned)
    if words and (month := MONTHS.get(words[2]) or _ENGLISH_MONTHS.get(words[2])):
        cleaned = f"{words[1]}.{month}.{words[3]}"
    elif ordinal_first and ordinal_first[2] in _ENGLISH_MONTHS:
        cleaned = f"{ordinal_first[1]}.{_ENGLISH_MONTHS[ordinal_first[2]]}.{ordinal_first[3]}"
    elif english_first and english_first[1] in _ENGLISH_MONTHS:
        cleaned = f"{english_first[2]}.{_ENGLISH_MONTHS[english_first[1]]}.{english_first[3]}"
    elif re.fullmatch(r"\d{6}", cleaned):
        cleaned = f"{cleaned[:2]}.{cleaned[2:4]}.{cleaned[4:]}"
    slash = re.fullmatch(r"(\d{1,2})\s*/\s*(\d{1,2})\s*/\s*(\d{4}|\d{2})", cleaned)
    numeric = slash or re.fullmatch(rf"(\d{{1,2}}){_DATE_SEPARATOR}(\d{{1,2}}){_DATE_SEPARATOR}(\d{{4}}|\d{{2}})", cleaned)
    if numeric:
        return _numeric_birth_date(*numeric.groups(), today, slash_order=slash is not None)
    elif year_first := re.fullmatch(rf"(\d{{4}}){_DATE_SEPARATOR}(\d{{1,2}}){_DATE_SEPARATOR}(\d{{1,2}})", cleaned):
        cleaned = "-".join(year_first.groups())
    candidates = [cleaned]
    if re.fullmatch(r"\d{8}", cleaned):
        candidates = [f"{cleaned[:2]}.{cleaned[2:4]}.{cleaned[4:]}"]
        if "1900" <= cleaned[:4] <= str(today.year):
            candidates.append(f"{cleaned[:4]}-{cleaned[4:6]}-{cleaned[6:]}")
    for candidate in candidates:
        for fmt in SUPPORTED_DATE_FORMATS:
            try:
                parsed = datetime.strptime(candidate, fmt).date()
            except ValueError:
                continue
            if parsed < date(1900, 1, 1):
                if len(candidates) > 1 and candidate == candidates[0]:
                    break
                raise DateParseError("Укажите год рождения начиная с 1900.")
            if parsed > today:
                raise DateParseError("Дата рождения не может быть в будущем.")
            return parsed
    raise DateParseError(f"Проверь день, месяц и год. {DATE_INPUT_HINT}")


def _hour_with_period(hour: int, minute: int, period: str, *, confirm_noon: bool = True) -> int | None:
    """Уточняет час по указанию части суток или по AM/PM."""
    period = period.replace(".", "").replace(" ", "")
    if period in {"am", "pm"}:
        return hour % 12 + (12 if period == "pm" else 0) if 1 <= hour <= 12 else None
    label = _RUSSIAN_PERIODS[period]
    if label == "morning" and hour == 12 and confirm_noon:
        midnight, noon = f"00:{minute:02d}", f"12:{minute:02d}"
        raise TimeParseError(
            f"Уточни местное время. Это {midnight} или {noon}?", suggestions=(midnight, noon),
        )
    if hour == 0 or hour > 12:
        return hour if hour in _EXPLICIT_HOURS[label] else None
    if label == "night":
        if 6 <= hour <= 9:
            morning, evening = f"{hour:02d}:{minute:02d}", f"{hour + 12:02d}:{minute:02d}"
            raise TimeParseError(
                f"Уточни местное время. Это {morning} или {evening}?", suggestions=(morning, evening),
            )
        return hour + 12 if 10 <= hour <= 11 else hour % 12
    return hour % 12 + (12 if label in {"day", "evening"} else 0)


def _clock_number(value: str, *, leading_zero: bool = False) -> int | None:
    """Читает одно число часов или минут, записанное цифрами или словами."""
    if value.isdecimal():
        return int(value) if len(value) <= 2 else None
    if value in _CLOCK_NUMBERS:
        return _CLOCK_NUMBERS[value]
    tens, _, unit = value.partition(" ")
    if leading_zero and tens == "ноль" and unit in _CLOCK_NUMBERS and _CLOCK_NUMBERS[unit] < 10:
        return _CLOCK_NUMBERS[unit]
    if tens in _CLOCK_TENS:
        one = _CLOCK_NUMBERS.get(unit, -1) if unit else 0
        if 0 <= one < 10:
            return _CLOCK_TENS[tens] + one
    return None


def _spoken_clock_time(hour: int, minute: int, period: str | None, *, ambiguous: bool) -> time:
    """Возвращает точное время или предлагает два значения разговорной записи."""
    if 0 <= hour < 24 and 0 <= minute < 60:
        if period:
            if ambiguous:
                resolved = _hour_with_period(hour or 12, minute, period, confirm_noon=hour == 12)
            else:
                resolved = hour if hour in _EXPLICIT_HOURS[_RUSSIAN_PERIODS[period]] else None
            if resolved is not None:
                return time(resolved, minute)
        elif ambiguous:
            base = hour % 12
            raise TimeParseError(
                "Добавь часть суток или выбери местное время.",
                suggestions=(f"{base:02d}:{minute:02d}", f"{base + 12:02d}:{minute:02d}"),
            )
        else:
            return time(hour, minute)
    raise TimeParseError(f"Проверь время. {TIME_INPUT_HINT}")


def _spoken_clock_parts(value: str) -> tuple[int, int] | None:
    """Читает часы и минуты из фразы вроде «восемь часов сорок пять минут»."""
    explicit_hour = re.fullmatch(rf"(.+?)\s+{_HOUR_WORD}(?:\s+(.+))?", value)
    if explicit_hour:
        hour = _clock_number(explicit_hour[1])
        minute_text = explicit_hour[2] or "0"
        minute = _clock_number(re.sub(rf"\s+{_MINUTE_WORD}$", "", minute_text), leading_zero=True)
        return (hour, minute) if hour is not None and minute is not None else None
    if value == "час":
        return 1, 0
    without_minutes = re.sub(rf"\s+{_MINUTE_WORD}$", "", value)
    if (hour := _clock_number(without_minutes)) is not None:
        return (hour, 0) if without_minutes == value else None
    words = without_minutes.split()
    for width in (1, 2):
        hour = _clock_number(" ".join(words[:width]))
        minute = _clock_number(" ".join(words[width:]), leading_zero=True)
        if hour is not None and hour < 24 and minute is not None and minute < 60:
            return hour, minute
    return None


def _relative_clock_time(value: str, period: str | None) -> time | None:
    """Разбирает половину, четверть и заданное число минут до следующего часа."""
    after = re.fullmatch(rf"(пол\s*[{_DASHES}]?\s*|половин[ае]\s+|четверть\s+)([а-я]+)", value)
    if after and after[2] in _ORDINAL_HOURS:
        minute = 15 if after[1].startswith("четверть") else 30
        return _spoken_clock_time(_ORDINAL_HOURS[after[2]] - 1, minute, period, ambiguous=True)
    elapsed = re.fullmatch(rf"(.+?)\s+{_MINUTE_WORD}\s+([а-я]+)", value)
    if elapsed and elapsed[2] in _ORDINAL_HOURS and (minute := _clock_number(elapsed[1])) is not None:
        if 0 < minute < 60:
            return _spoken_clock_time(_ORDINAL_HOURS[elapsed[2]] - 1, minute, period, ambiguous=True)
    if not value.startswith("без "):
        return None
    words = value.removeprefix("без ").split()
    for width in (1, 2):
        offset = " ".join(words[:width])
        before = 15 if offset == "четверти" else _clock_number(offset)
        target = " ".join(words[width:])
        target = re.sub(rf"^{_MINUTE_WORD}\s+", "", target)
        target = re.sub(rf"\s+{_HOUR_WORD}$", "", target)
        hour = 1 if target == "час" else _clock_number(target)
        if before is not None and 0 < before < 60 and hour is not None and 0 <= hour < 24:
            ambiguous = 1 <= hour <= 12
            previous = (hour - 1) % (12 if ambiguous else 24)
            return _spoken_clock_time(previous, 60 - before, period, ambiguous=ambiguous)
    return None


def _clean_birth_clock(value: str) -> str:
    """Убирает подпись поля и завершающую пунктуацию перед разбором часов."""
    cleaned = normalize_birth_input(value).replace("ё", "е")
    clock = re.fullmatch(r"(午前|午後|上午|下午)?\s*(\d{1,2})\s*[時时点點]\s*(?:(\d{1,2})\s*分?|半)?", cleaned)
    if clock:
        minute = 30 if cleaned.endswith("半") else int(clock[3] or 0)
        period = {"午前": " am", "上午": " am", "午後": " pm", "下午": " pm"}.get(clock[1], "")
        cleaned = f"{clock[2]}:{minute:02}{period}"
    cleaned = re.sub(r"^(\d{1,2})\s*h\s*(\d{2})$", r"\1:\2", cleaned).removesuffix(" uhr")
    cleaned = re.sub(
        rf"^(?:(?:время(?: рождения)?|time of birth|birth time)\s*[:{_DASHES}]\s*|(?:родил(?:ся|ась) )?в\s+|at\s+)",
        "", cleaned,
    )
    if len(cleaned) > MAX_BIRTH_TIME_INPUT_LENGTH:
        raise TimeParseError(f"Впиши только время рождения. {TIME_INPUT_HINT}")
    cleaned = cleaned.rstrip(".!?,").rstrip() or cleaned
    return re.sub(rf",\s*(?=(?:{_CLOCK_PERIOD}|{_CLOCK_ZONE})$)", " ", cleaned)


def parse_birth_time_with_offset(value: str) -> tuple[time | None, int | None]:
    """Читает местное время и явное смещение для последующей сверки с городом."""
    cleaned = _clean_birth_clock(value)
    qualified = _OFFSET_CLOCK.fullmatch(cleaned)
    if qualified is None or _DASH_CLOCK_RANGE.fullmatch(cleaned):
        return parse_birth_time(value), None
    clock = parse_birth_time(qualified[1])
    offset = qualified[2].removeprefix("utc").removeprefix("gmt").strip().replace("−", "-")
    if offset in ("", "z"):
        return clock, 0
    digits = offset[1:]
    if ":" in digits:
        hours, minutes, *seconds = map(int, digits.split(":"))
        sec = seconds[0] if seconds else 0
    elif len(digits) > 2:
        hours, minutes, sec = int(digits[:-2]), int(digits[-2:]), 0
    else:
        hours, minutes, sec = int(digits), 0, 0
    if hours > 23 or minutes > 59 or sec > 59:
        raise TimeParseError("Проверь смещение UTC. Подойдёт запись «08:45 UTC+03:00».")
    total = hours * 3600 + minutes * 60 + sec
    if total == 0 and offset.startswith("-"):
        raise TimeParseError("Смещение «−00:00» означает, что местное смещение неизвестно. Укажи местное время и город.")
    return clock, -total if offset.startswith("-") else total


def parse_birth_time(value: str) -> time | None:
    """Русский комментарий: разбирает часы и минуты без смещения, если город для проверки не указан."""
    cleaned = _clean_birth_clock(value)
    if cleaned in {"не знаю", "не знаю время", "не знаю время рождения", "неизвестно", "не помню",
                   "unknown", "time unknown", "i don't know", "i don’t know", "unbekannt", "weiß nicht",
                   "inconnue", "inconnu", "je ne sais pas", "no sé", "no se", "desconocida",
                   "不详", "未知", "不知道", "时间不详", "不明", "わからない", "時刻不明",
                   "не знаю точного времени", "время неизвестно", "время рождения неизвестно", "нет", "-", ""}:
        return None
    if cleaned in _DAY_PART_ONLY:
        raise TimeParseError("Указан период суток. Впиши точные часы и минуты местного времени, если они известны.")
    if _DASH_CLOCK_RANGE.fullmatch(cleaned):
        raise TimeParseError("Похоже на интервал времени. Если знаешь точное время, впиши часы и минуты через двоеточие.")
    if _OFFSET_CLOCK.fullmatch(cleaned):
        raise TimeParseError("Укажи местное время рождения, например «08:45». Часовой пояс определяется по месту рождения.")
    if _APPROXIMATE_TIME.match(cleaned):
        raise TimeParseError("Указано приблизительное время. Впиши точные часы и минуты, если они известны.")
    cleaned = re.sub(r"^(\d{1,2})\s*h\s*(\d{2})(?=\s|$)", r"\1:\2", cleaned)
    for fmt in SUPPORTED_TIME_FORMATS:
        try:
            return datetime.strptime(cleaned, fmt).time().replace(second=0, microsecond=0)
        except ValueError:
            continue
    if cleaned in {"полдень", "полночь"}:
        return time(12 if cleaned == "полдень" else 0)
    cleaned = re.sub(r"^(\d{1,2})(\d{2})(?=\s|[apа-я]|$)", r"\1:\2", cleaned)
    match = re.fullmatch(
        rf"(\d{{1,2}})(?:(?:\s*[:.,{_DASHES}]\s*|\s+)(\d{{1,2}})|\s*ч(?:ас(?:а|ов)?)?\.?\s*(\d{{1,2}})?)?"
        rf"(\s*м(?:ин(?:ута|уты|ут)?)?\.?)?\s*({_CLOCK_PERIOD})?", cleaned,
    )
    if match and (not match[4] or match[2] is not None or match[3] is not None):
        hour, minute = int(match[1]), int(match[2] or match[3] or 0)
        if hour < 24 and minute < 60:
            resolved = _hour_with_period(hour, minute, match[5]) if match[5] else hour
            if resolved is not None:
                return time(resolved, minute)
    spoken = re.fullmatch(rf"(.+?)\s+({_PERIOD_LABELS})\.?", cleaned)
    phrase, period = spoken.groups() if spoken else (cleaned, None)
    if relative := _relative_clock_time(phrase, period):
        return relative
    if re.search(r"[а-я]", cleaned) and (parts := _spoken_clock_parts(phrase)):
        hour, minute = parts
        return _spoken_clock_time(hour, minute, period, ambiguous=1 <= hour <= 12)
    raise TimeParseError(f"Проверь время. {TIME_INPUT_HINT}")


def validate_name(value: str) -> str:
    """Русский комментарий: функция `validate_name` в `app/utils/dates.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    cleaned = (value or "").strip()
    if len(cleaned) < 2:
        raise ValidationError("Пожалуйста, напиши имя полностью — минимум 2 символа.")
    if len(cleaned) > 255:
        cleaned = cleaned[:255]
    return cleaned


def validate_city(value: str) -> str:
    """Русский комментарий: функция `validate_city` в `app/utils/dates.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    cleaned = (value or "").strip()
    if len(cleaned) < 2:
        raise ValidationError("Пожалуйста, укажи город рождения текстом.")
    if len(cleaned) > 255:
        cleaned = cleaned[:255]
    return cleaned


def format_date_ru(value: date | datetime | None) -> str:
    """Русский комментарий: функция `format_date_ru` в `app/utils/dates.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    if value is None:
        return "—"
    return value.strftime("%d.%m.%Y")


def format_time_ru(value: time | datetime | None) -> str:
    """Русский комментарий: функция `format_time_ru` в `app/utils/dates.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    if value is None:
        return "—"
    return value.strftime("%H:%M")
