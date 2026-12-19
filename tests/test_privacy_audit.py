"""Muse 2 HWPX privacy masking criteria regression tests (5 cases)."""
from __future__ import annotations

import zipfile
from pathlib import Path

from arch_qa_gate import privacy_audit, v03


def _hwpx(path: Path, body: str, extra_entries: dict[str, str] | None = None) -> Path:
    v03.create_mock_hwpx(path, body)
    if extra_entries:
        with zipfile.ZipFile(path, "a") as archive:
            for name, text in extra_entries.items():
                archive.writestr(name, text.encode("utf-8"))
    return path


def _codes(path: Path) -> set[str]:
    text, _ = v03.parse_hwpx(path)
    meta = privacy_audit.read_hwpx_metadata_text(path)
    audit = privacy_audit.audit_privacy_texts(text, meta, path.name)
    return {finding.code for finding in audit.findings}


def test_case1_owner_name_and_lot_address_together(tmp_path: Path) -> None:
    path = _hwpx(
        tmp_path / "case1.hwpx",
        "조사개요 유구 유물. 토지소유자: 홍길동, 지번 주소: 충남 부여군 규암면 합정리 123-4.",
    )
    codes = _codes(path)
    assert {"PII_LAND_OWNER_NAME", "PII_LAND_LOT_ADDRESS", "PRIVACY_MASK_REQUIRED"} <= codes
    audit = privacy_audit.audit_privacy_texts(
        "조사개요 유구 유물. 토지소유자: 홍길동, 지번 주소: 충남 부여군 규암면 합정리 123-4.",
        "",
        "case1.hwpx",
    )
    assert all("홍길동" not in finding.message for finding in audit.findings)
    assert all("123-4" not in finding.message for finding in audit.findings)
    assert audit.blocked is True


def test_case2_personal_email_flagged_but_institutional_mail_exempt(tmp_path: Path) -> None:
    personal = _hwpx(tmp_path / "personal.hwpx", "조사개요 유구 유물. 문의: hong.gildong@gmail.com")
    institutional = _hwpx(tmp_path / "org.hwpx", "조사개요 유구 유물. 문의: contact@chnmc.or.kr")
    assert "PII_EMAIL" in _codes(personal)
    assert "PII_EMAIL" not in _codes(institutional)
    named_org = _hwpx(tmp_path / "named_org.hwpx", "조사개요 유구 유물. 담당: hong.gildong@chnmc.or.kr")
    assert "PII_EMAIL" in _codes(named_org)


def test_case3_real_name_only_in_hwpx_metadata_is_caught(tmp_path: Path) -> None:
    path = _hwpx(
        tmp_path / "meta_only.hwpx",
        "조사개요 유구 유물. 본문은 마스킹 완료.",
        extra_entries={"Contents/content.hpf": "<opf:metadata><dc:creator>홍길동</dc:creator></opf:metadata>"},
    )
    codes = _codes(path)
    assert {"PII_METADATA_LEAK", "PRIVACY_MASK_REQUIRED"} <= codes


def test_case4_historical_figure_is_not_false_positive(tmp_path: Path) -> None:
    path = _hwpx(
        tmp_path / "history.hwpx",
        "조사개요 유구 유물. 토지소유자: 정약용 (역사 인물 기록 인용).",
    )
    codes = _codes(path)
    assert "PII_LAND_OWNER_NAME" not in codes
    assert "PRIVACY_MASK_REQUIRED" not in codes


def test_case5_masked_values_and_approval_unblock(tmp_path: Path) -> None:
    body = "조사개요 유구 유물. 토지소유자: 홍** , 지번 주소: 충남 부여군 규암면 합정리 ***."
    assert privacy_audit.audit_privacy_texts(body, "", "masked.hwpx").blocked is False
    raw = "조사개요 유구 유물. 메일: hong.gildong@gmail.com"
    approved = privacy_audit.audit_privacy_texts(raw, "", "approved.hwpx", approved=True)
    assert approved.blocked is False
    assert "PRIVACY_MASK_REQUIRED" not in {f.code for f in approved.findings}
    blocked = privacy_audit.audit_privacy_texts(raw, "", "blocked.hwpx")
    assert blocked.blocked is True
    assert "PRIVACY_MASK_REQUIRED" in {f.code for f in blocked.findings}


def test_privacy_gate_appears_in_v03_report_for_unmasked_owner_and_mail(tmp_path: Path) -> None:
    path = _hwpx(
        tmp_path / "report.hwpx",
        "조사개요 유구 유물. 토지소유자: 홍길동, 지번 주소: 충남 부여군 규암면 합정리 123-4, "
        "메일: hong.gildong@gmail.com",
    )
    assert path.exists()
    body_text, _ = v03.parse_hwpx(path)
    audit = privacy_audit.audit_privacy_texts(
        body_text,
        privacy_audit.read_hwpx_metadata_text(path),
        path.name,
    )
    codes = {finding.code for finding in audit.findings}
    assert {"PII_LAND_OWNER_NAME", "PII_LAND_LOT_ADDRESS", "PII_EMAIL", "PRIVACY_MASK_REQUIRED"} <= codes
