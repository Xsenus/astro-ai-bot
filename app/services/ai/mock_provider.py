"""Русский комментарий: модуль `app/services/ai/mock_provider.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any

from app.services.ai.base import AIGenerationResult, AIProvider, AIReportRequest, AIReportResponse
from app.services.astro.ephemeris import DATE_ONLY_MODE, EPHEMERIS_MODE, UNAVAILABLE_MODE
from app.services.astro.local_birth_time import format_utc_offset
from app.services.astro.interpretation import (
    MINI_CHART_BODIES, TRANSIT_QUESTIONS, aspect_practice, mini_observations, mini_week_trial,
    placement_practice, reflection_questions, solar_house_focus,
)
from app.services.reports.calculation_facts import moon_transition_description
from app.services.reports.career import CAREER_PRODUCT, CAREER_TITLE, career_chapters

PRODUCT_TITLES = {
    "free_mini_report": "Бесплатный мини-разбор",
    "finance_report": "Финансовый отчёт",
    CAREER_PRODUCT: CAREER_TITLE,
    "relationship_report": "Отчёт об отношениях",
    "child_report": "Детский гороскоп",
    "solar_year_report": "Соляр на год",
    "vip_all_reports": "VIP-пакет",
}

DISCLAIMER = (
    "Мягкий дисклеймер: этот отчёт создан для саморефлексии и бережной развлекательной аналитики. "
    "Он не заменяет консультацию врача, психолога, юриста, финансового консультанта или другого специалиста "
    "и не обещает гарантированных событий."
)

PRACTICE_CHAPTERS = {
    "finance_report": """## Разбор источников дохода
Возьми последние три месяца и выпиши по одному источнику дохода на строку. Для каждого укажи обычную сумму за месяц, сколько часов он занимает и насколько регулярно приходят деньги. Для разовых проектов отдельно отметь сезонность и просрочки. Если работаешь по найму, раздели оклад, переменные выплаты и подработки.

Затем выбери один источник, который помогает закрывать обязательные расходы, и один, где есть пространство для эксперимента. Пример: оклад даёт предсказуемость, а консультации дают больше выручки за час, но спрос нестабилен. В таком случае разумный тест — провести две консультации и сравнить затраты времени с ожиданиями.

## Таблица решений
- Сохранить. Что приносит устойчивый доход при посильной нагрузке? Запиши одно действие, которое защитит этот источник.
- Усилить. Какой навык уже ценят клиенты или коллеги? Найди два конкретных эпизода и выпиши, какую задачу ты помог решить.
- Проверить. Какую новую идею можно проверить без крупной траты? Задай предел времени или денег, который готов выделить на тест.

## Сценарии, которые стоит заметить
Если покупки чаще возникают после напряжённого дня, на неделю записывай повод, сумму и решение спустя сутки. Это покажет, где пауза меняет поведение. Если проблема в нерегулярном доходе, поставь рядом календарь обязательных расходов и даты ожидаемых поступлений, чтобы заранее увидеть разрыв.

Когда вариантов работы слишком много, оцени каждый по трём пунктам: предсказуемость дохода, нагрузка и интерес. Выбери один критерий, который сейчас особенно важен. При смене работы или заметном риске проверь расчёты на фактических цифрах и обсуди решение с профильным специалистом.

## Как оценить пробу
Перед первым шагом выбери один показатель, например часы, число откликов или оплаченные заявки. Сравни похожие задачи или недели. Учти усилия и прямые расходы. Если результату помогло другое изменение, запиши это отдельно и проверь наблюдение ещё раз на сопоставимом примере.""",
    "relationship_report": """## Сценарий разговора
Подготовь конкретный пример и начни с наблюдения. «Когда планы меняются в последний момент, мне трудно перестроиться. Можем заранее предупреждать друг друга?» Дай собеседнику время ответить. Затем договоритесь, какое маленькое изменение получится проверить на этой неделе.

Если хочется больше внимания, попробуй другую формулировку. «Я скучаю по времени вдвоём. Давай выберем один вечер на этой неделе и вместе решим, чем заняться?» Признак, что просьба понятна, — оба могут своими словами описать следующий шаг.

## Проверка договорённостей
1. Запиши один эпизод, свою реакцию и просьбу. Оставь место для версии другого человека.
2. Вместе выберите один шаг, который посилен обоим, и день короткой сверки.
3. Вернитесь к договорённости через неделю. Сравните, что оказалось удобным, что потребовало усилий и что стоит изменить.

Сверьте выводы с тем, что каждый рассказал о своём опыте, и с тем, что получилось на практике.""",
    "child_report": """## Дневник наблюдений
Запишите, что произошло, о чём ребёнок попросил или что сделал сам. Добавьте, что в этот момент изменил взрослый и заметил ли ребёнок разницу.

При желании ребёнок может добавить своё впечатление. Уточните, какую помощь ему хотелось бы получить в похожей ситуации.

## Как проверить способ поддержки
Обратите внимание, были ли условия похожими. Например, шум и усталость могут повлиять даже на привычное занятие. Решение о поддержке стоит сверить с тем, что ребёнок показывает или говорит о своём опыте. При устойчивых трудностях собранные записи можно обсудить с профильным специалистом.""",
    "solar_year_report": """## Рабочий лист на четыре квартала
1. Первый квартал. Запиши, что укрепляешь в повседневном ритме и от каких лишних обязательств освобождаешь время.
2. Второй квартал. Назови одну идею для небольшого эксперимента. Укажи дату проверки и предел нагрузки.
3. Третий квартал. Посмотри, что удалось повторить несколько раз. Определи один процесс, который стоит закрепить.
4. Четвёртый квартал. Отметь завершённые дела и выбери один приоритет, который перейдёт в следующий цикл.

## Пересмотр раз в месяц
Назначь 20 минут вечером одного и того же дня. Сверься с календарём и спроси себя, где на цели уходило больше времени и энергии, чем ты ожидал. Скорректируй один следующий шаг.""",
    "vip_all_reports": """## Общая карта действий
1. Деньги. Запиши рабочую гипотезу, время на проверку и показатель результата. Пример — два разговора с потенциальными клиентами, затем сравнение самых частых вопросов.
2. Отношения. Запиши ситуацию, конкретную просьбу и дату общей сверки. Пример — договориться, кто и когда предупреждает об изменении планов.
3. План года. Выбери одну квартальную дату из календаря. Запиши, какой текущий приоритет хочешь к ней проверить и сколько времени готов выделить.

Сопоставь три строки. Какой следующий шаг поддерживает две темы сразу? Если финансовый эксперимент требует дополнительного вечера, согласуй расписание с теми, кого оно касается, и проверь, что нагрузка укладывается в план квартала.

## Проверка через месяц
Зафиксируй результат финансового эксперимента по выбранному показателю. В отношениях обсуди, какое правило оказалось удобным для обеих сторон. В плане года выдели одно обязательство, которое стоит сократить. Выбери общий приоритет следующего месяца и назначь дату проверки.""",
}


class MockAIProvider(AIProvider):
    """Русский комментарий: класс `MockAIProvider` в `app/services/ai/mock_provider.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    provider_name = "mock"
    model = "local-astro-quality-v6"

    async def generate_text(self, system_prompt: str, user_prompt: str, metadata: dict[str, Any] | None = None) -> AIGenerationResult:
        """Русский комментарий: функция `generate_text` в `app/services/ai/mock_provider.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        metadata = metadata or {}
        product_code = str(metadata.get("product_code") or "free_mini_report")
        context = metadata.get("context") or {}
        profile = context.get("profile") or metadata.get("profile") or {}
        astro = context.get("astro") or metadata.get("astro") or {}
        text = self._build_report(product_code, profile, astro)
        input_tokens = self.estimate_tokens(system_prompt + "\n" + user_prompt)
        output_tokens = self.estimate_tokens(text)
        return AIGenerationResult(
            content_text=text,
            model=self.model,
            provider=self.provider_name,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cost_estimate=self.estimate_cost(input_tokens, output_tokens, self.model),
            raw_response={"mock": True, "product_code": product_code, "input_tokens": input_tokens, "output_tokens": output_tokens},
            finish_reason="stop",
        )

    async def generate_report(self, request: AIReportRequest) -> AIReportResponse:
        """Русский комментарий: функция `generate_report` в `app/services/ai/mock_provider.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        result = await self.generate_text(
            request.system_prompt,
            request.prompt,
            metadata={**request.metadata, "bot_id": request.bot_id, "product_code": request.product_code, "context": request.context},
        )
        return AIReportResponse(
            text=result.content_text,
            model=result.model,
            provider=result.provider,
            raw_payload=result.raw_response,
            input_tokens=result.input_tokens,
            output_tokens=result.output_tokens,
            cost_estimate=result.cost_estimate,
            finish_reason=result.finish_reason,
            prompt_input=request.prompt,
            prompt_output=result.content_text,
        )

    def estimate_cost(self, input_tokens: int, output_tokens: int, model: str) -> Decimal:
        """Русский комментарий: функция `estimate_cost` в `app/services/ai/mock_provider.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        return Decimal("0.000000")

    def _common(self, profile: dict[str, Any], astro: dict[str, Any]) -> dict[str, str]:
        """Русский комментарий: функция `_common` в `app/services/ai/mock_provider.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        name = str(profile.get("name") or astro.get("profile_name") or "Гость")
        chart = astro.get("chart", astro)
        is_demo = astro.get("calculation_mode") not in {EPHEMERIS_MODE, DATE_ONLY_MODE, UNAVAILABLE_MODE}
        sun = chart.get("sun_sign") or astro.get("sun_sign") or ("Лев" if is_demo else "")
        moon = chart.get("moon_sign") or astro.get("moon_sign") or ("Рыбы" if is_demo else "")
        asc = chart.get("ascendant") or astro.get("ascendant") or ("Весы" if is_demo else "")
        city = str(profile.get("birth_city") or (astro.get("input") or {}).get("birth_city") or "город рождения не указан")
        return {"name": name, "sun": sun, "moon": moon, "asc": asc, "city": city}

    def _build_report(self, product_code: str, profile: dict[str, Any], astro: dict[str, Any]) -> str:
        """Русский комментарий: функция `_build_report` в `app/services/ai/mock_provider.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        data = self._common(profile, astro)
        name, sun, moon, asc, city = data["name"], data["sun"], data["moon"], data["asc"], data["city"]
        purpose = (
            "Этот текст адресован взрослому, который заполнил анкету ребёнка."
            if product_code == "child_report"
            else "Используй разбор, чтобы заметить свои привычки и выбрать следующий шаг."
        )
        mode = astro.get("calculation_mode")
        if mode == EPHEMERIS_MODE:
            base_intro = (
                f"{name}, для места рождения «{city}» рассчитаны положения на момент рождения. "
                f"Солнце — {sun}, Луна — {moon}. Это астрономический расчёт. Практические главы "
                f"содержат вопросы и упражнения по теме отчёта. {purpose}"
            )
        elif mode == DATE_ONLY_MODE:
            base_intro = (
                f"{name}, в анкете указана дата рождения без точного времени. "
                f"Разбор включает устойчивые знаки за эти местные сутки. {purpose}"
            )
        elif mode == UNAVAILABLE_MODE:
            base_intro = f"{name}, положения пока не рассчитаны. {astro['calculation_message']} {purpose}"
        else:
            base_intro = (
                f"{name}, это демонстрационный разбор. В примере используются условные положения: "
                f"Солнце — {sun}, Луна — {moon}, асцендент — {asc}. "
                f"В анкете указан город {city}. {purpose}"
            )
        chart = astro.get("chart", {}) if mode in {EPHEMERIS_MODE, DATE_ONLY_MODE} else {}
        solar_chart = (astro.get("solar_return") or {}).get("chart", {}) if mode == EPHEMERIS_MODE else {}
        builders = {
            "finance_report": self._finance,
            CAREER_PRODUCT: self._career,
            "relationship_report": self._relationship,
            "child_report": self._child,
        }
        if product_code in builders:
            report = builders[product_code](base_intro, chart)
        elif product_code == "solar_year_report":
            report = self._solar(base_intro, solar_chart)
        elif product_code == "vip_all_reports":
            report = self._vip(base_intro, chart, solar_chart)
        else:
            report = self._mini(base_intro, chart)
        details = self.calculation_details(product_code, astro)
        practice = PRACTICE_CHAPTERS.get(product_code, "")
        if details or practice:
            body, _, disclaimer = report.rpartition("\n\n")
            report = "\n\n".join(part for part in (body, details, practice, disclaimer) if part)
        return report

    def calculation_details(self, product_code: str, astro: dict[str, Any]) -> str:
        """Выводит расчёт и его ограничения одинаково для локальных и внешних текстов."""
        if astro.get("calculation_mode") == EPHEMERIS_MODE:
            return self._calculated_sections(product_code, astro)
        if astro.get("calculation_mode") == DATE_ONLY_MODE:
            return self._date_only_sections(product_code, astro)
        return ""

    def _calculated_sections(self, product_code: str, astro: dict[str, Any]) -> str:
        """Показывает рассчитанные факты отдельно от вопросов для саморефлексии."""
        origin = astro["input"]
        chart = astro["chart"]
        mini = product_code == "free_mini_report"
        lines = [
            "## Положения на момент рождения",
            f"Источник расчёта — {astro['source']}. Часовой пояс — {origin['timezone']}. "
            "Долготы указаны в градусах тропического зодиака.",
        ]
        offset = origin.get("birth_utc_offset_seconds")
        if offset is not None:
            utc = datetime.fromisoformat(origin["birth_utc"])
            clock = utc.strftime("%H:%M:%S" if utc.second else "%H:%M")
            lines.append(f"В анкете выбрано смещение {format_utc_offset(offset)}. Момент рождения по UTC — {utc:%d.%m.%Y} в {clock}.")
        for label, item in chart["positions"].items():
            if mini and label not in MINI_CHART_BODIES:
                continue
            angle = (int(item["longitude"] * 100) / 100)
            boundary = ", рядом с границей знаков" if item["near_sign_boundary"] else ""
            house = f", дом {item['house']}" if not mini and "house" in item else ""
            lines.append(f"- {label} — {item['sign']}, {angle:.2f}°{house}{boundary}.")
        if chart.get("ascendant_position"):
            asc = chart["ascendant_position"]
            lines.append(f"- Асцендент — {asc['sign']}, {asc['longitude']:.2f}°.")
            if not mini:
                lines.extend(("", "## Дома целых знаков",
                              "Первый дом занимает весь знак асцендента. Каждый следующий дом занимает один знак."))
                lines.extend(f"- Дом {house['number']} — {house['sign']}." for house in chart["houses"])
        else:
            lines.extend(("", "Для расчёта асцендента и домов нужны координаты однозначно выбранного города."))
        if not mini and chart.get("aspects"):
            lines.extend(("", "## Натальные аспекты", "Ниже приведены ближайшие связи по угловому расстоянию."))
            lines.extend(
                f"- {item['first']} и {item['second']} — {item['type']}, орб {item['orb']:.2f}°."
                for item in chart["aspects"][:8]
            )
        lines.extend(self._reflection_lines(product_code, chart))
        solar = astro.get("solar_return")
        if solar:
            local = datetime.fromisoformat(solar["local_time"])
            offset = local.strftime("%z")
            city = solar.get("city")
            locality = f"Город для карты соляра — {city}." if city else "Карта соляра построена для города рождения."
            lines.extend((
                "", "## Солнечное возвращение",
                f"Начало цикла {solar['year']} — {local:%d.%m.%Y} в {local:%H:%M} "
                f"(UTC{offset[:3]}:{offset[3:]}, {solar['timezone']}). {locality}",
            ))
            solar_chart = solar["chart"]
            if solar_chart.get("ascendant"):
                lines.append(f"- Асцендент соляра — {solar_chart['ascendant']}.")
            lines.append(f"- Луна соляра — {solar_chart['moon_sign']}.")
        transits = astro.get("transits")
        if transits:
            day = date.fromisoformat(transits["date"])
            lines.extend(("", "## Транзиты на дату отчёта",
                          f"Положения на {day:%d.%m.%Y} в 00:00 UTC сопоставлены с натальной картой."))
            lines.extend(
                f"- {item['transit']} в транзите и {item['natal']} в натале — "
                f"{item['type']}, орб {item['orb']:.2f}°."
                for item in transits["aspects"]
            )
        if calendar := astro.get("transit_calendar"):
            lines.extend((
                "", "## Календарь транзитов соляра",
                f"Даты приведены по местному времени ({calendar['timezone']}). "
                "В каждом квартале отмечено до трёх точных угловых аспектов медленных планет к карте рождения. "
                "Их можно использовать как даты для сверки с собой.",
            ))
            for quarter in calendar["quarters"]:
                start = date.fromisoformat(quarter["start_date"])
                end = date.fromisoformat(quarter["end_date"])
                lines.extend(("", f"## Квартал {quarter['number']} · {start:%d.%m.%Y} — {end:%d.%m.%Y}"))
                if events := quarter["events"]:
                    for item in events:
                        day = date.fromisoformat(item["local_date"])
                        lines.append(
                            f"- {day:%d.%m.%Y} · {item['transit']} и натальная точка "
                            f"«{item['natal']}» — {item['type']} ({item['target_degrees']}°)."
                        )
                    lines.append(f"- Для размышления. {TRANSIT_QUESTIONS[events[0]['transit']]}")
                else:
                    lines.append("В выбранном наборе планет и точек за этот квартал нет точных аспектов.")
        return "\n".join(lines)

    def _date_only_sections(self, product_code: str, astro: dict[str, Any]) -> str:
        """Показывает устойчивые знаки с понятным указанием границ расчёта."""
        chart = astro["chart"]
        lines = [
            "## Карта по дате рождения",
            f"Источник расчёта — {astro['source']}. Часовой пояс — {astro['input']['timezone']}. "
            "Без точного времени в этом разделе указаны только уверенно определённые знаки.",
        ]
        lines.extend(f"- {name} — {item['sign']}." for name, item in chart["positions"].items())
        if chart["signs_uncertain"]:
            names = ", ".join(chart["signs_uncertain"])
            lines.extend(("", f"Для этих объектов знак или близость к его границе зависит от времени: {names}."))
        if product_code == "free_mini_report" and (transition := moon_transition_description(chart)):
            lines.extend(("", transition))
        lines.extend(("", "Для точных долгот, асцендента, домов, аспектов и расчёта соляра нужны часы и минуты рождения."))
        lines.extend(self._reflection_lines(product_code, chart))
        return "\n".join(lines)

    def _reflection_lines(self, product_code: str, chart: dict) -> list[str]:
        """Формирует общую рубрику символических вопросов по карте."""
        questions = reflection_questions(product_code, chart)
        lines = []
        if questions:
            lines.extend(("", "## Вопросы по карте",
                          "Эти вопросы используют символику карты как повод для наблюдений."))
            lines.extend(
                f"- {item['object']} — {item['sign']}. {item['topic'].capitalize()}. {item['question']}"
                for item in questions
            )
        return lines

    def _mini(self, intro: str, chart: dict) -> str:
        """Связывает рассчитанные положения с наблюдениями и недельной пробой."""
        observations = "\n".join(f"- {line}" for line in mini_observations(chart))
        return f"""## Короткое приветствие
{intro}

## 3 персональных инсайта
Сверь вопросы с тем, что уже происходило в твоих делах.
{observations}

## 2 сильные стороны
- Вспомни дело, которое удалось начать без долгой подготовки. Какой навык помог?
- Вспомни, когда удалось уточнить задачу или изменить условия и довести дело до результата. Что из этого можно повторить?

## 1 зона роста
Выбери дело, где на старте трудно перейти от размышления к действию. Возьми его для недельной пробы.

## Проба на 7 дней
{mini_week_trial(chart)}

## Мягкий CTA купить полный отчёт
Если нужно проверить денежную привычку, в «Финансах» есть вопросы по расходам и работе. В «Отношениях» есть сценарий разговора и даты сверок. «Соляр» помогает разложить годовую задачу по периодам, если известно точное время рождения.

{DISCLAIMER}"""

    def _career(self, intro: str, chart: dict) -> str:
        """Собирает локальный карьерный разбор и финальный блок о назначении отчёта."""
        return f"{career_chapters(intro, chart)}\n\n{DISCLAIMER}"

    def _finance(self, intro: str, chart: dict) -> str:
        """Связывает денежные главы с положениями из карты рождения."""
        spending = placement_practice(
            chart, "Венера", "money",
            exercise="Выбери одну привычную покупку. Используй {approach}, чтобы выяснить, насколько трата отвечает твоей текущей цели.",
        ) or (
            "Возьми три привычные траты за неделю и оцени, какую пользу каждая дала в реальной жизни."
        )
        work = placement_practice(chart, "Меркурий", "money") or (
            "Вспомни два рабочих эпизода, где твой вклад заметно помог. Спроси коллегу или клиента, что было полезным."
        )
        limits = placement_practice(
            chart, "Сатурн", "money",
            exercise="Укажи предел времени или расходов на рабочую пробу. Проверь, как вписать в этот предел {approach}.",
        ) or (
            "Перед рабочим экспериментом определи допустимую нагрузку и свой срок пересмотра решения."
        )
        formats = placement_practice(
            chart, "Юпитер", "money",
            exercise="Проверь {approach} в непривычном формате работы. Запиши, какую часть задач оказалось легче выполнить в этом формате.",
        ) or (
            "Сравни одну задачу, которую предпочитаешь делать самостоятельно, и одну, где легче работать в паре."
        )
        aspect = aspect_practice(chart, {
            "Меркурий": "рабочие решения", "Венера": "ценность и расходы",
            "Юпитер": "поиск новых вариантов", "Сатурн": "объём обязательств",
        })
        return f"""## Денежный стиль
{intro}

{spending}

## Сильные стороны в заработке
{work}

Чтобы проверить вывод, назови задачу, свой вклад и наблюдаемый результат. Сравни его с другим случаем, в котором использовал тот же навык.

## Риски в деньгах
{limits}

{aspect}

## Подходящие форматы работы
{formats}

Сравни форматы по одной и той же мерке. Запиши диапазон занятости, сколько зависит от других людей и где легче увидеть результат. Например, проект на фиксированный срок проще оценить по завершённым этапам, а регулярные консультации — по числу повторных обращений.

## Рекомендации
1. Выпиши обязательные расходы и доступное время на эксперимент.
2. Выбери один навык и опиши конкретную задачу, которую он помогает решить.
3. Назначь дату, когда сверишь ожидаемые часы с фактическими.

## Ближайший фокус
На две недели задай один показатель, на который можешь повлиять. Подойдут количество содержательных откликов или время от запроса до результата. Запиши исходную точку сегодня и сравни её с отметкой через две недели.

{DISCLAIMER}"""

    def _relationship(self, intro: str, chart: dict) -> str:
        """Подбирает практику для близости, поддержки, речи и границ."""
        care = placement_practice(chart, "Венера", "relationship") or (
            "Вспомни недавний жест заботы, который особенно хорошо запомнился. Запиши, что именно в нём было ценным."
        )
        needs = placement_practice(
            chart, "Луна", "relationship",
            exercise="Вспомни разговор, где тебе было спокойно. Подумай, как использовать {approach}, чтобы воссоздать одно удобное условие.",
        ) or (
            "Назови одно обстоятельство, в котором легче говорить о потребностях. Сверь его с конкретным эпизодом."
        )
        words = placement_practice(
            chart, "Меркурий", "relationship",
            exercise="Выбери небольшой вопрос для разговора и попробуй {approach}. Отметь, что помогло вам убедиться, что вы поняли друг друга.",
        ) or (
            "При следующем разговоре проверь, одинаково ли вы понимаете его тему. Попроси собеседника сформулировать её своими словами."
        )
        boundaries = placement_practice(
            chart, "Марс", "relationship",
            exercise="Вспомни момент, когда согласился на лишнее. Подготовь одну ясную фразу о своей границе и проверь {approach} в спокойной ситуации.",
        ) or (
            "На выбранном эпизоде вспомни, какая просьба или пауза могла бы помочь. Проверь формулировку в спокойном разговоре."
        )
        aspect = aspect_practice(chart, {
            "Луна": "эмоциональные потребности", "Меркурий": "разговор",
            "Венера": "внимание и забота", "Марс": "действия и границы",
        })
        return f"""## Стиль близости
{intro}

{care}

## Потребности в отношениях
{needs}

Назови одно условие, которое можешь создать сам, и одну небольшую просьбу, с которой можешь обратиться к другому человеку.

## Сильные стороны
{words}

## Повторяющиеся сценарии
{boundaries}

{aspect}

## Рекомендации
1. Выбери один безопасный для обсуждения эпизод и время для разговора.
2. Скажи, что произошло, что ты почувствовал и какого изменения хочешь.
3. Узнай, как ситуацию увидел другой человек, и оставь место для его варианта.

## Что важно обсудить с партнёром
Проверь, можете ли вы спокойно обсуждать границы, планы и вклад каждого. Если вам важно личное время, обсудите, сколько его нужно каждому и как говорить об изменении планов. Для разговора можно взять пример из задания ниже.

{DISCLAIMER}"""

    def _child(self, intro: str, chart: dict) -> str:
        """Предлагает взрослому наблюдения, которые можно проверить вместе с ребёнком."""
        comfort = placement_practice(
            chart, "Луна", "child",
            exercise="Попробуйте перед знакомой задачей {approach}. Отметьте, влияет ли это на готовность ребёнка начать и сделать паузу при усталости.",
        ) or (
            "Сравните два похожих эпизода. Что помогало ребёнку спокойно начать дело и в какой момент понадобилась пауза?"
        )
        interests = placement_practice(
            chart, "Юпитер", "child",
            exercise="В занятии, которое ребёнок выбрал сам, предложите {approach}. Спросите, какую часть ему интересно повторить.",
        ) or (
            "Вспомните, к какому занятию ребёнок добровольно вернулся. Спросите, что в нём понравилось больше всего."
        )
        learning = placement_practice(chart, "Меркурий", "child") or (
            "Проверьте два способа объяснить новую задачу, например сначала показать и сначала дать попробовать."
        )
        initiative = placement_practice(
            chart, "Солнце", "child",
            exercise="Предложите ребёнку {approach} для посильного самостоятельного дела. Пусть он выберет, когда и о какой помощи попросить.",
        ) or (
            "Дайте ребёнку выбрать посильную часть задачи и спросите, какая помощь ему нужна."
        )
        return f"""## Темперамент
{intro}

{comfort}

## Сильные стороны ребёнка
{interests}

Попросите ребёнка назвать то, что он заметил сам. Если он охотнее показывает, чем рассказывает, предложите выбрать пример.

## Обучение и мотивация
{learning}

## Как родителю поддерживать
{initiative}

Запишите, на каком этапе пригодилась помощь. В следующий раз начните с этого этапа и сравните, стало ли ребёнку проще действовать самостоятельно.

## Чего избегать
Старайтесь описывать наблюдаемый момент. Фраза «Сегодня было трудно начать, что помогло бы?» открывает разговор. Сравнивайте разные условия для одного ребёнка и учитывайте, устал ли он или уже знаком с задачей.

{DISCLAIMER}"""

    def _solar(self, intro: str, chart: dict) -> str:
        """Использует карту выбранного солнечного возвращения для глав года."""
        focus = solar_house_focus(chart) or "Выбери один годовой вопрос, который зависит от твоих решений."
        opportunity = placement_practice(chart, "Юпитер", "year", solar=True) or (
            "Запланируй одну небольшую пробу с понятным сроком и ожидаемым результатом."
        )
        limits = placement_practice(
            chart, "Сатурн", "year", solar=True,
            exercise="Сравни текущую нагрузку со временем на отдых. В новом обязательстве используй {approach} и заранее определи, что готов пересмотреть.",
        ) or (
            "Запиши объём обязательств, который можешь потянуть в обычную неделю, и оставь время на пересмотр."
        )
        connections = placement_practice(chart, "Луна", "relationship", solar=True) or (
            "Обсуди один бытовой план с теми, кого он касается, и назначьте дату короткой сверки."
        )
        work = placement_practice(chart, "Меркурий", "money", solar=True) or (
            "Выбери один способ сделать рабочий результат понятнее и проверь отклик на небольшом примере."
        )
        growth = placement_practice(
            chart, "Марс", "year", solar=True,
            exercise="Возьми один навык, которым хочешь пользоваться чаще. На первой тренировке используй {approach}, затем отметь, что уже получилось.",
        ) or (
            "Реши, где за ближайший месяц можно проверить один навык и получить предметную обратную связь."
        )
        aspect = aspect_practice(chart, {
            "Солнце": "годовой фокус", "Луна": "восстановление", "Меркурий": "рабочие договорённости",
            "Марс": "начало действий", "Юпитер": "новый опыт", "Сатурн": "обязательства",
        }, solar=True)
        return f"""## Главная тема года
{intro}

{focus}

## Возможности
{opportunity}

## Зоны осторожности
{limits}

{aspect}

## Отношения
{connections}

## Деньги и работа
{work}

## Личный рост
{growth}

## Рекомендации по кварталам
Используй календарь как расписание проверок. В начале квартала задай один приоритет и показатель, в середине запиши наблюдение, в конце реши, что перенесёшь дальше. В квартале без выделенного аспекта можно выбрать собственную дату сверки.

{DISCLAIMER}"""

    def _vip(self, intro: str, chart: dict, solar_chart: dict) -> str:
        """Объединяет несколько тем карты в один годовой план."""
        money = placement_practice(chart, "Меркурий", "money") or "Опиши один рабочий эксперимент и его результат."
        budget = placement_practice(
            chart, "Сатурн", "money",
            exercise="Проверь, как встроить в рабочую неделю {approach}. Поставь предел времени и запиши, в какой день сверишь нагрузку.",
        ) or "Заранее реши, сколько времени готов потратить на эксперимент."
        needs = placement_practice(chart, "Луна", "relationship") or "Сформулируй одну просьбу по конкретной ситуации."
        actions = placement_practice(
            chart, "Марс", "relationship",
            exercise="Выбери одну тему, которую откладывал, и попробуй {approach}. Обсудите один следующий шаг, на который оба согласны.",
        ) or "Назначь удобное время для разговора и спроси, что важно другому."
        focus = solar_house_focus(solar_chart) or "Сформулируй одну тему, которую сможешь проверять каждый квартал."
        year = placement_practice(solar_chart, "Юпитер", "year", solar=True) or "Выбери один новый опыт на ближайший квартал и поставь дату сверки."
        return f"""## Общая персональная карта
{intro}

В каждом блоке выбери один вопрос, который относится к твоей текущей жизни. В конце собери ответы в один план и учти общую нагрузку.

## Финансы
{money}

{budget}

Запиши, какая часть результата зависит от тебя и по каким наблюдениям ты решишь, стоит ли продолжать эксперимент.

## Отношения
{needs}

{actions}

Выпиши одну договорённость, которую можно обсудить на этой неделе. Проверь, есть ли место для предпочтений обеих сторон.

## Соляр
{focus}

{year}

Свяжи квартальный приоритет с календарём ниже. Например, если цель требует дополнительного времени, сначала проверь, как она впишется в работу и домашнее расписание.

## Общий план действий
1. Назови финансовый эксперимент, его срок и проверяемый результат.
2. Выбери один разговор в отношениях и сформулируй конкретную просьбу.
3. Отметь дату в квартале, когда сможешь оценить оба шага.
4. Запиши условие, при котором сократишь нагрузку или перенесёшь один шаг.

## Итоговые рекомендации
Сравни задачи по времени, усилию и ресурсам. Оставь одно действие, которое реально начать на этой неделе. Через месяц проверь, какую задачу стоит продолжить и что можно упростить.

{DISCLAIMER}"""
