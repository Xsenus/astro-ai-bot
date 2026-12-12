"""Русский комментарий: модуль `app/utils/files.py` описывает часть проекта ASTRO AI; код ниже снабжён тестами и используется в MVP-потоке."""

from pathlib import Path
from uuid import uuid4


def ensure_dir(path: str | Path) -> Path:
    """Русский комментарий: функция `ensure_dir` в `app/utils/files.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    directory = Path(path)
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def unique_filename(prefix: str, suffix: str) -> str:
    """Русский комментарий: функция `unique_filename` в `app/utils/files.py`; объясняет назначение блока, его безопасную роль и проверяемое поведение MVP."""
    suffix = suffix if suffix.startswith(".") else f".{suffix}"
    return f"{prefix}_{uuid4().hex}{suffix}"
