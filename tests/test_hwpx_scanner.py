from __future__ import annotations

import zipfile

import pytest

from arch_qa_gate import hwpx_scanner as scanner


def codes(result) -> set[str]:
    return {finding.code for finding in result.findings}


def make_hwpx(path, body: str) -> None:
    xml = f"<root><hp:t>{body}</hp:t></root>"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("Contents/section0.xml", xml)
        archive.writestr("Contents/section1.xml", "<root><hp:t>부록</hp:t></root>")


def test_extract_text_from_hwpx(tmp_path) -> None:
    path = tmp_path / "report.hwpx"
    make_hwpx(path, "유구 출토유물 도면 1 도판 1")
    text = scanner.extract_text(path)
    assert "유구" in text
    assert "부록" in text


def test_extract_text_rejects_unknown_suffix(tmp_path) -> None:
    path = tmp_path / "report.docx"
    path.write_text("x", encoding="utf-8")
    try:
        scanner.extract_text(path)
    except ValueError as exc:
        assert "unsupported" in str(exc)
    else:
        raise AssertionError("expected ValueError")


def test_complete_text_passes() -> None:
    text = "유구 10기, 출토유물 20점. 도면 1. 평면도. 도판 1. 유물 사진."
    result = scanner.scan_text(text)
    assert result.passed
    assert result.fatal == 0


def test_missing_required_term_is_fatal() -> None:
    text = "유구 10기, 도면 1, 도판 1"
    result = scanner.scan_text(text)
    assert "DOC_MISSING_SECTION" in codes(result)
    assert not result.passed


def test_placeholder_is_reported() -> None:
    text = "유구 OOO기, 출토유물 20점, 도면 1, 도판 1, 작성 예정"
    result = scanner.scan_text(text)
    assert "DOC_PLACEHOLDER_LEFT" in codes(result)


def test_figure_gap_is_reported() -> None:
    text = "유구 1기, 출토유물 1점, 도면 1, 도면 2, 도면 4, 도판 1"
    result = scanner.scan_text(text)
    assert "DOC_FIGURE_GAP" in codes(result)


def test_figure_duplicate_is_reported() -> None:
    text = "유구 1기, 출토유물 1점, 도판 1\n도면 1. 전경\n도면 1. 토기"
    result = scanner.scan_text(text)
    assert "DOC_FIGURE_DUPLICATE" in codes(result)


def test_citation_is_not_a_duplicate_when_captions_are_not_recognised() -> None:
    text = "유구 1기, 출토유물 1점, 도판 1\n도면 1 전경\n도면 2 주거지\n본문(도면 1 참조)"
    assert "DOC_FIGURE_DUPLICATE" not in codes(scanner.scan_text(text))


def test_gap_is_still_reported_when_captions_are_not_recognised() -> None:
    text = "유구 1기, 출토유물 1점, 도판 1\n도면 1 전경\n도면 3 주거지\n본문(도면 1 참조)"
    result = scanner.scan_text(text)
    assert "DOC_FIGURE_GAP" in codes(result)
    assert "DOC_FIGURE_DUPLICATE" not in codes(result)


@pytest.mark.parametrize("caption", ["<도면 1> 전경", "[도면 1] 전경", "도면 1. 전경", "도면 1: 전경"])
def test_known_caption_styles_ignore_citations_and_keep_duplicates(caption: str) -> None:
    base = f"유구 1기, 출토유물 1점, 도판 1\n{caption}\n본문(도면 1 참조)"
    assert "DOC_FIGURE_DUPLICATE" not in codes(scanner.scan_text(base))
    assert "DOC_FIGURE_DUPLICATE" in codes(scanner.scan_text(f"{base}\n{caption}"))


def test_figure_start_is_reported() -> None:
    text = "유구 1기, 출토유물 1점, 도면 2, 도판 1"
    result = scanner.scan_text(text)
    assert "DOC_FIGURE_START" in codes(result)


def test_empty_document_is_fatal() -> None:
    result = scanner.scan_text("   ")
    assert "DOC_EMPTY" in codes(result)
    assert not result.passed


def test_scan_paths_handles_bad_zip(tmp_path) -> None:
    path = tmp_path / "broken.hwpx"
    path.write_text("not a zip", encoding="utf-8")
    results = scanner.scan_paths([path])
    assert "DOC_UNREADABLE" in codes(results[0])
