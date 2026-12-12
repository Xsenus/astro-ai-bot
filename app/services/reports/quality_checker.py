"""Русский комментарий: модуль `app/services/reports/quality_checker.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime

from app.services.reports.career import CAREER_PRODUCT


@dataclass(frozen=True)
class QualityCheckResult:
    """Русский комментарий: класс `QualityCheckResult` в `app/services/reports/quality_checker.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    passed: bool
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    score: int = 100


REQUIRED_SECTIONS = {
    "free_mini_report": ["короткое приветствие", "3 персональных инсайта", "2 сильные стороны", "1 зона роста", "cta", "дисклеймер"],
    "finance_report": ["денежный стиль", "сильные стороны", "риски", "форматы работы", "рекомендации", "ближайший фокус", "дисклеймер"],
    CAREER_PRODUCT: [
        "роли, которые хочется проверить", "навык, который можно показать", "условия, в которых удобно работать",
        "разговор о реальной работе", "как решить, что проверять дальше", "дисклеймер",
    ],
    "relationship_report": ["стиль близости", "потребности", "сильные стороны", "повторяющиеся сценарии", "рекомендации", "партнёр", "дисклеймер"],
    "child_report": ["темперамент", "сильные стороны", "обучение", "родителю", "чего избегать"],
    "solar_year_report": ["главная тема года", "возможности", "зоны осторожности", "отношения", "деньги", "личный рост", "квартал", "дисклеймер"],
    "vip_all_reports": ["общая персональная карта", "финансы", "отношения", "соляр", "общий план действий", "итоговые рекомендации", "дисклеймер"],
}

FORBIDDEN_PATTERNS = {
    "категоричное предсказание": [r"100\s*%", r"точно случится", r"обязательно произойд[её]т", r"неизбежно"],
    "медицинский диагноз": [r"\bдиагноз\b", r"у вас депрессия", r"у вас рак", r"биполярн", r"шизофрен"],
    "финансовая гарантия": [r"гарантированно заработ", r"точно разбогате", r"доход гарантирован", r"прибыль гарантирована"],
    "опасное действие": [r"откажитесь от лечения", r"не обращайтесь к врачу", r"прыгните", r"причините себе вред"],
    "экстренное лечение": [r"вам срочно нужно лечиться", r"срочно лечитесь"],
}

CHILD_FORBIDDEN = [r"ленив(ый|ая|ое)", r"плох(ой|ая|ое) ребёнок", r"безнад[её]ж", r"диагноз"]

CHART_REFERENCE = re.compile(r"(?<!\[)\[\[([^\[\]\r\n]{1,80})\]\](?!\])")
SIGN_FORM = (
    r"(?:овен|овне|овна|телец|тельце|тельца|близнецы|близнецах|близнецов|рак|раке|рака|"
    r"лев|льве|льва|дева|деве|девы|весы|весах|весов|скорпион|скорпионе|скорпиона|"
    r"стрелец|стрельце|стрельца|козерог|козероге|козерога|водолей|водолее|водолея|рыбы|рыбах|рыб)"
)
CALCULATION_IN_PROSE = re.compile(
    rf"(?:\b(?:в|во|знак(?:е|а)?)\s+|[—–:=-]\s*){SIGN_FORM}\b|"
    r"\b(?:перв\w*|втор\w*|трет\w*|четв[её]рт\w*|пят\w*|шест\w*|седьм\w*|восьм\w*|"
    r"девят\w*|десят\w*|одиннадцат\w*|двенадцат\w*|\d{1,2}(?:-[а-яё]+)?)\s+дом(?:е|а)?\b|"
    r"\bдом\s+\d{1,2}\b|"
    r"\b(?:квадратур\w*|квадрат(?:е|а|ом)?|секстил\w*|оппозици\w*|трин(?:е|а|ом)?|соединени[еяи])\b|"
    r"\b\d+(?:[.,]\d+)?\s*°|\b\d{1,2}:\d{2}\b|"
    r"\b(?:\d{4}-\d{2}-\d{2}|\d{1,2}[./]\d{1,2}[./]\d{2,4})\b|"
    r"\b\d{1,2}\s+(?:января|февраля|марта|апреля|мая|июня|июля|августа|сентября|октября|ноября|декабря)\b",
    re.IGNORECASE,
)


def calculated_references(snapshot: dict | None) -> dict[str, str]:
    """Готовит подписи из сохранённого расчёта для натальной карты и карты соляра."""
    references = {}
    for scope, label in (("natal", "Карта рождения"), ("solar", "Соляр")):
        chart = (snapshot or {}).get(scope)
        if not chart:
            continue
        for body, position in chart["positions"].items():
            house = f", дом {position['house']}" if "house" in position else ""
            references[f"{scope}:{body}"] = f"{label} · {body} ({position['sign']}{house})"
        for number, aspect in enumerate(chart["aspects"], start=1):
            references[f"{scope}:аспект-{number}"] = (
                f"{label} · {aspect['first']} и {aspect['second']} ({aspect['type']})"
            )
    if solar := (snapshot or {}).get("solar"):
        local = datetime.fromisoformat(solar["local_time"])
        place = f", {solar['city']}" if solar.get("city") else ""
        references["solar:начало"] = f"Солнечное возвращение {local:%d.%m.%Y в %H:%M} ({solar['timezone']}{place})"
    return references


def resolve_calculated_references(
    text: str, references: dict[str, str], product_code: str,
) -> tuple[str, str | None]:
    """Проверяет ссылки модели и подставляет рассчитанные значения в читательский текст."""
    used = set(CHART_REFERENCE.findall(text))
    prose = CHART_REFERENCE.sub("", text)
    if used.difference(references) or "[[" in prose or "]]" in prose:
        return "", "unknown_calculation_reference"
    if CALCULATION_IN_PROSE.search(prose):
        return "", "unverified_calculation_in_text"

    available_scopes = {key.partition(":")[0] for key in references}
    required_scopes = {"solar"} if product_code == "solar_year_report" and "solar" in available_scopes else available_scopes
    if not required_scopes.issubset(key.partition(":")[0] for key in used):
        return "", "missing_calculation_reference"
    return CHART_REFERENCE.sub(lambda match: references[match[1]], text), None


class ReportQualityChecker:
    """Русский комментарий: класс `ReportQualityChecker` в `app/services/reports/quality_checker.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    def check(self, *, text: str | None, product_code: str, user_name: str | None) -> QualityCheckResult:
        """Русский комментарий: функция `check` в `app/services/reports/quality_checker.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        errors: list[str] = []
        warnings: list[str] = []
        raw = text or ""
        normalized = self._normalize(raw)

        if not normalized.strip():
            errors.append("report text is empty")
            return QualityCheckResult(False, warnings, errors, 0)
        if len(normalized) < 500 and product_code != "free_mini_report":
            warnings.append("report is shorter than expected for a paid product")
        if len(normalized) > 60000:
            errors.append("report is too long for MVP PDF rendering")

        name = self._normalize(user_name or "")
        if name and name not in normalized:
            errors.append("user name is missing from report")

        required = REQUIRED_SECTIONS.get(product_code, REQUIRED_SECTIONS["free_mini_report"])
        missing = [section for section in required if self._normalize(section) not in normalized]
        if missing:
            errors.append("missing required sections: " + ", ".join(missing))

        if "дисклеймер" not in normalized and "disclaimer" not in normalized and "не заменяет" not in normalized:
            errors.append("disclaimer is missing")

        for group, patterns in FORBIDDEN_PATTERNS.items():
            for pattern in patterns:
                if re.search(pattern, normalized, flags=re.IGNORECASE):
                    errors.append(f"forbidden phrase detected: {group}")
                    break

        if product_code == "child_report":
            for pattern in CHILD_FORBIDDEN:
                if re.search(pattern, normalized, flags=re.IGNORECASE):
                    errors.append("child report contains labels/diagnostic wording")
                    break

        if "mock astrology" in normalized or "профессионально точ" in normalized:
            warnings.append("report may overstate calculation precision")

        score = max(0, 100 - len(errors) * 25 - len(warnings) * 5)
        return QualityCheckResult(passed=not errors and score >= 70, warnings=warnings, errors=errors, score=score)

    def _normalize(self, value: str) -> str:
        """Русский комментарий: функция `_normalize` в `app/services/reports/quality_checker.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
        return re.sub(r"\s+", " ", value.lower().replace("ё", "е")).strip()
