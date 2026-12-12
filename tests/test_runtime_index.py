"""Проверки режима чтения городов и ответов с ограниченным расходом памяти."""

from zipfile import ZipFile

import pytest

from app.services import runtime_index as index
from app.services.astro import locations
from app.services.content.response_catalog import IntentRuleExport, ResponseCatalog, get_catalog
from scripts import build_runtime_index as builder


@pytest.fixture
def compact(tmp_path, monkeypatch):
    """Готовит архив с двумя одноимёнными городами и повторяющимся правилом."""
    city = locations._City("Берег", "RU", "RU.01", 1000, "Europe/Moscow", 50.125, 42.75)
    data = locations._Directory(
        {51: city, 61: city}, {"берег": [51, 61], "bereg": 51}, {"RU.01": frozenset({"ru"})}
    )
    rules = [IntentRuleExport(key, "answer", ["привет"]) for key in ("hello", "greeting")]
    catalog = ResponseCatalog({"answer": "Добрый день!"}, rules)
    monkeypatch.setattr(builder, "_build_directory", lambda: data)
    monkeypatch.setattr(ResponseCatalog, "load", lambda path: catalog)
    target = tmp_path / "packed.zip"
    builder.build(target)
    monkeypatch.setenv("ASTRO_RUNTIME_INDEX", str(target))
    index.runtime_index.cache_clear()
    locations._load_directory.cache_clear()
    get_catalog.cache_clear()
    try:
        yield target, data, catalog
    finally:
        if index.runtime_index.cache_info().currsize:
            index.runtime_index().close()
        locations._load_directory.cache_clear()
        get_catalog.cache_clear()
        index.runtime_index.cache_clear()


def test_compact_index_matches_source_and_preserves_rule_order(compact):
    """Сверяет названия, координаты, варианты уточнения и порядок выбора реплики."""
    _, data, catalog = compact
    packed = locations._load_directory()
    assert packed.names["берег"] == [51, 61]
    assert packed.names.get("bereg") == 51
    assert packed.names.get("нет", ()) == ()
    assert packed.cities.get(0) is None
    assert packed.cities[51] == data.cities[51]
    assert packed.regions == data.regions
    assert get_catalog().messages == catalog.messages
    assert get_catalog().intents == catalog.intents


def test_compact_index_rejects_stale_archive(compact, monkeypatch):
    """Предотвращает незаметную загрузку старых ответов и городов после обновления."""
    path, _, _ = compact
    with ZipFile(path) as archive:
        assert archive.testzip() is None
    monkeypatch.setattr(index, "fingerprint", lambda: {"format": "new"})
    with pytest.raises(ValueError, match="Пересоберите"):
        index.runtime_index()
