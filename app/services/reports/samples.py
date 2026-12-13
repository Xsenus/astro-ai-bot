"""Публичные образцы PDF и их фрагменты с вымышленными анкетами."""

import json
import re
from functools import lru_cache
from pathlib import Path

from app.localization import language, locale

from app.services.reports.catalog import REPORT_EDITIONS
from app.services.reports.career import CAREER_PRODUCT
from app.services.reports.child_observations import CHILD_FOCUS_LABELS, CHILD_PRODUCT
from app.services.reports.finance_focus import FINANCE_FOCUS_LABELS, FINANCE_PRODUCT

SAMPLES_DIRECTORY = Path(__file__).resolve().parents[3] / "templates/assets/samples"
PAIR_SAMPLE = "relationship_pair_report"
FINANCE_SAMPLE_CODES = {
    "spending": FINANCE_PRODUCT,
    "income": "finance_report_income",
    "work": "finance_report_work",
}
CHILD_SAMPLE_CODES = {
    "start": "child_report_start",
    "transition": CHILD_PRODUCT,
    "rest": "child_report_rest",
}
DATE_ONLY_SAMPLES = {
    code: f"{code}_date_only"
    for code in ("free_mini_report", *FINANCE_SAMPLE_CODES.values(), CAREER_PRODUCT, "relationship_report",
                 PAIR_SAMPLE, *CHILD_SAMPLE_CODES.values())
}
_DATE_ONLY_BASES = {variant: code for code, variant in DATE_ONLY_SAMPLES.items()}
SAMPLE_VERSION = re.compile(r"[0-9a-f]{12}(?:[0-9a-f]{52})?")


def finance_sample_focus(sample_code: str) -> str | None:
    """Распознаёт задачу финансового примера независимо от точности анкеты."""
    code = _DATE_ONLY_BASES.get(sample_code, sample_code)
    return next((focus for focus, sample in FINANCE_SAMPLE_CODES.items() if sample == code), None)


def child_sample_focus(sample_code: str) -> str | None:
    """Распознаёт ситуацию детского примера для обеих анкет."""
    code = _DATE_ONLY_BASES.get(sample_code, sample_code)
    return next((focus for focus, sample in CHILD_SAMPLE_CODES.items() if sample == code), None)


def sample_product_code(sample_code: str) -> str | None:
    """Относит публичный пример к программе, которая доступна в каталоге."""
    code = _DATE_ONLY_BASES.get(sample_code, sample_code)
    if code == PAIR_SAMPLE:
        return "relationship_report"
    if finance_sample_focus(code):
        return FINANCE_PRODUCT
    if child_sample_focus(code):
        return CHILD_PRODUCT
    return code if code in REPORT_EDITIONS else None


def sample_release_path(directory: Path, code: str, digest: str, *, worksheet: bool = False) -> Path:
    """Хранит версии по полному хешу и позволяет найти короткую ссылку читалки."""
    kind = "worksheet" if worksheet else "report"
    return directory / "versions" / code / kind / digest[:12] / f"{digest}.pdf"


def sample_directory() -> Path:
    """Выбирает установленный комплект с собственным индексом и контрольными суммами."""
    selected = locale(language.get())
    localized = SAMPLES_DIRECTORY / selected
    if selected != "ru" and (localized / "reading.json").is_file():
        return localized
    return SAMPLES_DIRECTORY


def report_sample_asset_file(code: str, *, worksheet: bool = False, version: str | None = None) -> Path | None:
    """Читает опубликованную версию или файл, на который уже ссылается читалка."""
    if sample_product_code(code) is None or (version is not None and not SAMPLE_VERSION.fullmatch(version)):
        return None
    record = _sample_record(code)
    root = sample_directory()
    digest = record.get("worksheet_sha256" if worksheet else "pdf_sha256")
    if version is not None:
        stored = sample_release_path(root, code, version, worksheet=worksheet)
        if len(version) == 12:
            matches = list(stored.parent.glob("*.pdf"))
            if len(matches) == 1:
                return matches[0]
            if matches:
                return None
        elif stored.is_file():
            return stored
        if not isinstance(digest, str) or not digest.startswith(version):
            return None
    if record.get("versioned") is True:
        if not isinstance(digest, str) or len(digest) != 64 or not SAMPLE_VERSION.fullmatch(digest):
            return None
        path = sample_release_path(root, code, digest, worksheet=worksheet)
    else:
        directory = root / "worksheets" if worksheet else root
        path = directory / f"{code}.pdf"
    return path if path.is_file() else None


def report_sample_file(product_code: str) -> Path | None:
    """Возвращает только подготовленный образец каталога."""
    return report_sample_asset_file(product_code)


def report_sample_url(product_code: str) -> str | None:
    """Возвращает адрес образца, доступного до заполнения анкеты."""
    sample = report_sample_file(product_code)
    return f"/report-assets/samples/{product_code}.pdf" if sample else None


def report_sample_worksheet_file(sample_code: str) -> Path | None:
    """Находит опубликованный лист пробы для того же варианта PDF."""
    if report_sample_file(sample_code) is None:
        return None
    return report_sample_asset_file(sample_code, worksheet=True)


def report_sample_worksheet_url(sample_code: str) -> str | None:
    """Даёт открытый адрес рабочего листа по вымышленной анкете."""
    worksheet = report_sample_worksheet_file(sample_code)
    return f"/report-assets/samples/worksheets/{sample_code}.pdf" if worksheet else None


@lru_cache(maxsize=7)
def _sample_readings(path: Path, _modified_ns: int, _inode: int) -> dict:
    """Кэширует фрагменты до следующего обновления файла."""
    try:
        index = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return index if isinstance(index, dict) else {}


def _sample_record(product_code: str) -> dict:
    """Читает описание опубликованного PDF с учётом замены файла индекса."""
    index = sample_directory() / "reading.json"
    try:
        stat = index.stat()
    except OSError:
        return {}
    sample = _sample_readings(index, stat.st_mtime_ns, stat.st_ino).get(product_code)
    return sample if isinstance(sample, dict) else {}


def report_sample_reading(product_code: str) -> dict | None:
    """Возвращает фрагмент опубликованного образца каталога."""
    if report_sample_file(product_code) is None:
        return None
    sample = _sample_record(product_code)
    return sample if sample.get("chapters") else None


def report_sample_pages(product_code: str) -> int | None:
    """Читает проверенное число страниц опубликованного образца."""
    sample = report_sample_reading(product_code)
    pages = sample.get("page_count") if sample else None
    return pages if type(pages) is int and pages > 0 else None


def date_only_sample_code(code: str) -> str | None:
    """Находит опубликованный пример для анкеты без времени рождения."""
    variant = DATE_ONLY_SAMPLES.get(code)
    return variant if variant and report_sample_file(variant) else None


def report_sample_view(code: str) -> dict | None:
    """Возвращает ссылки витрины на PDF и фрагменты того же документа."""
    if pdf := report_sample_url(code):
        return {"code": code, "pdf": pdf, "pages": report_sample_pages(code),
                "reading": bool(report_sample_reading(code))}
    return None


def date_only_sample_view(code: str) -> dict | None:
    """Находит пример, рассчитанный без времени рождения."""
    variant = DATE_ONLY_SAMPLES.get(code)
    return report_sample_view(variant) if variant else None


def finance_sample_views() -> list[dict]:
    """Показывает доступные образцы каждой финансовой задачи."""
    return _sample_focus_views(FINANCE_SAMPLE_CODES, FINANCE_FOCUS_LABELS)


def child_sample_views() -> list[dict]:
    """Показывает полные образцы для выбранной ситуации детского разбора."""
    return _sample_focus_views(CHILD_SAMPLE_CODES, CHILD_FOCUS_LABELS)


def _sample_focus_views(codes: dict[str, str], labels: dict[str, str]) -> list[dict]:
    """Подбирает примеры для каждой задачи с известным и неизвестным временем рождения."""
    return [
        {"focus": focus, "label": labels[focus], "exact": exact,
         "date_only": date_only_sample_view(code)}
        for focus, code in codes.items() if (exact := report_sample_view(code))
    ]
