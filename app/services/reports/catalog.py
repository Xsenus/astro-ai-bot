"""Назначение и содержание отчётов для витрины, Telegram и админки."""

from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from functools import lru_cache
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

from app.config import settings
from app.models.birth_profile import BirthProfile
from app.services.ai.decision import AIExecutionContext, AIExecutionDecisionService
from app.services.astro.ephemeris import birth_profile_context, natal_ephemeris, validate_birth_chart
from app.services.astro.local_birth_time import BirthTimeSelectionError
from app.services.astro.solar_options import SOLAR_PRODUCTS, SolarSelection, resolve_solar_options
from app.services.astro.transit_calendar import build_finance_calendar
from app.services.reports.career import CAREER_PRODUCT, CAREER_TITLE
from app.services.reports.finance_focus import FINANCE_PRODUCT, finance_trial_event
from app.services.reports.snapshot import report_snapshot
from app.services.reports.themes import COVER_THEMES
from app.services.reports.transit_details import transit_details
from app.utils.dates import age_on

PAIR_PRODUCT = "relationship_report"
_DEMO_BIRTH = {
    "birth_date": date(2000, 1, 5), "birth_city": "Новосибирск", "timezone": "Asia/Novosibirsk",
    "latitude": 55.02259, "longitude": 82.93175,
}


def validate_partner_input(product_code: str, partner: BirthProfile | None) -> None:
    """Разрешает вторую анкету только в расчётном отчёте об отношениях."""
    if partner is None:
        return
    if product_code != PAIR_PRODUCT or not settings.astro_ephemeris_enabled:
        raise ValueError("Сравнение двух анкет доступно в отчёте «Отношения».")
    if not partner.birth_city or not partner.timezone:
        raise ValueError("Уточни место рождения во второй анкете перед заказом.")
    validate_birth_chart(birth_profile_context(partner))


@lru_cache(maxsize=1)
def _birth_time_example() -> tuple[str, ...]:
    """Сравнивает три расчёта на одной демонстрационной анкете без сохранения данных."""
    profile = _DEMO_BIRTH
    morning = natal_ephemeris({**profile, "birth_time": time(6)})["chart"]
    evening = natal_ephemeris({**profile, "birth_time": time(20)})["chart"]
    date_only = natal_ephemeris(profile)["chart"]
    if not all((morning.get("moon_sign"), evening.get("moon_sign"), date_only.get("sun_sign"))):
        return ()
    if morning["moon_sign"] == evening["moon_sign"] or "Луна" not in date_only.get("signs_uncertain", ()):
        return ()
    return (
        f"Для примера возьмём Новосибирск и дату {profile['birth_date']:%d.%m.%Y}. "
        f"Если время рождения 06:00, Луна в знаке «{morning['moon_sign']}». "
        f"В 20:00 Луна уже в знаке «{evening['moon_sign']}». "
        f"Если время неизвестно, отчёт покажет устойчивый знак Солнца «{date_only['sun_sign']}». "
        "Знак Луны потребует уточнения, а асцендент и дома останутся без расчёта.",
    )


@dataclass(frozen=True, slots=True)
class FinanceMethodExample:
    """Связывает упражнение из демо-отчёта с моментом на карте неба."""

    text: str
    moment: datetime
    sky_query: str
    comparison_query: str


def finance_method_example() -> FinanceMethodExample | None:
    """Показывает расчётный пример только при включённых эфемеридах."""
    return _finance_method_example() if settings.astro_ephemeris_enabled else None


@lru_cache(maxsize=1)
def _finance_method_example() -> FinanceMethodExample | None:
    """Берёт вопрос и точный аспект из календаря вымышленной анкеты."""
    demo = natal_ephemeris(
        {**_DEMO_BIRTH, "birth_time": time(6)}, product_code=FINANCE_PRODUCT, as_of=date(2026, 1, 15),
    )
    if not (birth_utc := demo.get("input", {}).get("birth_utc")):
        return None
    birth = datetime.fromisoformat(birth_utc)
    events = demo.get("finance_calendar", {}).get("events", ())
    event = next((item for item in events if item["transit"] == item["natal"] == "Венера"), None)
    details = transit_details(event, birth_at=birth)
    if event is None or details is None or not details["sky_query"] or "comparison_query" not in details:
        return None
    moment = datetime.fromisoformat(details["local_time"])
    return FinanceMethodExample(
        f"Пример из «Финансов» по той же анкете с временем 06:00. "
        f"На {moment:%d.%m.%Y} в {details['clock']} ({details['offset']}) Венера проходит "
        f"в {event['degrees']}° от своего положения при рождении. {details['longitude_note']} "
        f"В календаре это тема «{event['topic']}». {event['measure']}",
        moment, details["sky_query"], details["comparison_query"],
    )


@lru_cache(maxsize=1)
def _finance_personalization_example() -> tuple[str, ...]:
    """Сравнивает первый шаг стандартного отчёта по двум вымышленным датам рождения."""
    issued_at = datetime(2026, 1, 15, 5, tzinfo=UTC)
    rows = []
    for birthday in (date(1997, 5, 3), date(1992, 8, 14)):
        profile = {**_DEMO_BIRTH, "birth_date": birthday, "birth_time": time(6)}
        astro = natal_ephemeris(profile, product_code=FINANCE_PRODUCT, reference_at=issued_at)
        snapshot = report_snapshot(astro, profile, product_code=FINANCE_PRODUCT, now=issued_at)
        if not snapshot or not (event := finance_trial_event(snapshot)):
            return ()
        worksheet = snapshot["finance_worksheet"]
        event_day = date.fromisoformat(event["local_date"])
        rows.append(
            f"Дата рождения {birthday:%d.%m.%Y}. Первый аспект в календаре {event_day:%d.%m.%Y}, "
            f"тема «{event['topic']}». В рабочем листе «{worksheet['label']}» предлагается сравнить два замера. "
            f"{worksheet['setup']}"
        )
    return (
        f"Два примера отчёта «Финансы» с разными датами рождения. Выпуск {issued_at:%d.%m.%Y}, "
        "город Новосибирск и время рождения 06:00 в обеих анкетах. Задачу оставили на автоматический подбор.",
        *rows,
        "Первый аспект с подходящей темой определяет рабочий лист. Свою задачу можно выбрать перед оплатой.",
    )


@lru_cache(maxsize=2)
def _finance_period_example(today: date) -> str:
    """Показывает два соседних календаря отчёта по одной и той же карте рождения."""
    profile = {**_DEMO_BIRTH, "birth_time": time(6)}
    chart = natal_ephemeris(profile)["chart"]
    zone = _DEMO_BIRTH["timezone"]
    periods = []
    for start in (today, today + timedelta(days=30)):
        calendar = build_finance_calendar(chart, day=start, zone=zone)
        end = date.fromisoformat(calendar["end_date"])
        first = "подходящих аспектов в календаре нет"
        if calendar["events"]:
            event = calendar["events"][0]
            event_date = date.fromisoformat(event["local_date"])
            first = f"первая дата {event_date:%d.%m.%Y} · «{event['topic']}»"
        periods.append(f"{start:%d.%m.%Y} — {end:%d.%m.%Y}, {first}")
    longitude = f"{chart['positions']['Солнце']['longitude']:.2f}".replace(".", ",")
    return (
        f"Одна анкета, два периода «Финансов». Новосибирск, {profile['birth_date']:%d.%m.%Y}, 06:00. "
        f"При выпуске сегодня {periods[0]}. Через 30 дней {periods[1]}. "
        f"Долгота Солнца при рождении в обоих расчётах {longitude}°."
    )


def moon_method_comparison_params() -> str:
    """Даёт две даты для сравнения Луны в полдень по UTC."""
    today = datetime.now(UTC).date()
    return urlencode({"on": today.isoformat(), "compare_on": (today + timedelta(days=10)).isoformat()})


def report_methodology() -> tuple[str, ...]:
    """Объясняет покупателю, какие данные использует отчёт в текущем режиме."""
    if not settings.astro_ephemeris_enabled:
        return (
            "В этой витрине доступен демонстрационный режим. Расчёт персональной карты выключен. "
            "Нумерологический раздел строится по дате рождения.",
        )
    decision_service = AIExecutionDecisionService()
    external_text = any(
        decision_service.decide(AIExecutionContext.from_settings(product_code=code)).should_call_external_ai
        for code in REPORT_EDITIONS
    )
    finance_example = finance_method_example()
    demo_today = datetime.now(ZoneInfo(_DEMO_BIRTH["timezone"])).date()
    return (
        "Astronomy Engine вычисляет положения Солнца, Луны и планет прямо на сервере "
        "на выбранную дату и время. Координаты города берём из справочника GeoNames. "
        "Историческое смещение времени берём из базы IANA.",
        "Если известно точное время рождения, рассчитываем аспекты. "
        "Координаты города нужны для асцендента и домов. Если время неизвестно, показываем только устойчивые за день знаки.",
        *_birth_time_example(),
        "В соляре рассчитываем момент, когда Солнце возвращается к положению при рождении, "
        "и даты выбранных аспектов до следующего возвращения. "
        "Нумерологические числа вычисляем из даты рождения. Для личного года учитываем выбранный год, "
        "для личного месяца — ещё и месяц.",
        (
            "Пояснения и упражнения подбираем по готовому расчёту. Для некоторых отчётов внешний ИИ "
            "может подготовить текст на основе рассчитанной карты."
            if external_text else
            "Пояснения и упражнения подбираем из локальных материалов по рассчитанной карте "
            "и теме отчёта. "
            "В этой витрине внешний ИИ выключен."
        ),
        "Во вкладке «Небо» можно сравнить две даты или дату и текущий момент без анкеты. "
        "Пример с Луной сравнивает расстояние до неё сегодня и через 10 дней в полдень по UTC. "
        "Таблицу положений с датой расчёта можно скачать в CSV. "
        "В «Движение планет на 30 дней» видны переходы между знаками и развороты. "
        "Для города доступны восходы, заходы и положения над горизонтом. "
        "В годовом календаре есть даты для наблюдения за Меркурием и Венерой.",
        "В готовом PDF зафиксированы дата выпуска и период расчёта. Карта рождения относится "
        "ко времени рождения. В PDF «Финансы» с точным временем календарь охватывает 30 дней со дня "
        "выпуска в часовом поясе анкеты. Новый период можно рассчитать по той же карте в личном "
        "календаре транзитов.",
        _finance_period_example(demo_today),
        "База проекта хранит анкеты, покупки, расчёты выданных отчётов и записи дневников. "
        "Отдельный справочник помогает боту отвечать в чате. Для астрономических расчётов нужны "
        "дата, время и иногда место. Новости, курсы валют и данные о доходах для расчёта не запрашиваем.",
        "Астрологические и нумерологические трактовки дают вопросы и упражнения для самонаблюдения. "
        "В финансовом отчёте пользователь сам подставляет суммы и сравнивает результаты двух замеров.",
        *((finance_example.text,) if finance_example else ()),
        *_finance_personalization_example(),
        f"Все {len(COVER_THEMES)} оформлений доступны для любого платного отчёта. "
        "Программу и расчёт определяют выбранный отчёт и анкета.",
    )


def is_child_profile(profile: BirthProfile, *, today: date | None = None) -> bool:
    """Определяет, исполнилось ли владельцу анкеты 18 лет."""
    current = today or date.today()
    birth = profile.birth_date
    return 0 <= age_on(birth, current) < 18


def birth_profile_requirement(product_code: str) -> str | None:
    """Возвращает условие, которое должно быть видно до выставления счёта."""
    if not settings.astro_ephemeris_enabled:
        return None
    if product_code == "child_report":
        return "child"
    if product_code in SOLAR_PRODUCTS:
        return "exact_time"
    return None


def birth_profile_error(product_code: str, profile: BirthProfile) -> str | None:
    """Подсказывает, какие данные надо добавить для выбранного отчёта."""
    requirement = birth_profile_requirement(product_code)
    if requirement == "child" and not is_child_profile(profile):
        return "Для детского отчёта заполни отдельную анкету ребёнка до 18 лет."
    if requirement == "exact_time" and profile.birth_time is None:
        return "Для соляра укажи точное время рождения в анкете."
    return None


def validate_birth_input_for_product(
    product_code: str, profile: BirthProfile, selection: SolarSelection | None = None,
) -> dict | None:
    """Проверяет анкету и возвращает параметры для фиксации в заказе."""
    if selection is not None and (not settings.astro_ephemeris_enabled or product_code not in SOLAR_PRODUCTS):
        raise ValueError("Год и город можно выбрать для отчётов с соляром.")
    if not settings.astro_ephemeris_enabled:
        return None
    if message := birth_profile_error(product_code, profile):
        raise ValueError(message)
    try:
        if product_code in SOLAR_PRODUCTS:
            return resolve_solar_options(profile, selection or SolarSelection())
        validate_birth_chart(birth_profile_context(profile))
    except BirthTimeSelectionError as exc:
        raise ValueError(f"{exc} Сохрани уточнённые данные в новой анкете.") from exc
    return None


@dataclass(frozen=True, slots=True)
class ReportEdition:
    """Описывает разделы и результат, который получит читатель."""

    topic: str
    icon: str
    promise: str
    sections: tuple[str, ...]
    result: str
    birth_details: str
    calculation_period: str
    format: str = "Иллюстрированный PDF"


REPORT_EDITIONS = {
    "free_mini_report": ReportEdition(
        "Мини-разбор", "✨", "Быстрое знакомство с форматом и один практический шаг.",
        ("Три наблюдения", "Две сильные стороны", "Вопрос для размышления", "Проба на 7 дней"),
        "Выбрать один небольшой эксперимент на ближайшую неделю.",
        "Нужны дата и город рождения. Если время неизвестно, используем знаки, устойчивые в течение местных суток.",
        "Положения на дату рождения и упражнение на семь дней.",
        "Сообщение в чате",
    ),
    "finance_report": ReportEdition(
        "Финансы", "💰", "Денежные привычки, рабочие форматы и финансовые решения.",
        ("Доход и сильные навыки", "Риски и повторяющиеся сценарии", "Рабочие форматы", "Таблица решений",
         "Рабочий лист для двух замеров",
         "Практический план на четыре недели"),
        "Выбрать один способ проверить идею заработка и критерий результата.",
        "Точное время рождения добавляет календарь транзитов на 30 дней. "
        "При неизвестном времени доступен разбор по дате с планом на четыре недели.",
        "Карта рождения и план на четыре недели. При точном времени рождения календарь транзитов "
        "охватывает 30 дней с даты расчёта.",
    ),
    CAREER_PRODUCT: ReportEdition(
        CAREER_TITLE, "🧭", "Две рабочие роли, две небольшие пробы и выбор проверяемого следующего шага.",
        ("Рабочие интересы", "Навык, который можно показать", "Условия работы", "Рабочий лист двух ролей",
         "План и сверка на четыре недели"),
        "Сопоставить результаты двух проб, отзыв и собственную готовность продолжать.",
        "Подойдут дата и город рождения. При точном времени добавляются рассчитанные дома и аспекты.",
        "Карта на дату рождения, четыре недели карьерной пробы и вопросы на 12 личных месяцев.",
    ),
    "relationship_report": ReportEdition(
        "Отношения", "💞", "Личные потребности и договорённости. По двум анкетам каждый получает свои вопросы, а пара — общие упражнения.",
        ("Потребности в близости", "Реакции на напряжение", "Границы и договорённости", "Сценарий разговора",
         "Лист просьбы или сверка для двоих"),
        "Подготовить конкретную просьбу и договориться о небольшом совместном шаге.",
        "Одна анкета даёт личный разбор, две позволяют сравнить знаки. При точном времени в обеих анкетах "
        "сравниваем углы между планетами.",
        "Разбор по одной или двум датам рождения. В парном разборе вопросы для двоих идут на 12 месяцев "
        "с месяца выпуска.",
    ),
    "child_report": ReportEdition(
        "Детский разбор", "🌱", "Наблюдения для взрослого о том, как бережно поддерживать ребёнка.",
        ("Интересы", "Обучение и мотивация", "Реакции на нагрузку", "Лист наблюдений по выбранной ситуации и возрасту"),
        "Проверить одну гипотезу о поддержке ребёнка через наблюдения за неделю.",
        "Нужна анкета ребёнка до 18 лет. Подойдёт анкета с неизвестным временем рождения. "
        "Упражнения подбираем с учётом возраста.",
        "Карта на дату рождения. Упражнение для взрослого учитывает возраст ребёнка на дату расчёта.",
    ),
    "solar_year_report": ReportEdition(
        "Соляр на год", "☀️", "Карта солнечного возвращения и планер на 12 периодов цикла.",
        ("Тема года", "Карта соляра", "Календарь транзитов на четыре квартала", "12 сверок для личного календаря"),
        "Записать один приоритет, одну границу нагрузки и дату пересмотра на каждый квартал.",
        "Нужно точное время рождения. Год задаёт цикл, а выбранный город задаёт местное время возвращения и дома карты.",
        "От солнечного возвращения выбранного года до следующего. Планер делит этот цикл на 12 периодов.",
    ),
    "vip_all_reports": ReportEdition(
        "VIP-пакет", "🌌", "Финансы, отношения и план на год в одном объединённом отчёте.",
        ("Личный фокус", "Финансы и календарь на 30 дней", "Отношения", "Соляр с планером на 12 периодов",
         "Рабочий лист одной цели на две недели"),
        "Свести разные цели в одну последовательность действий с ежемесячной проверкой.",
        "Нужна одна анкета с точным временем рождения. Выбранные год и город используются для годового раздела.",
        "Финансовый календарь на 30 дней с даты расчёта, личный разбор отношений по карте рождения "
        "и 12 периодов выбранного цикла соляра.",
        "Один объединённый PDF",
    ),
}


_CHECKOUT_CONTENTS = {
    "free_mini_report": {
        "exact_time": "Три наблюдения по карте рождения и один эксперимент на семь дней.",
        "date_only": "Три наблюдения по устойчивым знакам за местные сутки рождения и эксперимент на семь дней.",
    },
    "finance_report": {
        "exact_time": "Карта рождения, рабочий лист для двух замеров и план на четыре недели. "
                      "Рассчитаем личный календарь транзитов на 30 дней.",
        "date_only": "Устойчивые знаки рождения, рабочий лист для двух замеров и план на четыре недели. "
                     "Для личного календаря транзитов нужно точное время рождения.",
    },
    CAREER_PRODUCT: {
        "exact_time": "Карта рождения с домами и аспектами, сравнение рабочих ролей, лист двух проб и план на четыре недели.",
        "date_only": "Устойчивые знаки за день рождения, сравнение рабочих ролей, лист двух проб и план на четыре недели.",
    },
    PAIR_PRODUCT: {
        "exact_time": "Личный разбор по карте рождения, сценарий разговора и четыре недели практики.",
        "date_only": "Личный разбор по устойчивым знакам, сценарий разговора и четыре недели практики.",
        "pair_exact_time": "Сравнение двух карт и углов между планетами, вопросы для каждого и общий дневник на 12 месяцев.",
        "pair_date_only": "Сопоставление знаков из двух анкет, вопросы для каждого и общий дневник на 12 месяцев. "
                          "Для сравнения углов нужно точное время рождения обоих.",
    },
    "child_report": {
        "exact_time": "Карта рождения и лист наблюдений с заданиями по возрасту ребёнка.",
        "date_only": "Устойчивые знаки рождения и лист наблюдений с заданиями по возрасту ребёнка.",
    },
    "solar_year_report": {
        "exact_time": "Момент солнечного возвращения в выбранном городе, карта соляра и планер на 12 периодов цикла.",
    },
    "vip_all_reports": {
        "exact_time": "Финансы с календарём на 30 дней, личный разбор отношений, соляр с планером на 12 периодов и лист для одной цели на две недели.",
    },
}


def checkout_contents_variants(product_code: str) -> dict[str, str]:
    """Даёт формулировки состава, которые доступны в расчётном режиме."""
    return _CHECKOUT_CONTENTS.get(product_code, {}) if settings.astro_ephemeris_enabled else {}


def checkout_report_contents(product_code: str, profile: BirthProfile, partner: BirthProfile | None = None) -> str | None:
    """Выбирает состав платного отчёта для указанных анкет."""
    exact = profile.birth_time is not None and (partner is None or partner.birth_time is not None)
    mode = "exact_time" if exact else "date_only"
    return checkout_contents_variants(product_code).get(f"pair_{mode}" if partner is not None else mode)
