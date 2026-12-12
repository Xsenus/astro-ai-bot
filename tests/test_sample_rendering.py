"""Сквозная проверка образцов на вымышленных данных без публикации."""

import sys
from hashlib import sha256

import pytest
from pypdf import PdfReader

from scripts import build_report_samples as builder
from scripts.publish_report_samples import read_sample_index


def test_printed_sample_chapters_and_worksheets(tmp_path, monkeypatch):
    """Сверяет реальные главы и страницы с индексом для читалки и проверяет повторную сборку."""
    preview = tmp_path / "preview"
    date_only = builder.DATE_ONLY_SAMPLES["finance_report"]
    products = (*builder.SAMPLES, date_only)
    monkeypatch.setenv("PDF_RENDER_ENGINE", "playwright")
    monkeypatch.setenv("PDF_RENDER_TIMEOUT_SECONDS", "90")
    args = ["build_report_samples.py", str(preview), "--date", "2026-12-01"]
    for product in products:
        args.extend(["--sample", product])
    monkeypatch.setattr(sys, "argv", args)
    builder.main()
    index = read_sample_index(preview)
    assert set(index) == set(products)
    for code, summary in index.items():
        pdf = preview / f"{code}.pdf"
        assert sha256(pdf.read_bytes()).hexdigest() == summary["pdf_sha256"]
        assert len(PdfReader(pdf).pages) == summary["page_count"] > 1
        assert summary["chapters"]
        assert all(1 <= chapter["page"] <= summary["page_count"] for chapter in summary["chapters"])
        if "worksheet_sha256" in summary:
            sheet = preview / "worksheets" / pdf.name
            assert summary["worksheet_sha256"] == sha256(sheet.read_bytes()).hexdigest()
            assert len(PdfReader(sheet).pages) == 1
    assert "worksheet_sha256" in index["finance_report"]
    assert index[date_only]["pdf_sha256"] != index["finance_report"]["pdf_sha256"]

    # Одна испорченная страница не должна заменить уже проверенный индекс.
    monkeypatch.setattr(sys, "argv", args[:2] + ["--index-only", "--sample", "finance_report"])
    builder.main()
    assert read_sample_index(preview) == index
    (preview / "finance_report.pdf").write_bytes((preview / "child_report.pdf").read_bytes())
    with pytest.raises(ValueError):
        builder.main()
    assert read_sample_index(preview) == index
