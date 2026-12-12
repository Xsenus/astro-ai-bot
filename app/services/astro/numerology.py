"""Рассчитывает числа по дате рождения и предлагает практики для наблюдения."""

from calendar import monthrange
from datetime import UTC, date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.utils.dates import parse_birth_date


MASTER_NUMBERS = frozenset({11, 22, 33})
REPORT_PDF_MONTH_COUNT = 3
REPORT_YEAR_MONTH_COUNT = 12
YEAR_CYCLE_PRODUCTS = frozenset({"career_report", "finance_report", "relationship_report", "solar_year_report", "vip_all_reports"})
MONTH_NAMES = (
    "Январь", "Февраль", "Март", "Апрель", "Май", "Июнь",
    "Июль", "Август", "Сентябрь", "Октябрь", "Ноябрь", "Декабрь",
)
YEAR_PRACTICES = {
    1: ("Начало",
        "Выбери одно дело и запиши результат, который можно получить за четыре недели.",
        "Запиши первый завершённый шаг и сколько дней прошло до него.",
        "Какое условие помогло начать и пригодится в следующем месяце?"),
    2: ("Сотрудничество",
        "Выбери общую задачу и уточни у другого участника, какого результата он ждёт.",
        "Сохрани договорённость и отметь, сколько раз её пришлось уточнять.",
        "Что помогло понять друг друга с первого раза?"),
    3: ("Выражение мысли",
        "Объясни одну идею в двух форматах, например письменно и в коротком разговоре.",
        "Спроси после каждой попытки, какую мысль собеседник запомнил.",
        "В каком формате смысл было легче передать?"),
    4: ("Порядок",
        "Сделай короткий список шагов для повторяющейся задачи и испытай его дважды.",
        "Сравни время и число пропусков до и после появления списка.",
        "Какой пункт списка стоит оставить на следующий месяц?"),
    5: ("Проба нового",
        "Повтори знакомое дело, изменив только одно условие.",
        "Для обеих попыток запиши время и фактический результат.",
        "Какое изменение дало заметную разницу?"),
    6: ("Посильная помощь",
        "Уточни, какая помощь нужна, и заранее договорись о времени, которое можешь выделить.",
        "Сравни договорённость с тем, что удалось сделать.",
        "Какой способ помощи подошёл обеим сторонам?"),
    7: ("Разбор опыта",
        "Выбери повторяющуюся ситуацию и за месяц запиши три наблюдаемых факта.",
        "Рядом с каждым фактом оставь один вопрос, который ещё нужно проверить.",
        "Какое предположение изменилось после проверки?"),
    8: ("Распределение времени",
        "Для одной задачи заранее выдели время и заранее опиши достаточный результат.",
        "Сравни запланированные минуты с фактическими и запиши, достигнута ли цель.",
        "Что стоит изменить в следующей оценке времени?"),
    9: ("Завершение",
        "Выбери одно незавершённое дело и опиши, по какому признаку его можно закрыть.",
        "Запиши, что завершено и какой приём стоит забрать в новый цикл.",
        "Что ты хочешь продолжить после завершения этого дела?"),
}
BIRTHDAY_PRACTICES = {
    1: ("Первый шаг", "Выбрать начало сложного дела, которое можно закончить за пять минут. Отметить, легче ли после этого продолжить."),
    2: ("Два взгляда", "Спросить собеседника, какой результат устроит его. Сравнить ответ со своим предположением."),
    3: ("Ясная мысль", "Пересказать одну идею тремя короткими фразами. Спросить, какая фраза запомнилась."),
    4: ("Порядок действий", "Записать три шага знакомого дела и один раз пройти их по списку. Отметить, что удалось не пропустить."),
    5: ("Один эксперимент", "Изменить одну деталь знакомого дела и сравнить, сколько времени заняли обе попытки."),
    6: ("Посильная помощь", "Спросить, какая конкретная помощь пригодилась бы другому человеку, и сверить ответ со своими возможностями."),
    7: ("Факт и догадка", "Записать об одной ситуации наблюдаемый факт и свою догадку. Выбрать простой способ проверить догадку."),
    8: ("Предел нагрузки", "Перед делом выбрать, сколько времени на него выделить. После сверить оценку с фактическим временем."),
    9: ("Полезный итог", "Выбрать недавнее завершённое дело и записать одну находку, которую можно использовать снова."),
    10: ("Новая попытка", "Повторить неудавшийся шаг, поменяв только одну деталь. Отметить, где появилось отличие."),
    11: ("Один важный сигнал", "В течение одной задачи заметить момент, когда внимание переключилось. Записать, что происходило прямо перед этим."),
    12: ("Понятное объяснение", "Показать другому человеку, как сделать одно простое дело. Попросить его назвать первый шаг без подсказки."),
    13: ("Маленькие части", "Разделить объёмное дело на три коротких отрезка. Проверить, помог ли первый отрезок приблизиться к результату."),
    14: ("Свобода внутри плана", "Выбрать одно правило для знакомого дела, а порядок остальных шагов попробовать поменять. Отметить, что помогло."),
    15: ("Прямое приглашение", "Предложить одно совместное дело и назвать, сколько оно займёт. Отметить, стало ли проще договориться."),
    16: ("Пауза перед ответом", "Перед ответом на сложный вопрос дать себе минуту. Затем записать, изменился ли первый вариант ответа."),
    17: ("Один признак успеха", "До начала дела назвать один видимый результат. После проверить, появился ли он."),
    18: ("Договорённость в двух фразах", "Записать, о чём уже договорились и что осталось уточнить. Сверить оба пункта со вторым участником."),
    19: ("Самостоятельный выбор", "Сравнить два посильных способа начать дело. Выбрать один и записать, чем выбор помог."),
    20: ("Удобный момент", "Сравнить два времени для короткого привычного занятия. Отметить, в какой попытке было легче собраться."),
    21: ("Собрать идеи", "Выслушать два предложения по одному вопросу и найти общий шаг. Уточнить, устроит ли он обоих."),
    22: ("Быстрый прототип", "Сделать черновой вариант одного замысла из того, что есть под рукой. Посмотреть, какую деталь стоит доделать первой."),
    23: ("Вопрос вместо догадки", "В разговоре выбрать один непонятный момент и задать открытый вопрос. Записать, что стало яснее."),
    24: ("Удобный ритм", "Поставить короткую паузу между двумя привычными делами. Сравнить, легче ли было переключиться."),
    25: ("Повторная проверка", "Записать решение и одну причину выбора. На следующий день сверить, осталась ли причина актуальной."),
    26: ("Общий ресурс", "В совместном деле заранее распределить время или материалы. После спросить, какого ресурса не хватило."),
    27: ("Удачный приём", "Найти в недавнем деле один приём, который сработал. Попробовать его ещё раз в похожей ситуации."),
    28: ("Запрос на обратную связь", "Попросить назвать один понятный и один трудный момент своего предложения. Выбрать одну доработку."),
    29: ("Ранние признаки", "За одну короткую задачу заметить, в какой момент хочется сменить способ. Записать, что помогло принять решение."),
    30: ("Черновик и версия", "Сделать быстрый набросок, затем убрать из него одну лишнюю деталь. Сравнить, какой вариант легче объяснить."),
    31: ("Система из двух шагов", "Выбрать повторяющееся дело и оставить в его списке два обязательных шага. Проверить список в двух попытках."),
}
PAIR_BIRTHDAY_PRACTICE = (
    "Выберите знакомое общее дело. Договоритесь, что будет хорошим результатом, например начать вовремя или распределить задачи.",
    "В первый раз используйте приём из одной карточки. Во второй раз попробуйте приём из другой карточки в похожих условиях.",
    "Каждый называет, что помогло ему и что было удобно для двоих. Решите, какой элемент каждого приёма взять в следующую попытку.",
)
PRACTICES = {
    1: ("Инициатива", "Выбери один отложенный шаг и выдели на него 20 минут.",
        "Что стало понятнее после первой попытки?"),
    2: ("Сотрудничество", "Обсуди одну общую задачу и запиши, кто берёт следующий шаг.",
        "Какая договорённость сделала работу легче?"),
    3: ("Выражение", "Покажи одну идею человеку, который может дать конкретный отзыв.",
        "Что из обратной связи хочется попробовать?"),
    4: ("Структура", "На неделю выбери одно небольшое дело и поставь его в календарь.",
        "В какие дни ритм удалось сохранить и что помогло?"),
    5: ("Эксперимент", "Испытай новый подход к привычной задаче и сравни два результата.",
        "Что выиграло от перемены, а что оказалось удобнее по-старому?"),
    6: ("Поддержка", "Назови одну посильную просьбу о помощи и скажи её вслух.",
        "Какая поддержка действительно пригодилась?"),
    7: ("Наблюдение", "Трижды запиши, в какое время дня тебе проще сосредоточиться.",
        "В какие моменты повторился один и тот же результат?"),
    8: ("Ресурсы", "Выбери одну цель и прикинь, сколько времени и усилий готов на неё отвести.",
        "Чем можно измерить прогресс к концу месяца?"),
    9: ("Завершение", "Выбери одно незакрытое дело и реши, закончить, передать или отложить его.",
        "Что освободилось после этого решения?"),
}
PRACTICE_VARIANTS = {
    1: (
        ("Набросай черновик отложенной идеи за десять минут.", "Что из черновика можно проверить первым?"),
        ("Договорись с собой об одном маленьком начале и назначь ему время.", "Что помогло начать в назначенный день?"),
    ),
    2: (
        ("Перед совместной задачей уточни, какой результат устроит каждого.", "Где ваши ожидания совпали?"),
        ("В одном разговоре перескажи услышанное и уточни, правильно ли понял.", "Что выяснилось после уточнения?"),
    ),
    3: (
        ("Объясни одну сложную мысль тремя простыми предложениями.", "Какое предложение передаёт её лучше всего?"),
        ("Выбери один незаконченный текст или рисунок и выдели 15 минут на продолжение.", "Какая форма идеи тебе подошла?"),
    ),
    4: (
        ("Составь короткий список для одной повторяющейся задачи и используй его дважды.", "Что удалось перестать держать в голове?"),
        ("Разбери один рабочий уголок или папку и выбери постоянное место для нужного.", "Стало ли проще найти главное?"),
    ),
    5: (
        ("Попробуй один необычный маршрут к знакомой цели и отметь затраченное время.", "Что стоит сохранить из нового подхода?"),
        ("Измени одну деталь привычного процесса на три попытки.", "Как изменился результат при прочих равных?"),
    ),
    6: (
        ("Выбери одну обязанность и оговори, кто и когда может её разделить с тобой.", "Как это отразилось на нагрузке?"),
        ("Спроси близкого, какая небольшая помощь ему нужна на этой неделе.", "Совпал ли его ответ с твоим предположением?"),
    ),
    7: (
        ("Три вечера подряд записывай, что помогло сосредоточиться и что отвлекло.", "Какую закономерность удалось заметить?"),
        ("Дай себе пять минут и запиши три факта о ситуации, которую хочется прояснить.", "На какой факт ты можешь опереться следующим?"),
    ),
    8: (
        ("Запиши две задачи и оцени для каждой минимальные затраты времени.", "Какой выбор дал заметный результат при посильной нагрузке?"),
        ("Сверь одну стартовую оценку со временем, реально потраченным на задачу.", "Что учтёшь в следующей оценке?"),
    ),
    9: (
        ("Сделай короткий итог одного завершённого дела и сохрани один полезный вывод.", "Что хочется повторить в следующий раз?"),
        ("Выбери одно обещание, которое пора пересмотреть, и запиши решение.", "Что изменилось после того, как ты прояснил обязательства?"),
    ),
}
MASTER_THEMES = {11: "Внимание к нюансам", 22: "От замысла к плану", 33: "Поддержка через пример"}
DAY_PRACTICES = {
    1: ("Выбери одно дело, к которому трудно подступиться. Поставь таймер на пять минут и сделай первый шаг.",
        "Что помогло начать за эти пять минут?"),
    2: ("Уточни у участника общего дела, кто и к какому сроку делает следующий шаг. Запиши договорённость.",
        "Что стало определённее после разговора?"),
    3: ("Перескажи одну мысль тремя короткими фразами. Проверь, передаёт ли первая фраза главное.",
        "Какую фразу стоит оставить?"),
    4: ("Для ближайшей рутинной задачи запиши три шага по порядку и пройди по списку один раз.",
        "Какой шаг список помог не пропустить?"),
    5: ("Попробуй изменить одну деталь знакомого процесса. Сравни, сколько заняла эта попытка и обычная.",
        "Какую деталь стоит проверить ещё раз?"),
    6: ("Спроси человека рядом, какая небольшая помощь была бы кстати сегодня. Уточни, успеешь ли её дать.",
        "Что оказалось нужнее, чем ты предполагал?"),
    7: ("Запиши о текущей ситуации один наблюдаемый факт и одно своё предположение.",
        "Как можно проверить предположение?"),
    8: ("До начала одной задачи запиши оценку в минутах. После запиши фактическое время.",
        "Что учтёшь в следующей оценке?"),
    9: ("Выбери одно почти готовое дело и запиши, какое действие будет означать, что оно закрыто.",
        "Что можно снять со списка после этого действия?"),
}
PAIR_QUESTIONS = {
    1: ("Какое общее дело хочется начать с самого простого шага?",
        "Как рассказать о своей идее и предложить её попробовать?",
        "Какую инициативу хочется взять и где пригодится помощь?"),
    2: ("Как распределить одну задачу, чтобы обоим было удобно?",
        "Какой результат общей задачи устроит каждого?",
        "Что можно сделать вместе, чтобы уменьшить нагрузку?"),
    3: ("Какую мысль хочется объяснить на конкретном примере?",
        "О чём хочется рассказать и какую реакцию важно услышать?",
        "Какую просьбу получится выразить одним предложением?"),
    4: ("Какую регулярную договорённость стоит записать в календарь?",
        "Какое повторяющееся дело удобнее делать в заранее выбранный день?",
        "Как сделать одну бытовую договорённость понятной обоим?"),
    5: ("Что хочется попробовать по-другому хотя бы один раз?",
        "Какой маленький эксперимент можно устроить в обычный день?",
        "Как изменить привычный план и потом сравнить ощущения?"),
    6: ("О какой конкретной помощи хочется попросить?",
        "Как показать внимание так, чтобы его заметили?",
        "Как узнать, какая помощь сейчас пригодится другому?"),
    7: ("Что в ваших разговорах хочется уточнить на одном примере?",
        "Какая деталь прошлого разговора прояснилась после паузы?",
        "Какой вопрос поможет сверить ваши впечатления об одном событии?"),
    8: ("Сколько времени или сил готовы вложить в общее дело?",
        "Как понять, что задача выполнима при вашей нагрузке?",
        "Какой результат будет соразмерен общим усилиям?"),
    9: ("Какую общую договорённость пора завершить или пересмотреть?",
        "Какой вывод хочется сохранить из общего завершённого дела?",
        "Какое обещание стоит уточнить перед следующим месяцем?"),
}
REPORT_EXERCISES = {
    "career_report": (
        "Малая проба рабочей роли",
        "Возьми одно типичное задание интересной роли. Заранее задай лимит времени и попроси отзыв "
        "по одному наблюдаемому критерию. На следующей неделе сравни с другой ролью.",
    ),
    "finance_report": (
        "Недельное наблюдение за расходами",
        "Отметь одну категорию расходов и семь дней записывай только фактические траты. "
        "Перед пересмотром сверь итог со своей стартовой оценкой.",
    ),
    "relationship_report": (
        "Одна договорённость на неделю",
        "Выбери один бытовой вопрос и сформулируй просьбу от первого лица. "
        "Через семь дней проверь, поняли ли вы одинаково, о чём договорились.",
    ),
    "child_report": (
        "Наблюдение для взрослого",
        "Отметь три ситуации, в которых ребёнок сам выбрал занятие. "
        "Запиши, что помогло ему включиться, и попробуй повторить одно условие.",
    ),
    "solar_year_report": (
        "Проверка квартального плана",
        "Выбери одну цель на квартал, укажи первый шаг и дату пересмотра. "
        "Назови наблюдаемый результат, по которому оценишь этот шаг.",
    ),
    "vip_all_reports": (
        "Один приоритет на неделю",
        "Запиши по одному шагу для работы и отношений. Выбери один из них на ближайшую неделю, "
        "назначь дату проверки и отметь, что получилось на практике.",
    ),
}


def _reduce(number: int, *, preserve_masters: bool = False) -> int:
    """Складывает цифры, сохраняя мастер-числа при расчёте жизненного пути."""
    while number > 9 and not (preserve_masters and number in MASTER_NUMBERS):
        number = sum(int(digit) for digit in str(number))
    return number


def _cycle_formula(parts: tuple[int, ...], total: int, reduced: int) -> str:
    """Показывает исходные числа, их сумму и итог сведения."""
    formula = " + ".join(map(str, parts)) + f" = {total}"
    return f"{formula} → {reduced}" if total != reduced else formula


def _number_with_formula(*parts: int) -> tuple[int, str]:
    """Возвращает число периода и видимый читателю расчёт."""
    total = sum(parts)
    number = _reduce(total)
    return number, _cycle_formula(parts, total, number)


def _personal_year_practice(birth_date: date, year: int) -> dict:
    """Связывает формулу конкретного года с шагом и вопросом для сверки."""
    number, formula = _number_with_formula(birth_date.day, birth_date.month, year)
    theme, action, evidence, question = YEAR_PRACTICES[number]
    return {"year": year, "number": number, "formula": formula, "theme": theme,
            "action": action, "evidence": evidence, "question": question}


def personal_year_cycle(birth_date: date, reference_year: int) -> dict:
    """Выстраивает последовательность от 1 до 9 вокруг календарного года анкеты."""
    number, _ = _number_with_formula(birth_date.day, birth_date.month, reference_year)
    start = reference_year - number + 1
    end = start + 8
    years = [
        _personal_year_practice(birth_date, year)
        for year in range(max(start, birth_date.year), min(end, date.max.year) + 1)
    ]
    next_cycle = _personal_year_practice(birth_date, end + 1) if reference_year == end < date.max.year else None
    return {"reference_year": reference_year, "start_year": start, "end_year": end, "years": years, "next_cycle": next_cycle}


def personal_practice_zone(zone: str | None) -> ZoneInfo | timezone:
    """Использует UTC, когда в анкете нет действующего часового пояса."""
    try:
        return ZoneInfo(zone or "UTC")
    except (ValueError, ZoneInfoNotFoundError):
        return UTC


def personal_month_practice(birth_date: date, year: int, month: int, *, practice_offset: int = 0) -> dict:
    """Считает одну месячную практику по тем же правилам, что и годовой план."""
    personal_year, year_formula = _number_with_formula(birth_date.day, birth_date.month, year)
    personal_month, month_formula = _number_with_formula(personal_year, month)
    theme, action, question = PRACTICES[personal_month]
    variant = (year * 12 + month - 1 + practice_offset) % 3
    if variant:
        action, question = PRACTICE_VARIANTS[personal_month][variant - 1]
    return {
        "period": f"{year:04d}-{month:02d}", "label": f"{MONTH_NAMES[month - 1]} {year}",
        "year_number": personal_year, "number": personal_month, "theme": theme,
        "year_formula": year_formula, "formula": month_formula,
        "action": action, "question": question,
    }


def recent_day_practices(birth_date: date, zone: str | None, *, now: datetime | None = None) -> dict:
    """Рассчитывает практики с сегодняшнего дня и за шесть предыдущих дней в поясе анкеты."""
    local_zone = personal_practice_zone(zone)
    today = (now or datetime.now(UTC)).astimezone(local_zone).date()
    days = []
    for offset in range(7):
        day = today - timedelta(days=offset)
        if day < birth_date:
            break
        personal_year, year_formula = _number_with_formula(birth_date.day, birth_date.month, day.year)
        personal_month, month_formula = _number_with_formula(personal_year, day.month)
        number, formula = _number_with_formula(personal_month, day.day)
        action, question = DAY_PRACTICES[number]
        days.append({
            "day": day.isoformat(), "number": number, "theme": PRACTICES[number][0],
            "year_formula": year_formula, "month_formula": month_formula, "formula": formula,
            "action": action, "question": question,
        })
    return {"timezone": str(local_zone), "days": days}


def numerology_snapshot(
    birth_date: date | str | None,
    zone: str | None,
    *,
    product_code: str | None = None,
    now: datetime | None = None,
    practice_offset: int = 0,
    month_count: int | None = None,
) -> dict | None:
    """Сохраняет число дня рождения, жизненный путь и месяцы по часовому поясу анкеты."""
    if isinstance(birth_date, str):
        try:
            birth_date = parse_birth_date(birth_date)
        except ValueError:
            return None
    if not isinstance(birth_date, date):
        return None
    if isinstance(birth_date, datetime):
        birth_date = birth_date.date()
    local_zone = personal_practice_zone(zone)
    today = (now or datetime.now(UTC)).astimezone(local_zone).date()
    if birth_date > today:
        return None

    parts = tuple(_reduce(part, preserve_masters=True) for part in (birth_date.day, birth_date.month, birth_date.year))
    total = sum(parts)
    life_path = _reduce(total, preserve_masters=True)
    formula = _cycle_formula(parts, total, life_path)
    theme = MASTER_THEMES[life_path] if life_path in MASTER_NUMBERS else PRACTICES[life_path][0]

    cycles = []
    count = month_count if month_count is not None else (REPORT_PDF_MONTH_COUNT if product_code in REPORT_EXERCISES else 1)
    for advance in range(count):
        month_ordinal = today.year * 12 + today.month - 1 + advance
        year, month_index = divmod(month_ordinal, 12)
        cycles.append(personal_month_practice(birth_date, year, month_index + 1, practice_offset=practice_offset))
    exercise = REPORT_EXERCISES.get(product_code)
    birthday_theme, birthday_practice = BIRTHDAY_PRACTICES[birth_date.day]
    return {
        "life_path": life_path, "life_theme": theme, "formula": formula,
        "birthday": {"number": birth_date.day, "theme": birthday_theme, "practice": birthday_practice},
        **({"year_cycle": personal_year_cycle(birth_date, today.year)} if product_code in YEAR_CYCLE_PRODUCTS else {}),
        "months": cycles, "timezone": str(local_zone),
        "exercise": {"title": exercise[0], "text": exercise[1]} if exercise else None,
    }


def personal_month_plan(
    birth_date: date, zone: str | None, period: str | None = None,
    *, now: datetime | None = None,
) -> tuple[str, list[dict]]:
    """Возвращает текущий месяц и практики, включая открытый исторический период."""
    snapshot = numerology_snapshot(birth_date, zone, now=now, month_count=REPORT_YEAR_MONTH_COUNT)
    if snapshot is None:
        raise ValueError("Проверь дату рождения в анкете.")
    months = snapshot["months"]
    current = months[0]["period"]
    if period is not None:
        if not birth_date.isoformat()[:7] <= period <= months[-1]["period"]:
            raise ValueError("Для этой анкеты нет практики на выбранный месяц.")
        if period < current:
            year, month = map(int, period.split("-"))
            months = [personal_month_practice(birth_date, year, month), *months]
    return current, months


def month_review_day(period: str) -> date:
    """Возвращает последний календарный день выбранного месяца."""
    year, month = map(int, period.split("-"))
    return date(year, month, monthrange(year, month)[1])


def _pair_month(entry: dict) -> dict:
    """Подбирает вопрос участника пары по числу его личного месяца."""
    number = entry["number"]
    variant = (int(entry["period"][-2:]) - 1) % 3
    return {
        "number": number, "theme": entry["theme"], "question": PAIR_QUESTIONS[number][variant],
        "formula": entry["formula"], "year_formula": entry["year_formula"],
        **({"year_from_snapshot": True} if entry.get("year_from_snapshot") else {}),
    }


def following_month_ordinals(published: object) -> list[tuple[int, int]]:
    """Проверяет три исходных периода и возвращает ещё девять пар года и индекса месяца."""
    if not isinstance(published, list) or len(published) != REPORT_PDF_MONTH_COUNT:
        return []
    try:
        start = date.fromisoformat(published[0]["period"] + "-01")
        ordinal = start.year * 12 + start.month - 1
        for i, month in enumerate(published):
            year, index = divmod(ordinal + i, 12)
            if month["period"] != f"{year:04d}-{index + 1:02d}":
                return []
        if (ordinal + REPORT_YEAR_MONTH_COUNT - 1) // 12 > 9999:
            return []
    except (KeyError, TypeError, ValueError):
        return []
    return [divmod(ordinal + offset, 12) for offset in range(REPORT_PDF_MONTH_COUNT, REPORT_YEAR_MONTH_COUNT)]


def saved_report_year_formulas(months: list[dict], *, participant: str | None = None) -> dict[int, str]:
    """Берёт опубликованные формулы года из исходных месяцев одного участника."""
    formulas = {}
    for month in months:
        source = month.get(participant) if participant else month
        if isinstance(source, dict) and not source.get("year_from_snapshot"):
            formula = source.get("year_formula")
            if isinstance(formula, str) and formula.strip():
                formulas.setdefault(int(month["period"][:4]), formula)
    return formulas


def personal_month_from_year(
    first: dict, first_year: int, year: int, index: int, *, published_formula: str | None = None,
) -> dict:
    """Считает число месяца по сохранённому числу личного года, без даты рождения."""
    # Сведение до одной цифры сохраняет остаток по модулю 9. Новый год прибавляет один.
    year_number, year_formula = _number_with_formula(first["year_number"], year - first_year)
    number, formula = _number_with_formula(year_number, index + 1)
    original_formula = published_formula or (first.get("year_formula") if year == first_year else None)
    return {
        "period": f"{year:04d}-{index + 1:02d}", "label": f"{MONTH_NAMES[index]} {year}",
        "year_number": year_number, "number": number, "theme": PRACTICES[number][0], "formula": formula,
        "year_formula": original_formula or year_formula,
        **({"year_from_snapshot": True} if not original_formula else {}),
    }


def pair_following_months(numbers: dict) -> list[dict]:
    """Продолжает прежний план из трёх месяцев без обращения к анкетам."""
    published = numbers.get("months")
    following = following_month_ordinals(published)
    participants = (numbers.get("first"), numbers.get("second"))
    if not following or any(not isinstance(person, dict) or type(person.get("year_number")) is not int
                            or not 1 <= person["year_number"] <= 9 for person in participants):
        return []

    first_year = int(published[0]["period"][:4])
    formulas = [saved_report_year_formulas(published, participant=side) for side in ("first", "second")]
    result = []
    for year, index in following:
        first, second = [
            personal_month_from_year(person, first_year, year, index, published_formula=source.get(year))
            for person, source in zip(participants, formulas, strict=True)
        ]
        result.append({"period": first["period"], "label": first["label"],
                       "first": _pair_month(first), "second": _pair_month(second)})
    return result


def pair_numerology_snapshot(
    first_birth: date | str | None, second_birth: date | str | None, zone: str | None,
    *, now: datetime | None = None,
) -> dict | None:
    """Сохраняет двенадцать месяцев с исходными формулами обеих анкет."""
    reference = now or datetime.now(UTC)
    options = {"now": reference, "month_count": REPORT_YEAR_MONTH_COUNT}
    first = numerology_snapshot(first_birth, zone, **options)
    second = numerology_snapshot(second_birth, zone, **options)
    if not first or not second:
        return None

    def person(numbers: dict) -> dict:
        """Оставляет расчёт жизненного пути и личного года."""
        return {
            "life_path": numbers["life_path"], "life_theme": numbers["life_theme"],
            "birthday": numbers["birthday"],
            "formula": numbers["formula"], "year_number": numbers["months"][0]["year_number"],
            "year_formula": numbers["months"][0]["year_formula"],
        }

    months = [
        {"period": a["period"], "label": a["label"], "first": _pair_month(a), "second": _pair_month(b)}
        for a, b in zip(first["months"], second["months"], strict=True)
    ]
    return {
        "first": person(first),
        "second": person(second),
        "birthday_practice": list(PAIR_BIRTHDAY_PRACTICE),
        "timezone": str(personal_practice_zone(zone)),
        "months": months[:REPORT_PDF_MONTH_COUNT],
        "following_months": months[REPORT_PDF_MONTH_COUNT:],
    }
