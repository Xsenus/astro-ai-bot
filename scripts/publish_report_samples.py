"""Публикует проверенные образцы PDF одним переключением индекса."""

import argparse
import json
import os
from contextlib import contextmanager
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile

from app.services.reports.samples import SAMPLE_VERSION, sample_product_code, sample_release_path


def read_sample_index(directory: Path, *, allow_missing: bool = False) -> dict:
    """Читает индекс предпросмотра или опубликованной витрины."""
    try:
        index = json.loads((directory / "reading.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        if allow_missing:
            return {}
        raise
    if not isinstance(index, dict):
        raise ValueError(f"{directory}: некорректный reading.json")
    return index


def _write_file(path: Path, content: bytes) -> None:
    """Подменяет файл только после записи всего содержимого."""
    staged = None
    try:
        with NamedTemporaryFile(dir=path.parent, suffix=".tmp", delete=False) as stream:
            staged = Path(stream.name)
            stream.write(content)
        staged.replace(path)
    finally:
        if staged is not None:
            staged.unlink(missing_ok=True)


def write_sample_index(directory: Path, index: dict) -> None:
    """Атомарно заменяет индекс опубликованных образцов."""
    payload = json.dumps(index, ensure_ascii=False, indent=2) + "\n"
    _write_file(directory / "reading.json", payload.encode("utf-8"))


@contextmanager
def _publication_slot(directory: Path):
    """Исключает одновременную публикацию, блокировку снимает ОС при выходе."""
    directory.mkdir(parents=True, exist_ok=True)
    with (directory / ".publish.lock").open("a+b") as slot:
        slot.seek(0)
        try:
            if os.name == "nt":
                import msvcrt

                msvcrt.locking(slot.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(slot, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise RuntimeError("Не удалось занять блокировку публикации образцов.") from exc
        yield


@dataclass(frozen=True)
class _SampleFile:
    """Хранит содержимое и контрольную сумму отчёта или рабочего листа."""
    code: str
    digest: str
    worksheet: bool
    content: bytes


def _read_sample_files(directory: Path, code: str, record: dict) -> list[_SampleFile]:
    """Сверяет контрольные суммы опубликованных файлов с записью в индексе."""
    if not isinstance(record, dict) or not record.get("chapters"):
        raise ValueError(f"{code}: отсутствуют проверенные фрагменты образца")
    files = []
    for worksheet, key in ((False, "pdf_sha256"), (True, "worksheet_sha256")):
        digest = record.get(key)
        legacy = (directory / "worksheets" if worksheet else directory) / f"{code}.pdf"
        if digest is None and worksheet and (record.get("versioned") is True or not legacy.exists()):
            continue
        if not isinstance(digest, str) or len(digest) != 64 or not SAMPLE_VERSION.fullmatch(digest):
            raise ValueError(f"{code}: некорректная контрольная сумма {key}")
        path = sample_release_path(directory, code, digest, worksheet=worksheet) if record.get("versioned") else legacy
        content = path.read_bytes()
        if sha256(content).hexdigest() != digest:
            raise ValueError(f"{path}: файл не совпадает с контрольной суммой из reading.json")
        files.append(_SampleFile(code, digest, worksheet, content))
    return files


def _save_version(directory: Path, asset: _SampleFile) -> None:
    """Сохраняет версию по хешу и проверяет уже существующую копию."""
    path = sample_release_path(directory, asset.code, asset.digest, worksheet=asset.worksheet)
    path.parent.mkdir(parents=True, exist_ok=True)
    if any(other != path for other in path.parent.glob("*.pdf")):
        raise ValueError(f"{asset.code}: совпали краткие версии двух PDF")
    if path.exists():
        if path.read_bytes() != asset.content:
            raise ValueError(f"{path}: повреждена сохранённая версия образца")
    else:
        _write_file(path, asset.content)


def publish_samples(source: Path, destination: Path, samples: tuple[str, ...] | None = None) -> tuple[str, ...]:
    """Проверяет выбранные файлы, закрепляет прежние версии и открывает новые фрагменты."""
    if source.resolve() == destination.resolve():
        raise ValueError("Папка предпросмотра должна отличаться от папки витрины.")
    candidate = read_sample_index(source)
    chosen = tuple(dict.fromkeys(samples or candidate))
    if not chosen or any(code not in candidate or sample_product_code(code) is None for code in chosen):
        raise ValueError("Укажи существующие коды образцов из папки предпросмотра.")
    incoming = [asset for code in chosen for asset in _read_sample_files(source, code, candidate[code])]
    with _publication_slot(destination):
        current = read_sample_index(destination, allow_missing=True)
        previous = [
            asset for code in chosen if code in current
            for asset in _read_sample_files(destination, code, current[code])
        ]
        for asset in (*previous, *incoming):
            _save_version(destination, asset)
        current.update({code: {**candidate[code], "versioned": True} for code in chosen})
        write_sample_index(destination, current)
    return chosen


def main() -> None:
    """Публикует указанные образцы и сообщает о сбое до смены индекса."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Папка проверенной сборки")
    parser.add_argument("destination", type=Path, help="Папка публичных образцов")
    parser.add_argument("--sample", action="append", help="Код образца для публикации")
    args = parser.parse_args()
    try:
        published = publish_samples(args.source, args.destination, tuple(args.sample) if args.sample else None)
    except (OSError, ValueError, RuntimeError) as exc:
        parser.exit(1, f"{exc}\n")
    print("Опубликовано: " + ", ".join(published))


if __name__ == "__main__":
    main()
