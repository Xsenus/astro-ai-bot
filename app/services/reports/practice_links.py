"""Ссылки к упражнениям и дневнику купленного отчёта."""

import re
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Literal
from urllib.parse import urlencode, urlsplit

from app.config import settings
from app.models.bot import Bot
from app.models.order import Order
from app.services.astro.sky import parse_sky_day, sky_event_query
from app.services.reports.child_observations import CHILD_FOCUS_LABELS
from app.services.reports.finance_focus import FINANCE_FOCUS_LABELS

PLAN_START_PREFIX = "plan_"
PLAN_WEEK_SUFFIX = "_w"
PLAN_REPEAT_SUFFIX = "_r_"
PRACTICE_REPEAT_KEY_PATTERN = r"[0-9a-f]{32}"
REPORT_PLAN_ACTION = "rplan:"
PRACTICE_SCHEDULE_ACTION = "rsched:"
PRACTICE_REVIEW_ACTION = "rreview:"
PRACTICE_QUEUE_ACTION = "rqueue:"
SOLAR_START_PREFIX = "solar_"
SOLAR_JOURNAL_ACTION = "rsolar:"
MONTH_PLAN_START_PREFIX = "month_"
REPORT_MONTH_START_PREFIX = "reportmonth_"
REPORT_ASPECT_START_PREFIX = "aspect_"
ASPECT_KEY_PATTERN = r"[a-f0-9]{16}"
REPORT_HOUSE_START_PREFIX = "house_"
HOUSE_KEY_PATTERN = r"[a-f0-9]{24}"
REPORT_MONTH_ACTION = "rmonth:"
CHILD_OBSERVATIONS_SECTION = "child-observations"
CHILD_OBSERVATIONS_SUFFIX = "_obs"
PRACTICE_EXERCISE_ACTION = "rexercise:"
PRACTICE_EXERCISE_SECTIONS = {
    "fin1": "finance-measurement-1", "fin3": "finance-measurement-3", "fin4": "finance-measurement-4",
    "fincheck": "finance-followup", "fincontrol": "finance-followup",
    "obs": CHILD_OBSERVATIONS_SECTION, "support": "child-support-review", "talk": "pair-conversation",
    "supportresult": "child-support-outcome",
    "request": "relationship-practice", "agreement": "relationship-practice",
    "requestreview": "relationship-request-review",
    "vipgoal": "vip-goal",
    **{f"career{week}": f"result-{week}" for week in range(1, 5)},
}
FINANCE_DATES_SUFFIX = "_fin"
FINANCE_DATES_SECTION = "finance-dates"
FINANCE_CURRENT_SUFFIX = "_finc"
FINANCE_CURRENT_SECTION = "finance-current"
FINANCE_REVIEW_ACTION = "rfin:"
VIP_START_SUFFIX = "_vip"
SKY_START_PREFIX = "sky_"
TRANSIT_START_PREFIX = "transit_"
TRIAL_START_PREFIX = "try_"
TRIAL_REVIEW_START_PREFIX = "trialcheck_"
ORDER_START_PREFIX = "order-"
TRANSIT_PERIODS = {1: "current", 4: "four_weeks", 12: "twelve_weeks"}
_SKY_START_TIME = "%Y%m%d_%H%M"


@dataclass(frozen=True, slots=True)
class PersonalTransitLink:
    """Отмечает точный транзит в исходном диапазоне личного календаря."""

    profile_id: int
    start_on: date
    weeks: Literal[1, 4, 12]
    key: str


@dataclass(frozen=True, slots=True)
class PracticeLink:
    """Адрес плана и способ, которым покупатель к нему возвращается."""

    url: str | None
    web: bool = False
    journal_url: str | None = None
    child_observations_url: str | None = None
    vip_start_url: str | None = None
    telegram_finance_url: str | None = None
    report_months_url: str | None = None
    report_aspect_url: str | None = None

    def week_url(self, week: int) -> str | None:
        """Открывает выбранную неделю в браузере заказа или личном чате."""
        if self.url:
            return f"{self.url}#week-{week}" if self.web else f"{self.url}{PLAN_WEEK_SUFFIX}{week}"
        return None

    def result_url(self, week: int) -> str | None:
        """Открывает редактор недели в браузере покупки или карточку недели в Telegram."""
        if self.web and self.url:
            return f"{self.url}?write_week={week}#result-{week}"
        return self.week_url(week)

    def repeat_url(self, key: str) -> str | None:
        """Открывает назначенный повтор или его сохранённый итог."""
        if not self.url or not re.fullmatch(PRACTICE_REPEAT_KEY_PATTERN, key):
            return None
        if self.web:
            return f"{self.url}?repeat_id={key}#practice-repeat"
        return f"{self.url}{PLAN_REPEAT_SUFFIX}{key}"

    def report_month_url(self, period: str) -> str | None:
        """Открывает упражнение конкретного месяца из PDF."""
        if self.report_months_url:
            suffix = f"?period={period}" if self.web else f"_{period.replace('-', '')}"
            return self.report_months_url + suffix
        return None

    def report_birthday_url(self, period: str) -> str | None:
        """Открывает пробу по числу дня рождения в первом месяце отчёта."""
        if url := self.report_month_url(period):
            return url + ("#report-month-birthday" if self.web else "_bday")
        return None

    def report_year_practice_url(self, period: str) -> str | None:
        """Открывает годовое упражнение в первом месяце купленного отчёта."""
        if url := self.report_month_url(period):
            return url + ("#report-month-year-practice" if self.web else "_year")
        return None

    def report_quarter_review_url(self, period: str) -> str | None:
        """Открывает трёхмесячную сверку в блоке выбранного месяца."""
        if url := self.report_month_url(period):
            return url + ("&quarter_review=1#report-month-blocks" if self.web else "_review")
        return None

    def report_year_review_url(self, period: str) -> str | None:
        """Открывает годовой итог по последнему месяцу плана."""
        if url := self.report_month_url(period):
            return url + ("&year_review=1#report-year-review" if self.web else "_finish")
        return None

    def report_year_followup_url(self, period: str) -> str | None:
        """Открывает форму результата следующего шага из календаря."""
        if url := self.report_month_url(period):
            return url + ("&year_review=1#report-year-followup" if self.web else "_followup")
        return None

    def aspect_url(self, key: str) -> str | None:
        """Ведёт из PDF к тому же аспекту на исходном канале покупки."""
        if self.report_aspect_url and re.fullmatch(ASPECT_KEY_PATTERN, key):
            suffix = f"?aspect={key}#aspect-{key}" if self.web else f"_{key}"
            return self.report_aspect_url + suffix
        return None

    @property
    def finance_dates_url(self) -> str | None:
        """Открывает карточку финансовых дат в личном плане."""
        if self.url and self.web:
            return f"{self.url}#{FINANCE_DATES_SECTION}"
        return self.telegram_finance_url or self.url

    def finance_event_url(self, day: str) -> str | None:
        """Открывает одну сохранённую дату в личном плане."""
        if self.web and self.url:
            return f"{self.url}?finance_day={day}#finance-date-{day}"
        if self.telegram_finance_url:
            return f"{self.telegram_finance_url}_{day.replace('-', '')}"
        return self.finance_dates_url

    def current_finance_event_url(self, start_on: date, day: date) -> str | None:
        """Возвращает к выбранному упражнению в периоде календарного файла."""
        if not self.url:
            return None
        if self.web:
            query = urlencode({"finance_current": 1, "finance_from": start_on, "finance_day": day})
            return f"{self.url}?{query}#finance-current-{day}"
        return f"{self.url}{FINANCE_CURRENT_SUFFIX}_{start_on:%Y%m%d}_{day:%Y%m%d}"

    @property
    def conversation_url(self) -> str | None:
        """Открывает лист разговора в личном плане покупателя."""
        return self.exercise_url("talk")

    def exercise_url(self, exercise: str) -> str | None:
        """Открывает лист упражнения в браузере покупки или в личном чате."""
        if not self.url:
            return None
        if not self.web:
            return f"{self.url}_{exercise}"
        if exercise == "agreement":
            return f"{self.url}?pair=1#pair-checkin"
        section = PRACTICE_EXERCISE_SECTIONS[exercise]
        if section.startswith("result-"):
            return self.result_url(int(section.removeprefix("result-")))
        query = "?measurements=1" if section.startswith("finance-measurement-") or section == "finance-followup" else ""
        if exercise == "request":
            query = "?request=1"
        if exercise == "supportresult":
            query = "?support=1"
        return f"{self.url}{query}#{section}"

    def journal_period_url(self, period: int) -> str | None:
        """Открывает один период в браузере заказа или через бота."""
        if self.journal_url:
            if self.web:
                return f"{self.journal_url}?period={period}#solar-period-{period}"
            return f"{self.journal_url}_{period}"
        return None

    def journal_quarter_url(self, quarter: int) -> str | None:
        """Открывает итоги конкретного квартала в дневнике владельца."""
        if self.journal_url:
            return (f"{self.journal_url}?quarter={quarter}#solar-quarter-{quarter}" if self.web
                    else f"{self.journal_url}_q{quarter}")
        return None


def month_report_callback(report_id: int, period: str | None = None) -> str:
    """Формирует кнопку для текущего или выбранного месяца отчёта."""
    return f"{REPORT_MONTH_ACTION}{report_id}" + (f":{period.replace('-', '')}" if period else "")


def practice_report_callback(report_id: int, week: int | None = None) -> str:
    """Открывает ближайшее или выбранное упражнение купленного отчёта."""
    return f"{REPORT_PLAN_ACTION}{report_id}" + (f":{week}" if week is not None else "")


def practice_schedule_callback(report_id: int) -> str:
    """Открывает расписание купленного четырёхнедельного плана."""
    return f"{PRACTICE_SCHEDULE_ACTION}{report_id}"


def practice_review_callback(report_id: int) -> str:
    """Открывает сохранённые итоги купленного плана."""
    return f"{PRACTICE_REVIEW_ACTION}{report_id}"


def practice_queue_callback(page: int = 1, *, report_id: int | None = None) -> str:
    """Открывает страницу ближайших сверок покупателя."""
    key = f"{PRACTICE_QUEUE_ACTION}{page}"
    return f"{key}:{report_id}" if report_id is not None else key


def practice_exercise_callback(report_id: int, exercise: str) -> str:
    """Открывает конкретный лист задания из плана купленного отчёта."""
    return f"{PRACTICE_EXERCISE_ACTION}{report_id}:{exercise}"


def finance_review_callback(report_id: int, day: str | None = None) -> str:
    """Открывает список дат или одну финансовую сверку в личном чате."""
    key = f"{FINANCE_REVIEW_ACTION}{report_id}"
    return f"{key}:{day.replace('-', '')}" if day else key


def current_finance_callback(report_id: int) -> str:
    """Открывает новый расчёт по выданной карте."""
    return f"{finance_review_callback(report_id)}:current"


def solar_journal_callback(report_id: int, period: int | None = None) -> str:
    """Открывает годовой дневник или выбранную сверку в личном чате."""
    key = f"{SOLAR_JOURNAL_ACTION}{report_id}"
    return f"{key}:{period}" if period else key


def _public_base(value: str, *, allow_http: bool = False) -> str | None:
    """Принимает настроенный публичный адрес без авторизационных данных и параметров."""
    base = value.strip().rstrip("/")
    if any(char.isspace() or ord(char) < 32 for char in base):
        return None
    try:
        parsed = urlsplit(base)
        schemes = {"https", "http"} if allow_http else {"https"}
        if parsed.scheme in schemes and parsed.hostname and not (parsed.username or parsed.password or parsed.query or parsed.fragment):
            return base
    except ValueError:
        pass
    return None


def miniapp_public_base() -> str | None:
    """Проверяет адрес до показа кнопки на клавиатуре."""
    return _public_base(settings.miniapp_public_url, allow_http=settings.telegram_api_test_environment)


def miniapp_home_url(bot_id: int) -> str | None:
    """Открывает главную страницу Mini App на проверенном адресе."""
    base = miniapp_public_base()
    return f"{base}/miniapp/{bot_id}" if base else None


def miniapp_practice_url(
    bot_id: int, report_id: int, *, section: str | None = None, week: int | None = None,
    aspect: str | None = None, house: str | None = None,
) -> str | None:
    """Открывает библиотеку Mini App с выбранным планом после входа Telegram."""
    base = _public_base(settings.miniapp_public_url, allow_http=settings.telegram_api_test_environment)
    if not base:
        return None
    query = {"view": "library", "report": report_id}
    if section:
        query["section"] = section
    if week in (1, 2, 3, 4):
        query["week"] = week
    if section == "reading" and aspect and re.fullmatch(ASPECT_KEY_PATTERN, aspect):
        query["aspect"] = aspect
    elif section == "reading" and house and re.fullmatch(HOUSE_KEY_PATTERN, house):
        query["house"] = house
    return f"{base}/miniapp/{bot_id}?{urlencode(query)}"


def miniapp_orders_url(bot_id: int, *, order_id: int | None = None) -> str | None:
    """Открывает историю покупок или конкретный заказ после входа через Telegram."""
    base = _public_base(settings.miniapp_public_url, allow_http=settings.telegram_api_test_environment)
    if not base:
        return None
    order_query = f"&order={order_id}" if order_id is not None else ""
    return f"{base}/miniapp/{bot_id}?view=orders{order_query}"


def miniapp_report_picker_url(bot_id: int, *, profile_id: int | None = None) -> str | None:
    """Открывает подбор программы, при входе учитывает выбранную анкету."""
    base = _public_base(settings.miniapp_public_url, allow_http=settings.telegram_api_test_environment)
    if not base:
        return None
    query = f"&profile={profile_id}" if profile_id is not None else ""
    return f"{base}/miniapp/{bot_id}?view=choose-report{query}"


def miniapp_sky_url(
    bot_id: int, *, moment: datetime | None = None, view: Literal["sky", "moon", "personal-calendar", "birth-time"] = "sky",
) -> str | None:
    """Открывает снимок, календарь или сравнение времени рождения в Mini App."""
    base = _public_base(settings.miniapp_public_url, allow_http=settings.telegram_api_test_environment)
    query = sky_event_query(moment) if moment is not None else f"view={view}"
    return f"{base}/miniapp/{bot_id}?{query}" if base and query else None


def miniapp_transit_observation_url(bot_id: int, profile_id: int, *, utc_minute: str) -> str | None:
    """Открывает в личном дневнике упражнение на минуту расчёта в чате."""
    calendar_url = miniapp_sky_url(bot_id, view="personal-calendar")
    if calendar_url:
        return f"{calendar_url}&{urlencode({'profile': profile_id, 'observe': utc_minute})}"
    return None


def miniapp_saved_trials_url(bot_id: int, *, trial_id: int | None = None) -> str | None:
    """Открывает личные сохранённые пробы в Mini App."""
    base = _public_base(settings.miniapp_public_url, allow_http=settings.telegram_api_test_environment)
    selected = f"&trial={trial_id}" if trial_id is not None else ""
    return f"{base}/miniapp/{bot_id}?view=trials{selected}" if base else None


def miniapp_mini_chart_url(bot_id: int, report_id: int) -> str | None:
    """Открывает в подписанном Mini App карту сохранённого мини-разбора."""
    base = _public_base(settings.miniapp_public_url, allow_http=settings.telegram_api_test_environment)
    return f"{base}/miniapp/{bot_id}?view=profile&mini_chart={report_id}" if base else None


def miniapp_month_plan_url(bot_id: int, profile_id: int, period: str) -> str | None:
    """Открывает план нужной анкеты и месяца после входа в Telegram."""
    base = _public_base(settings.miniapp_public_url, allow_http=settings.telegram_api_test_environment)
    return f"{base}/miniapp/{bot_id}?view=month-plan&profile={profile_id}&month={period}" if base else None


def miniapp_day_practice_url(bot_id: int, profile_id: int, day: date) -> str | None:
    """Ведёт к наблюдению дня по той же анкете."""
    base = _public_base(settings.miniapp_public_url, allow_http=settings.telegram_api_test_environment)
    return f"{base}/miniapp/{bot_id}?view=day-practice&profile={profile_id}&day={day.isoformat()}" if base else None


def personal_month_callback(profile_id: int, period: str) -> str:
    """Открывает месяц личной анкеты в Telegram."""
    return f"pmonth:{profile_id}:{period.replace('-', '')}"


def personal_month_day_draft_callback(profile_id: int, day: date) -> str:
    """Открывает предпросмотр добавления дневного наблюдения к итогу его месяца."""
    return f"{personal_month_callback(profile_id, day.strftime('%Y-%m'))}:draft{day:%d}"


def miniapp_report_trial_url(
    bot_id: int, product_id: int, profile_id: int, partner_id: int | None = None, *, finance_focus: str | None = None,
    child_focus: str | None = None,
) -> str | None:
    """Передаёт программу, анкеты и финансовую задачу в личный Mini App."""
    base = _public_base(settings.miniapp_public_url, allow_http=settings.telegram_api_test_environment)
    if not base:
        return None
    query = {"view": "report-trial", "product": product_id, "profile": profile_id}
    if partner_id:
        query["partner"] = partner_id
    if finance_focus in FINANCE_FOCUS_LABELS:
        query["finance_focus"] = finance_focus
    if child_focus in CHILD_FOCUS_LABELS:
        query["child_focus"] = child_focus
    return f"{base}/miniapp/{bot_id}?{urlencode(query)}"


def _telegram_username(bot: Bot) -> str | None:
    """Возвращает только имя, пригодное для публичной ссылки на бота."""
    return _safe_telegram_username(getattr(bot, "telegram_username", None))


def telegram_house_review_url(bot: Bot, report_id: int, key: str) -> str | None:
    """Открывает наблюдение из календаря через проверку покупки в личном чате."""
    username = _telegram_username(bot)
    if username and re.fullmatch(HOUSE_KEY_PATTERN, key) and miniapp_practice_url(bot.id, report_id):
        return f"https://t.me/{username}?start={REPORT_HOUSE_START_PREFIX}{report_id}_{key}"
    return None


def _safe_telegram_username(value: str | None) -> str | None:
    """Удаляет начальный знак @ и проверяет допустимые символы."""
    username = (value or "").removeprefix("@")
    return username if re.fullmatch(r"[A-Za-z0-9_]{5,32}", username) else None


def telegram_report_trial_url(
    bot: Bot, product_id: int, *, finance_focus: str | None = None, child_focus: str | None = None,
) -> str | None:
    """Передаёт в личный чат программу и при выборе задачу финансового примера."""
    if username := _telegram_username(bot):
        focus = finance_focus if finance_focus in FINANCE_FOCUS_LABELS else child_focus
        suffix = f"_{focus}" if focus in FINANCE_FOCUS_LABELS or focus in CHILD_FOCUS_LABELS else ""
        return f"https://t.me/{username}?start={TRIAL_START_PREFIX}{product_id}{suffix}"
    return None


def telegram_trial_review_url(bot: Bot, trial_id: int) -> str | None:
    """Формирует календарный переход в личный чат для проверки владельца пробы."""
    username = _telegram_username(bot)
    if username and miniapp_saved_trials_url(bot.id, trial_id=trial_id):
        return f"https://t.me/{username}?start={TRIAL_REVIEW_START_PREFIX}{trial_id}"
    return None


def telegram_order_resume_url(bot: Bot, order_id: int) -> str | None:
    """Создаёт ссылку в чат, где бот проверит владельца сохранённого заказа."""
    if username := _telegram_username(bot):
        return f"https://t.me/{username}?start={ORDER_START_PREFIX}{order_id}"
    return None


def telegram_transit_url(bot_username: str | None, transit: PersonalTransitLink) -> str | None:
    """Формирует короткую ссылку из календаря в чат с ботом."""
    if username := _safe_telegram_username(bot_username):
        suffix = f"{transit.profile_id}_{transit.start_on:%Y%m%d}_{transit.weeks}_{transit.key}"
        return f"https://t.me/{username}?start={TRANSIT_START_PREFIX}{suffix}"
    return None


def parse_transit_start(locator: str) -> PersonalTransitLink:
    """Проверяет ссылку до обращения к анкете и эфемеридам."""
    match = re.fullmatch(fr"{TRANSIT_START_PREFIX}([1-9][0-9]{{0,9}})_([0-9]{{8}})_(1|4|12)_([a-f0-9]{{12}})", locator)
    if not match or int(match[1]) > 2_147_483_647:
        raise ValueError("Проверь ссылку на расчёт.")
    start_on = parse_sky_day(datetime.strptime(match[2], "%Y%m%d").date().isoformat())
    weeks = 12 if match[3] == "12" else 4 if match[3] == "4" else 1
    return PersonalTransitLink(int(match[1]), start_on, weeks, match[4])


def miniapp_transit_url(bot_id: int, transit: PersonalTransitLink) -> str | None:
    """Открывает личный календарь подписанной анкеты на нужном событии."""
    if base := miniapp_sky_url(bot_id):
        query = urlencode({
            "transit_profile": transit.profile_id, "transit_from": transit.start_on.isoformat(),
            "transit_period": TRANSIT_PERIODS[transit.weeks], "transit_event": transit.key,
        })
        return f"{base}&{query}"
    return None


def report_sky_event_url(bot: Bot, local_time: str, *, web: bool = False) -> str | None:
    """Выбирает адрес расчёта неба по исходному каналу покупки."""
    moment = datetime.fromisoformat(local_time)
    if not (query := sky_event_query(moment)):
        return None
    if not web and (username := _telegram_username(bot)):
        utc = moment.astimezone(UTC)
        return f"https://t.me/{username}?start={SKY_START_PREFIX}{utc:{_SKY_START_TIME}}"
    return report_sky_query_url(getattr(bot, "id", None), query, web=web)


def report_sky_query_url(bot_id: int | None, query: str, *, web: bool = False) -> str | None:
    """Открывает расчёт в публичной читалке по настроенному HTTPS-адресу."""
    public_urls = (settings.base_url, settings.miniapp_public_url) if web else (
        settings.miniapp_public_url, settings.base_url,
    )
    base = _public_base(public_urls[0]) or _public_base(public_urls[1])
    return f"{base}/miniapp/{bot_id}?{query}" if base and bot_id else None


def parse_sky_start(locator: str) -> datetime:
    """Читает только допустимую минуту UTC из ссылки отчёта."""
    value = locator.removeprefix(SKY_START_PREFIX)
    if value == locator or not re.fullmatch(r"[0-9]{8}_[0-9]{4}", value):
        raise ValueError("Проверь ссылку на расчёт.")
    moment = datetime.strptime(value, _SKY_START_TIME).replace(tzinfo=UTC)
    parse_sky_day(moment.date().isoformat())
    return moment


def telegram_month_plan_url(bot: Bot, profile_id: int, period: str) -> str | None:
    """Ведёт к упражнению через личный чат с ботом."""
    username = _telegram_username(bot)
    if username:
        return f"https://t.me/{username}?start={MONTH_PLAN_START_PREFIX}{profile_id}_{period.replace('-', '')}"
    return None


def miniapp_solar_journal_url(bot_id: int, report_id: int, period: int | None = None) -> str | None:
    """Открывает проверенный отчёт на экране годового дневника."""
    if url := miniapp_practice_url(bot_id, report_id):
        query = f"&period={period}" if period is not None else ""
        return f"{url}&section=solar-journal{query}"
    return None


def miniapp_child_observations_url(bot_id: int, report_id: int) -> str | None:
    """Открывает лист наблюдений в плане детского отчёта."""
    return miniapp_practice_url(bot_id, report_id, section=CHILD_OBSERVATIONS_SECTION)


def telegram_practice_link(bot: Bot, report_id: int) -> PracticeLink | None:
    """Открывает основной план в чате и добавляет доступные разделы Mini App."""
    username = _telegram_username(bot)
    if not username:
        return None
    start = f"https://t.me/{username}?start="
    plan = f"{start}{PLAN_START_PREFIX}{report_id}"
    miniapp = miniapp_practice_url(bot.id, report_id)
    return PracticeLink(
        plan, journal_url=f"{start}{SOLAR_START_PREFIX}{report_id}",
        child_observations_url=f"{plan}{CHILD_OBSERVATIONS_SUFFIX}",
        vip_start_url=f"{plan}{VIP_START_SUFFIX}" if miniapp else None,
        telegram_finance_url=f"{plan}{FINANCE_DATES_SUFFIX}",
        report_months_url=f"{start}{REPORT_MONTH_START_PREFIX}{report_id}",
        report_aspect_url=f"{start}{REPORT_ASPECT_START_PREFIX}{report_id}" if miniapp else None,
    )


def _web_journal_base() -> str | None:
    """Допускает адрес витрины по HTTPS и локальную тестовую ссылку."""
    base = _public_base(settings.base_url)
    if base is None and settings.is_dev_mode and not settings.is_production:
        local_base = _public_base(settings.base_url, allow_http=True)
        if local_base and urlsplit(local_base).hostname in {"127.0.0.1", "localhost", "::1"}:
            return local_base
    return base


def web_trial_review_url(bot: Bot, trial_id: int) -> str | None:
    """Возвращает ссылку из календаря на заметку, закрытую cookie владельца."""
    if settings.web_shop_enabled and (base := _web_journal_base()):
        return f"{base}/shop/{bot.id}/trials/{trial_id}#trial-notes"
    return None


def report_practice_link(bot: Bot, order: Order, report_id: int) -> PracticeLink | None:
    """Возвращает адрес на исходном канале покупки, когда он настроен."""
    if order.amount <= 0:
        return None
    if order.web_payment_method:
        if not settings.web_shop_enabled:
            return PracticeLink(None, web=True)
        base = _public_base(settings.base_url)
        journal_base = base or _web_journal_base()
        receipt = f"/shop/{bot.id}/orders/{order.id}"
        plan = f"{base}{receipt}/practice" if base else None
        return PracticeLink(
            plan, web=True,
            journal_url=f"{journal_base}{receipt}/solar-journal" if journal_base else None,
            child_observations_url=f"{plan}#{CHILD_OBSERVATIONS_SECTION}" if plan else None,
            vip_start_url=f"{plan}#vip-start" if plan else None,
            report_months_url=f"{journal_base}{receipt}/months" if journal_base else None,
            report_aspect_url=f"{journal_base}{receipt}" if journal_base else None,
        )
    return telegram_practice_link(bot, report_id)
