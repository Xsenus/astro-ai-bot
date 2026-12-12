"""Необязательный индекс справочников для серверов с ограниченной памятью."""

import hashlib
import json
import os
import unicodedata
import zlib
from functools import lru_cache
from pathlib import Path
from zipfile import ZipFile

import geonamescache

SOURCE = Path("docs/response_catalog.json")
SHARDS = 1024


def fingerprint() -> dict:
    """Проверяет соответствие индекса каталогу, алгоритму поиска и версии GeoNames."""
    astro = Path(__file__).parent / "astro"
    with SOURCE.open("rb") as stream:
        catalog = hashlib.file_digest(stream, "sha256").hexdigest()
    digest = hashlib.sha256()
    for name in ("locations.py", "geonames_regions.json"):
        digest.update((astro / name).read_bytes().replace(b"\r\n", b"\n"))
    return {
        "format": 1,
        "shards": SHARDS,
        "catalog": catalog,
        "geo": geonamescache.__version__,
        "locations": digest.hexdigest(),
        "unicode": unicodedata.unidata_version,
    }


def bucket(key: str) -> int:
    """Выбирает одинаковую часть индекса на машинах сборки и запуска."""
    return zlib.crc32(key.encode("utf-8")) % SHARDS


@lru_cache(maxsize=1)
def runtime_index() -> ZipFile | None:
    """Открывает явно выбранный локальный архив на всё время жизни процесса."""
    filename = os.getenv("ASTRO_RUNTIME_INDEX")
    if not filename:
        return None
    archive = ZipFile(filename)
    try:
        if json.loads(archive.read("manifest.json")) != fingerprint():
            raise ValueError("Справочники изменились. Пересоберите ASTRO_RUNTIME_INDEX.")
    except Exception:
        archive.close()
        raise
    return archive


class Lookup:
    """Читает только блоки с запрошенными названиями или идентификаторами городов."""

    def __init__(self, archive: ZipFile, section: str, decode=None):
        """Запоминает формат записи и ограничивает число блоков в памяти."""
        self.decode = decode

        @lru_cache(maxsize=24)
        def read(number: int) -> dict:
            """Распаковывает небольшой блок без извлечения файлов на диск."""
            return json.loads(archive.read(f"{section}/{number}"))

        self._read = read

    def __getitem__(self, key):
        """Возвращает запись, используя полный ключ для различения совпавших хешей."""
        name = str(key)
        row = self._read(bucket(name))[name]
        return self.decode(*row) if self.decode else row

    def get(self, key, default=None):
        """Сохраняет поведение словаря при отсутствии города."""
        name = str(key)
        block = self._read(bucket(name))
        return self[key] if name in block else default
