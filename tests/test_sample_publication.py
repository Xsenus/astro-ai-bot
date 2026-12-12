"""Проверяет частичную публикацию образцов через прежние адреса витрины."""

from hashlib import sha256

import httpx
import pytest
from fastapi import FastAPI

from app.api.report_assets import ReportAssets
from app.services.reports import samples
from scripts import publish_report_samples as publisher


PDF = "vip_all_reports"


def sample(directory, code, label, *, worksheet=True):
    """Создаёт тестовый отчёт и при необходимости его рабочий лист."""
    data = f"%PDF-1.4\n{label}".encode()
    (directory / f"{code}.pdf").write_bytes(data)
    metadata = {
        "title": label, "page_count": 1, "pdf_sha256": sha256(data).hexdigest(),
        "chapters": [{"heading": label, "page": 1}],
    }
    if worksheet:
        folder = directory / "worksheets"
        folder.mkdir(exist_ok=True)
        sheet = data + b" worksheet"
        (folder / f"{code}.pdf").write_bytes(sheet)
        metadata["worksheet_sha256"] = sha256(sheet).hexdigest()
    return metadata


@pytest.fixture
def publication(tmp_path, monkeypatch):
    """Готовит текущую и следующую версии витрины во временных каталогах."""
    public = tmp_path / "samples"
    staged = tmp_path / "preview"
    public.mkdir()
    staged.mkdir()
    baseline = {PDF: sample(public, PDF, "old"), "career_report": sample(public, "career_report", "career")}
    candidate = {PDF: sample(staged, PDF, "new")}
    publisher.write_sample_index(public, baseline)
    publisher.write_sample_index(staged, candidate)
    monkeypatch.setattr(samples, "SAMPLES_DIRECTORY", public)
    return public, staged, baseline, candidate


@pytest.mark.asyncio
async def test_one_sample_switches_together_with_worksheet_and_keeps_open_reader(publication):
    """Проверяет смену PDF и листа при сохранении доступа к открытой версии."""
    public, staged, baseline, candidate = publication
    app = FastAPI()
    app.mount("/report-assets", ReportAssets(directory=public.parent))
    root = "/report-assets/samples/"
    pdf_url = root + f"{PDF}.pdf"
    sheet_url = root + f"worksheets/{PDF}.pdf"
    old, new = baseline[PDF], candidate[PDF]
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        assert (await client.get(pdf_url, params={"v": old["pdf_sha256"][:12]})).content == b"%PDF-1.4\nold"
        publisher.publish_samples(staged, public, (PDF,))
        updated = (await client.get(root + "reading.json")).raise_for_status().json()
        assert updated == {**baseline, PDF: {**new, "versioned": True}}
        for url, key, suffix in ((pdf_url, "pdf_sha256", b""), (sheet_url, "worksheet_sha256", b" worksheet")):
            latest = (await client.get(url)).raise_for_status()
            assert latest.content == b"%PDF-1.4\nnew" + suffix
            for version in (old[key], old[key][:12]):
                pinned = (await client.get(url, params={"v": version})).raise_for_status()
                assert pinned.content == b"%PDF-1.4\nold" + suffix
                assert "immutable" in pinned.headers["cache-control"]
            head = (await client.head(url, params={"v": new[key][:12]})).raise_for_status()
            assert head.headers["content-length"] == str(len(latest.content))
            partial = await client.get(url, headers={"Range": "bytes=0-3"})
            assert partial.status_code == 206 and partial.content == b"%PDF"
            assert (await client.get(url, params={"v": "0" * 12})).status_code == 404
        assert samples.report_sample_reading(PDF)["title"] == "new"
        assert samples.report_sample_worksheet_file(PDF).read_bytes() == b"%PDF-1.4\nnew worksheet"
        assert (public / f"{PDF}.pdf").read_bytes() == b"%PDF-1.4\nold"
        assert samples.report_sample_url(PDF) == pdf_url


def test_publication_refuses_mismatched_worksheet_before_switching(publication):
    """Отклоняет публикацию при расхождении контрольной суммы листа."""
    public, staged, baseline, _ = publication
    (staged / "worksheets" / f"{PDF}.pdf").write_bytes(b"%PDF-1.4\nwrong worksheet")
    with pytest.raises(ValueError, match="не совпадает с контрольной суммой"):
        publisher.publish_samples(staged, public, (PDF,))
    assert publisher.read_sample_index(public) == baseline
    assert not (public / "versions").exists()


def test_publication_can_retry_after_index_write_fails(publication, monkeypatch):
    """Повторяет публикацию после сбоя записи индекса."""
    public, staged, baseline, candidate = publication

    def reject_write(*_):
        """Имитирует ошибку записи индекса перед публикацией."""
        raise OSError("index-write")

    with monkeypatch.context() as interruption:
        interruption.setattr(publisher, "write_sample_index", reject_write)
        with pytest.raises(OSError, match="index-write"):
            publisher.publish_samples(staged, public, (PDF,))
    assert publisher.read_sample_index(public) == baseline
    assert samples.report_sample_file(PDF).read_bytes() == b"%PDF-1.4\nold"
    publisher.publish_samples(staged, public, (PDF,))
    assert publisher.read_sample_index(public)[PDF]["pdf_sha256"] == candidate[PDF]["pdf_sha256"]
