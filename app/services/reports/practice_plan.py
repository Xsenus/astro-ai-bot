"""Готовит тематический план действий с результатом для дневника."""

from datetime import date

from app.services.astro.ephemeris import DATE_ONLY_MODE
from app.services.astro.interpretation import SIGN_PRACTICES, SOLAR_HOUSE_FOCUSES
from app.services.reports.career import CAREER_PRODUCT, CAREER_WEEKS
from app.services.reports.finance_focus import FINANCE_FOCUS_BY_POINT, FINANCE_FOCUS_PLANS, FINANCE_PRODUCT, date_only_spending_rule, finance_trial_event

PLANS = {
    CAREER_PRODUCT: CAREER_WEEKS,
    "finance_report": (
        ("Одна категория",
         "Выбери повседневную категорию расходов. До начала недели запиши оценку, затем семь дней отмечай фактические траты.",
         "Категория, ожидаемая сумма и сумма по записям."),
        ("Один эксперимент",
         "Выбери одну управляемую трату из журнала и попробуй изменить только её. Например, составь список перед покупкой.",
         "Какое правило попробовал и сколько раз оно пригодилось."),
        ("Сверка",
         "Сравни две сопоставимые недели. Отдельно отметь разовые расходы и оцени, насколько новый режим удобен.",
         "Что изменилось в сумме и сколько усилий занял эксперимент."),
        ("Решение на месяц",
         "Реши, оставить правило, упростить его или вернуться к прежнему режиму. Назначь дату следующей проверки.",
         "Одно решение, его причина и дата пересмотра."),
    ),
    "relationship_report": (
        ("Одна ситуация",
         "Запиши конкретный разговор. Рядом с тем, что реально сказали или сделали, отметь свою реакцию.",
         "Фраза или действие и то, что ты почувствовал в тот момент."),
        ("Одна просьба",
         "Сформулируй небольшую просьбу с понятным временем или действием. Выбери спокойный момент, чтобы её озвучить.",
         "Как прозвучала просьба и что собеседник понял из неё."),
        ("Граница и альтернатива",
         "Запиши, в чём ты готов участвовать и какой вариант подходит, если первая просьба неудобна.",
         "Одна ясная граница и одна посильная альтернатива."),
        ("Пересмотр",
         "Вернись к исходному разговору и отметь, что повторилось. Выбери один способ разговора для следующего месяца.",
         "Какой способ общения стоит повторить и по какому признаку это видно."),
    ),
    "child_report": (
        ("Три наблюдения",
         "Взрослому стоит записать три ситуации, в которых ребёнок сам выбрал занятие. Отметь обстановку и доступные материалы.",
         "Три коротких описания того, что ребёнок делал по собственной инициативе."),
        ("Одно условие",
         "Выбери одно изменение обстановки. Попробуй оставить больше времени, меньше шума или более доступные материалы.",
         "Какое условие изменилось и сколько раз его удалось повторить."),
        ("Сопоставление",
         "Посмотри, по-разному ли ребёнок включался в похожие занятия. Учитывай обстановку, время дня и настроение.",
         "Два сопоставимых эпизода и заметное различие между ними."),
        ("Выбор поддержки",
         "Предложи ребёнку два подходящих варианта занятия. Оставь на следующую неделю один способ поддержки.",
         "Какой вариант выбрал ребёнок и что взрослый готов повторить."),
    ),
    "solar_year_report": (
        ("Квартальный приоритет",
         "Выбери один приоритет из квартального разбора. Опиши результат, который можно увидеть или показать.",
         "Приоритет, наблюдаемый результат и дата проверки."),
        ("Первая проба",
         "Выдели 20 минут на самый маленький шаг. Проверь, что нужно подготовить, прежде чем тратить больше времени.",
         "Что успел сделать и какое условие помогло начать."),
        ("Проверка нагрузки",
         "Сопоставь план с реальным временем и обязательствами. При необходимости сократи один шаг.",
         "Сколько времени ушло и какой размер шага оказался посильным."),
        ("Дата пересмотра",
         "Сверь результат с тем, что записал в первую неделю. Назначь следующую дату проверки квартальной цели.",
         "Что продолжить, что изменить и когда проверить ещё раз."),
    ),
    "vip_all_reports": (
        ("Деньги и работа",
         "По финансовому разделу выбери один вопрос для проверки. Собери несколько фактов о расходах, времени или договорённостях.",
         "Один вывод, который подтверждается записями, и один вопрос, который остался."),
        ("Отношения",
         "Выбери одну просьбу из разбора отношений и обсуди её в спокойный момент.",
         "О чём удалось договориться и какое слово или пример помогли прояснить просьбу."),
        ("Годовой приоритет",
         "Возьми один ближайший приоритет из соляра. Сверь его с реальной нагрузкой и запланируй один выполнимый шаг.",
         "Шаг, свободное время на него и условие пересмотра."),
        ("Общий план на две недели",
         "Выбери один шаг к годовой цели. Реши, сколько времени и денег можно выделить, с кем нужно договориться и когда проверить результат.",
         "Один выполнимый шаг, предел времени и расходов, договорённость и дата сверки с наблюдаемым результатом."),
    ),
}

PAIR_PLAN = (
    ("Два взгляда",
     "Если оба готовы, отдельно запишите по одному недавнему эпизоду, в котором почувствовали поддержку. Обменяйтесь примерами.",
     "Два примера поведения, которое помогло каждому."),
    ("Одна общая задача",
     "Выберите небольшой бытовой вопрос. Пусть каждый объяснит, какой результат ему подойдёт.",
     "Где ожидания совпали и что ещё нужно уточнить."),
    ("Пробная договорённость",
     "Договоритесь об одном действии на неделю. Уточните, кто берёт следующий шаг и когда к нему вернуться.",
     "Действие, ответственный и дата совместной проверки."),
    ("Совместный пересмотр",
     "Спросите друг друга, что сработало и что было неудобно. Вместе решите, повторять ли договорённость.",
     "Что сохранить, что изменить и какая следующая дата подойдёт обоим."),
)


FINANCE_TRIALS = {
    "Венера": (
        "Повторяющиеся траты",
        "Выбери одну повторяющуюся покупку. Неделю записывай её стоимость и отмечай, успел ли воспользоваться тем, что купил.",
        "Перед следующей такой покупкой проверь, что уже есть дома. Запиши, в каких случаях список помог спокойно выбрать.",
        "Число покупок, которые пригодились, и время на проверку списка.",
    ),
    "Меркурий": (
        "Условия работы",
        "Выбери повторяющуюся рабочую задачу. Запиши, что было оговорено о результате и сроке и что пришлось уточнять по ходу.",
        "Перед следующей похожей задачей письменно уточни результат и срок. Сохрани одну короткую формулировку для повторения.",
        "Число уточнений после старта задачи и самая понятная формулировка.",
    ),
    "Юпитер": (
        "Проверка рабочей идеи",
        "Опиши одну рабочую идею в двух предложениях. Запиши, кому она может пригодиться и какой вопрос поможет проверить это.",
        "Покажи идею двум людям, знакомым с задачей. Спроси, в каком случае им пригодился бы такой результат.",
        "Два ответа и одно изменение, которое они подсказали.",
    ),
    "Сатурн": (
        "Объём обязательств",
        "Выбери повторяющуюся задачу. В течение недели записывай запланированное и фактическое время на неё.",
        "Уточни объём следующей похожей задачи. Выдели время на неё и запиши, какую часть легко отложить при перегрузке.",
        "Запланированное и фактическое время, плюс одно решение о границе нагрузки.",
    ),
}

_CALENDAR_MEASUREMENT_RESULTS = {
    "spending": (
        "Категория, сумма и число покупок за обычные семь дней.",
        "Что изменил, сумма и число покупок за семь дней по той же категории.",
        "Разница в сумме и числе покупок, разовые траты и что могло повлиять на результат.",
    ),
    "work": (
        "Оговорённый результат, фактическое время работы и число уточнений.",
        "Что удалось согласовать, фактическое время и число уточнений во второй задаче.",
        "Время и число уточнений в двух похожих задачах, плюс возможное объяснение разницы.",
    ),
    "income": (
        "Сколько человек ответили и сколько из них показали заранее выбранный признак интереса.",
        "Одна правка к предложению и какой признак интереса будешь считать в обеих группах.",
        "Сколько человек ответили и сколько проявили интерес после правки. Сравни доли двух похожих групп.",
    ),
}


def _finance_event_basis(event: dict) -> str:
    """Подписывает дату и аспект, использованные при выборе проверки."""
    local_day = date.fromisoformat(event["local_date"]).strftime("%d.%m.%Y")
    return f"Календарь {local_day} · {event['transit']} к натальной точке {event['natal']}, {event['aspect']}"


def _finance_trial(event: dict) -> tuple[dict[str, str], dict[str, str]]:
    """Восстанавливает две исходные недели проверки для VIP и прежних планов."""
    title, baseline, action, result = FINANCE_TRIALS[event["natal"]]
    basis = _finance_event_basis(event)
    return (
        {"title": title, "action": baseline, "result": "Исходные наблюдения и один вопрос для проверки.", "basis": basis},
        {"title": "Одна проба", "action": action, "result": result},
    )


def _natal_practice(snapshot: dict, theme: str, result: str) -> dict[str, str]:
    """Выбирает действие по устойчивому или точно рассчитанному знаку Меркурия."""
    mercury = snapshot.get("natal", {}).get("positions", {}).get("Меркурий", {})
    sign = mercury.get("sign")
    action = SIGN_PRACTICES[theme].get(sign)
    if not action:
        return {}
    return {"basis": f"Карта рождения · Меркурий в знаке «{sign}»", "action": action, "result": result}


def _solar_practice(snapshot: dict) -> dict[str, str]:
    """Привязывает проверку квартала к дому Солнца в выбранном соляре."""
    house = snapshot.get("solar", {}).get("positions", {}).get("Солнце", {}).get("house")
    if not house:
        return {}
    theme = SOLAR_HOUSE_FOCUSES[house - 1]
    return {
        "basis": f"Карта соляра · Солнце, дом {house}",
        "action": f"Выбери одну задачу на квартал по теме «{theme}». Опиши результат, который можно показать, и назначь дату проверки.",
        "result": "Задача, наблюдаемый результат и дата сверки.",
    }


def _pair_practice(comparison: dict) -> dict[str, str]:
    """Берёт первый вопрос и проверяемое сопоставление из двух карт."""
    if practices := comparison.get("practices"):
        first = practices[0]
        return {
            "basis": f"Две карты · {first['basis']}",
            "action": f"{first['situation']} {first['question']}",
            "result": first["result"],
        }
    questions = comparison.get("questions")
    if not questions:
        return {}
    if comparison["partial"]:
        row = comparison["signs"][0]
        basis = f"Две карты · {row['body']} в знаках «{row['first']}» и «{row['second']}»"
    else:
        row = comparison["aspects"][0]
        basis = f"Две карты · {row['first']} первой карты и {row['second']} второй, {row['type']}"
    return {
        "basis": basis,
        "action": f"Возьмите один недавний эпизод и по очереди ответьте на вопрос. {questions[0]}",
        "result": "По одному ответу каждого и небольшое действие, которое оба готовы попробовать.",
    }


def saved_practice_steps(raw: object) -> list[dict[str, str]]:
    """Читает четыре недели в том виде, в котором они сохранены с отчётом."""
    fields = ("title", "action", "result")
    if not isinstance(raw, list) or len(raw) != 4 or not all(
        isinstance(step, dict) and all(isinstance(step.get(key), str) for key in fields) for step in raw
    ):
        return []
    return [{key: step[key] for key in (*fields, "basis") if isinstance(step.get(key), str)} for step in raw]


def practice_plan(
    product_code: str, *, snapshot: dict | None = None, paired: bool = False,
) -> list[dict[str, str]]:
    """Собирает четыре шага и подставляет связанные с ними результаты расчёта."""
    finance_trial = (snapshot or {}).get("finance_trial") if product_code == FINANCE_PRODUCT else None
    finance_event = finance_trial_event(snapshot) if (
        snapshot and not finance_trial and product_code in (FINANCE_PRODUCT, "vip_all_reports")
    ) else None
    finance_focus = (snapshot or {}).get("finance_focus") if product_code == FINANCE_PRODUCT else None
    focus_steps = FINANCE_FOCUS_PLANS.get(finance_focus["code"]) if finance_focus else None
    date_only = product_code == FINANCE_PRODUCT and (snapshot or {}).get("mode") == DATE_ONLY_MODE and not finance_focus
    spending_rule = date_only_spending_rule(snapshot) if date_only else None
    calendar_steps = None
    if finance_trial and finance_trial["source"] == "calendar":
        worksheet_focus = finance_trial["focus"]
        calendar_steps = FINANCE_FOCUS_PLANS.get(worksheet_focus)
    elif finance_event and product_code == FINANCE_PRODUCT:
        worksheet_focus = (snapshot.get("finance_worksheet") or {}).get("focus")
        if worksheet_focus == FINANCE_FOCUS_BY_POINT[finance_event["natal"]]:
            calendar_steps = FINANCE_FOCUS_PLANS[worksheet_focus]
    steps = PAIR_PLAN if paired and product_code == "relationship_report" else PLANS.get(product_code, ())
    if focus_steps:
        steps = focus_steps
    elif finance_trial:
        steps = FINANCE_FOCUS_PLANS.get(finance_trial["focus"], steps)
    elif date_only:
        steps = FINANCE_FOCUS_PLANS["spending"]
    elif calendar_steps:
        steps = calendar_steps
    plan = [
        {"title": title, "action": action, "result": result}
        for title, action, result in steps
    ]
    if not plan or not snapshot:
        return plan

    if focus_steps:
        plan[0]["basis"] = f"Выбранная задача · {finance_focus['label']}"
        return plan

    if spending_rule and (not finance_trial or finance_trial["focus"] == "spending"):
        sign, rule = spending_rule
        plan[0]["basis"] = f"Карта по дате рождения · Венера в знаке «{sign}»"
        plan[0]["action"] += f" Во второй неделе проверь одно правило. {rule}"
        plan[0]["result"] = "Категория, сумма и число покупок за обычную неделю."
        plan[1]["action"] = f"{rule} Семь дней отмечай сумму и число покупок по той же категории."
        plan[1]["result"] = "Сумма и число покупок после изменения, сколько раз удалось применить правило."
    elif product_code == FINANCE_PRODUCT and (finance_event or calendar_steps):
        if calendar_steps:
            if finance_event:
                plan[0]["basis"] = _finance_event_basis(finance_event)
            for step, result in zip(plan, _CALENDAR_MEASUREMENT_RESULTS.get(worksheet_focus, ())):
                step["result"] = result
            if worksheet_focus == "income":
                plan[0]["action"] += " Покажи предложение нескольким людям из этой группы и задай всем один вопрос."
                plan[1]["action"] = "Выбери одну правку из ответов. Перед повторной пробой сохрани тот же вопрос и тот же признак интереса."
                plan[2]["action"] = "Покажи изменённое предложение другой похожей группе и задай тот же вопрос."
        else:
            plan[:2] = _finance_trial(finance_event)
            plan[2].update(
                action="Сопоставь исходную запись и новую пробу. Проверь, что ещё могло повлиять на результат.",
                result="Одно сравнимое наблюдение и что могло объяснить разницу.",
            )
            plan[3]["action"] = "Реши, повторить пробу, упростить её или выбрать другую. Назначь дату следующей проверки."
    if finance_trial:
        step = dict(finance_trial["step"])
        basis = step.get("basis")
        step["basis"] = f"Сохранённая проба · {basis}" if basis else "Сохранённая проба"
        plan[0] = step
        return plan
    if product_code == "relationship_report":
        plan[1].update(
            _pair_practice(snapshot.get("comparison", {})) if paired else
            _natal_practice(snapshot, "relationship", "Что помогло понять друг друга и какой шаг стоит повторить."),
        )
        if paired and (numbers := snapshot.get("pair_numerology")):
            month = numbers["months"][0]
            plan[2].update(
                title="Одна проба для двоих",
                basis=f"Личные месяцы · {month['label']} · {month['first']['number']} и {month['second']['number']}",
                action="Выберите месяц в разделе «Числа для двоих». Обсудите вопросы и назначьте один шаг и дату сверки.",
                result="Какой шаг попробовали и по какому признаку каждый понял, что он помог.",
            )
        if paired:
            plan[3].update(
                action="Вернитесь к одному согласованному действию и обсудите, как оно получилось у каждого.",
                result="Два наблюдения, одно уточнённое условие и дата следующей сверки.",
            )
    elif product_code == "child_report":
        if observations := snapshot.get("child_observations"):
            plan[0].update(
                title="Одна ситуация",
                action=(
                    f"{observations['situation']} Запишите два обычных эпизода. "
                    "Затем в двух похожих эпизодах измените одно условие. "
                    f"{observations['change']}"
                ),
                result=observations["observe"],
            )
            if label := observations.get("focus_label"):
                plan[0]["basis"] = f"Выбранная ситуация · {label}"
        plan[1].update(_natal_practice(
            snapshot, "child", "Какую помощь попробовал взрослый и что было видно по действиям ребёнка.",
        ))
        if observations and (followup := observations.get("followup")):
            plan[2].update(followup["trial"])
            plan[3].update(followup["review"])
    elif product_code == "solar_year_report":
        plan[0].update(_solar_practice(snapshot))
    elif product_code == "vip_all_reports":
        if finance_event:
            trial = _finance_trial(finance_event)
            plan[0].update(
                basis=trial[0]["basis"], action=trial[1]["action"], result=trial[1]["result"],
            )
        plan[1].update(_natal_practice(
            snapshot, "relationship", "Что удалось понять из ответа или поступка собеседника и что стоит повторить.",
        ))
        if annual_practice := _solar_practice(snapshot):
            plan[2].update(annual_practice)
            plan[3]["basis"] = annual_practice["basis"]
    return plan
