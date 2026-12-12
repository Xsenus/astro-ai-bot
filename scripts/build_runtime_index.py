"""Готовит переносимый архив справочников до развёртывания на небольшом сервере."""

import argparse
import json
import os
from dataclasses import astuple
from pathlib import Path
from tempfile import NamedTemporaryFile
from zipfile import ZIP_DEFLATED, ZipFile

from app.services.astro.locations import _build_directory
from app.services.content.response_catalog import ResponseCatalog
from app.services.runtime_index import SHARDS, SOURCE, bucket, fingerprint


def _encode(value) -> bytes:
    """Кодирует данные без исполняемых объектов и преобразования чисел в строки."""
    return json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def _write_blocks(archive, section, rows):
    """Разбивает справочник на небольшие словари с независимым сжатием."""
    parts = [{} for _ in range(SHARDS)]
    for key, value in rows:
        name = str(key)
        parts[bucket(name)][name] = value
    for number, data in enumerate(parts):
        archive.writestr(f"{section}/{number}", _encode(data))


def _write_places(archive: ZipFile) -> None:
    """Сохраняет все города, неоднозначные псевдонимы и варианты названий регионов."""
    directory = _build_directory()
    _write_blocks(archive, "cities", ((k, astuple(v)) for k, v in directory.cities.items()))
    _write_blocks(archive, "names", directory.names.items())
    regions = {k: sorted(v) for k, v in directory.regions.items()}
    archive.writestr("regions.json", _encode(regions))


def _write_answers(archive: ZipFile) -> None:
    """Сохраняет каждую реплику и правило отдельной строкой в исходном порядке."""
    catalog = ResponseCatalog.load(SOURCE)
    with archive.open("messages.jsonl", "w") as stream:
        for pair in catalog.messages.items():
            stream.write(_encode(pair) + b"\n")
    with archive.open("intents.jsonl", "w") as stream:
        for rule in catalog.intents:
            stream.write(_encode((rule.intent, rule.response_key, rule.patterns)) + b"\n")


def build(destination: Path) -> None:
    """Заменяет архив только после завершения сборки и проверки целостности."""
    if destination.suffix.lower() != ".zip":
        raise ValueError("Для индекса нужен путь с расширением .zip.")
    with NamedTemporaryFile(dir=destination.parent, delete=False) as temp:
        path = Path(temp.name)
    try:
        with ZipFile(path, "w", compression=ZIP_DEFLATED, compresslevel=3) as archive:
            archive.writestr("manifest.json", _encode(fingerprint()))
            _write_places(archive)
            _write_answers(archive)
        with ZipFile(path) as archive:
            if archive.testzip() is not None:
                raise ValueError("Архив не прошёл проверку.")
        os.replace(path, destination)
    finally:
        path.unlink(missing_ok=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    build(parser.parse_args().destination)
