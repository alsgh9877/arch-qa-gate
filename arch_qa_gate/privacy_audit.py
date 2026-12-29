"""HWPX privacy masking audit (Muse 2 Phase 2 criteria, 2026-12-19).

This module implements the A/B/C privacy grading requested for public
institution excavation deliverables without ever storing matched raw values in
finding messages or logs. Only the Python standard library is used.

Grade A (blocks release until masked or an approval record exists):
  * resident registration number (RRN)
  * personal mobile phone number
  * personal e-mail address (institutional representative mail is exempt)
  * land-owner name after an owner label (historical figures are exempt)
  * lot-number address after a jibun/address label
  * PII or real names found only in HWPX metadata (headers, preview text, zip comment)

Grade B (review):
  * worker/surveyor name in the body text
"""
from __future__ import annotations

import re
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, Mapping

# 1-4: Korean nationals, 5-8: registered foreign residents.
PII_RRN_RE = re.compile(r"\b\d{6}-[1-8]\d{6}\b")
PII_PHONE_RE = re.compile(r"\b01[016789]-\d{3,4}-\d{4}\b")
EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
OWNER_LABEL_RE = re.compile(r"(?:토지\s*소유자|소유자\s*성명|소유자)\s*[:：]\s*([가-힣]{2,4})")
# A site's own 소재지 is required report content, so it is not matched here.
LOT_LABEL_RE = re.compile(r"(?:지번\s*주소|지번)\s*[:：]\s*([^\n,;]{2,40})")
OWNER_ADDRESS_RE = re.compile(
    r"(?:토지\s*)?소유(?:자|주)\s*(?:의\s*)?(?:주소|소재지|거주지)\s*[:：]\s*([^\n,;]{2,40})"
)
LOT_NUMBER_RE = re.compile(r"\d+(?:-\d+)?")
WORKER_LABEL_RE = re.compile(r"(?:조사원|작성자|담당자|연구원|조사자)\s*(?:성명)?\s*[:：]\s*([가-힣]{2,4})")
METADATA_NAME_RE = re.compile(
    r"(?:dc:creator|creator|author|lastModifiedBy|조사원|작성자|담당자|성명|이름)"
    r"[^가-힣A-Za-z]{0,16}([가-힣]{2,4})"
)

PII_LABELS: dict[str, str] = {
    "PII_RRN": "주민등록번호",
    "PII_PHONE": "휴대전화번호",
    "PII_EMAIL": "개인 이메일 주소",
    "PII_LAND_OWNER_NAME": "토지소유자 성명",
    "PII_LAND_LOT_ADDRESS": "지번 주소",
    "PII_METADATA_LEAK": "HWPX 메타데이터 내 개인정보",
    "PII_WORKER_NAME": "조사원 성명",
    "PII_LAND_OWNER_REVIEW": "역사 인물과 이름이 같은 토지소유자, 동명이인 확인",
}

GRADE_A_CODES = frozenset(
    {
        "PII_RRN",
        "PII_PHONE",
        "PII_EMAIL",
        "PII_LAND_OWNER_NAME",
        "PII_LAND_LOT_ADDRESS",
        "PII_METADATA_LEAK",
    }
)
GRADE_B_CODES = frozenset({"PII_WORKER_NAME", "PII_LAND_OWNER_REVIEW"})

# Historical figures and generic status words are not living data subjects.
HISTORICAL_EXCEPTIONS = frozenset(
    {
        "정약용",
        "김정호",
        "최치원",
        "이규보",
        "세종대왕",
        "흥선대원군",
        "장영실",
        "허준",
        "이순신",
        "김홍도",
        "신윤복",
        "박지원",
        "정조",
        "영조",
        "태조",
        "왕건",
        "견훤",
        "궁예",
        "의천",
        "원효",
        "일연",
        "안중근",
        "윤봉길",
        "유관순",
        "김구",
        "단군",
        "국유",
        "공유",
        "민유",
        "사유",
        "미상",
        "불명",
    }
)
# Exempt words that can never be a living person's name.
STATUS_WORDS = frozenset({"국유", "공유", "민유", "사유", "미상", "불명"})

FREE_MAIL_DOMAINS = frozenset(
    {
        "gmail.com",
        "naver.com",
        "daum.net",
        "hanmail.net",
        "kakao.com",
        "nate.com",
        "hotmail.com",
        "outlook.com",
        "yahoo.com",
        "icloud.com",
        "proton.me",
        "protonmail.com",
    }
)
INSTITUTIONAL_LOCAL_PARTS = frozenset(
    {
        "contact",
        "info",
        "admin",
        "office",
        "museum",
        "excavation",
        "research",
        "support",
        "webmaster",
        "pr",
        "press",
        "help",
        "official",
        "master",
        "manager",
        "team",
        "mail",
        "email",
        "news",
        "media",
        "service",
        "center",
        "institute",
        "division",
        "heritage",
        "archaeology",
    }
)


@dataclass(frozen=True)
class PrivacyFinding:
    """A privacy finding with counts only; raw values are never stored."""

    code: str
    severity: str
    grade: str
    message: str
    target: str

    def to_dict(self) -> dict[str, str]:
        return {
            "code": self.code,
            "severity": self.severity,
            "grade": self.grade,
            "message": self.message,
            "target": self.target,
        }


@dataclass
class PrivacyAudit:
    findings: list[PrivacyFinding] = field(default_factory=list)
    approved: bool = False

    @property
    def blocking_findings(self) -> list[PrivacyFinding]:
        return [f for f in self.findings if f.grade == "A"]

    @property
    def blocked(self) -> bool:
        return bool(self.blocking_findings) and not self.approved


def is_institutional_email(email: str) -> bool:
    """Return True for generic institutional representative e-mail only.

    Free-mail domains and named personal mailboxes inside institutions are
    treated as personal. Only generic local parts on non-free domains pass.
    """
    local, _, domain = email.partition("@")
    domain_l = domain.lower().strip(".")
    local_l = local.lower().strip(".")
    if not domain_l or domain_l in FREE_MAIL_DOMAINS:
        return False
    return local_l in INSTITUTIONAL_LOCAL_PARTS


def _is_masked(value: str) -> bool:
    return "*" in value or "비공개" in value or value.strip() in ("", "-")


def find_pii_counts(
    text: str,
    *,
    exceptions: Iterable[str] = HISTORICAL_EXCEPTIONS,
) -> dict[str, int]:
    """Return unmasked PII counts per code; no raw values are returned."""
    exempt = set(exceptions)
    counts: dict[str, int] = {}

    rrn = len(PII_RRN_RE.findall(text))
    if rrn:
        counts["PII_RRN"] = rrn

    phone = len(PII_PHONE_RE.findall(text))
    if phone:
        counts["PII_PHONE"] = phone

    personal_mail = sum(1 for email in EMAIL_RE.findall(text) if not is_institutional_email(email))
    if personal_mail:
        counts["PII_EMAIL"] = personal_mail

    owner_hits = [name for name in OWNER_LABEL_RE.findall(text) if name not in exempt]
    if owner_hits:
        counts["PII_LAND_OWNER_NAME"] = len(owner_hits)
    namesakes = [name for name in OWNER_LABEL_RE.findall(text) if name in exempt - STATUS_WORDS]
    if namesakes:
        counts["PII_LAND_OWNER_REVIEW"] = len(namesakes)

    lot_hits = 0
    for value in LOT_LABEL_RE.findall(text) + OWNER_ADDRESS_RE.findall(text):
        if _is_masked(value):
            continue
        if LOT_NUMBER_RE.search(value):
            lot_hits += 1
    if lot_hits:
        counts["PII_LAND_LOT_ADDRESS"] = lot_hits

    worker_hits = [name for name in WORKER_LABEL_RE.findall(text) if name not in exempt]
    if worker_hits:
        counts["PII_WORKER_NAME"] = len(worker_hits)

    return counts


def find_metadata_leaks(
    metadata_text: str,
    *,
    exceptions: Iterable[str] = HISTORICAL_EXCEPTIONS,
) -> dict[str, int]:
    """Return metadata-only PII/name counts (headers, preview, zip comment)."""
    counts: dict[str, int] = {}
    for code, count in find_pii_counts(metadata_text, exceptions=exceptions).items():
        if code != "PII_WORKER_NAME":
            counts[f"{code}_META"] = count
    exempt = set(exceptions)
    names = [name for name in METADATA_NAME_RE.findall(metadata_text) if name not in exempt]
    if names:
        counts["METADATA_REAL_NAME"] = len(names)
    return counts


def read_hwpx_metadata_text(path: str | Path) -> str:
    """Join all non-section text entries from an HWPX archive.

    Headers, settings, content.hpf, preview text, and the zip comment are
    included because masking only section XML leaves these paths leaking.
    """
    target = Path(path)
    chunks: list[str] = []
    with zipfile.ZipFile(target) as archive:
        comment = archive.comment.decode("utf-8", errors="ignore")
        if comment.strip():
            chunks.append(comment)
        for name in sorted(archive.namelist()):
            if name.startswith("Contents/section") and name.endswith(".xml"):
                continue
            if name.endswith("/") or name == "mimetype":
                continue
            lower = name.lower()
            if lower.endswith((".xml", ".hpf", ".txt", ".json", ".rdf", ".cff")):
                chunks.append(archive.read(name).decode("utf-8", errors="ignore"))
    return "\n".join(chunks)


def make_issue_messages(
    counts: Mapping[str, int],
    target: str,
    *,
    metadata: bool = False,
) -> list[PrivacyFinding]:
    """Convert counts (never raw values) into graded findings."""
    findings: list[PrivacyFinding] = []
    for key, count in sorted(counts.items()):
        if metadata and key.endswith("_META"):
            code = key[: -len("_META")]
        elif key == "METADATA_REAL_NAME":
            code = "PII_METADATA_LEAK"
        else:
            code = key
        if code in GRADE_A_CODES:
            grade, severity = "A", "ERROR"
        elif code in GRADE_B_CODES:
            grade, severity = "B", "WARNING"
        else:
            code, grade, severity = "PII_METADATA_LEAK", "A", "ERROR"
        label = PII_LABELS.get(code, code)
        where = "메타데이터" if metadata else "본문"
        findings.append(
            PrivacyFinding(
                code=code,
                severity=severity,
                grade=grade,
                message=f"미마스킹 개인정보({code}, {label}) {count}건 감지 ({where}).",
                target=target,
            )
        )
    return findings


def audit_privacy_texts(
    body_text: str,
    metadata_text: str,
    target: str,
    *,
    exceptions: Iterable[str] = HISTORICAL_EXCEPTIONS,
    approved: bool = False,
) -> PrivacyAudit:
    """Audit decoded body and metadata text and return graded findings."""
    audit = PrivacyAudit(approved=approved)
    audit.findings.extend(
        make_issue_messages(find_pii_counts(body_text, exceptions=exceptions), target)
    )
    lead_keys = {"PII_RRN", "PII_PHONE", "PII_EMAIL", "PII_LAND_OWNER_NAME", "PII_LAND_LOT_ADDRESS"}
    meta_counts = {
        key: count
        for key, count in find_metadata_leaks(metadata_text, exceptions=exceptions).items()
        if key.endswith("_META") and key[: -len("_META")] in lead_keys
    }
    audit.findings.extend(make_issue_messages(meta_counts, target, metadata=True))
    real_names = find_metadata_leaks(metadata_text, exceptions=exceptions).get("METADATA_REAL_NAME", 0)
    if real_names:
        audit.findings.append(
            PrivacyFinding(
                code="PII_METADATA_LEAK",
                severity="ERROR",
                grade="A",
                message=f"HWPX 메타데이터에 실명/작성자 정보 {real_names}건 잔존 — 배포본에서 제거 필요.",
                target=target,
            )
        )
    if audit.blocking_findings and not audit.approved:
        audit.findings.append(
            PrivacyFinding(
                code="PRIVACY_MASK_REQUIRED",
                severity="ERROR",
                grade="A",
                message=(
                    f"배포 전 A등급 개인정보 {len(audit.blocking_findings)}종 미마스킹 — "
                    "마스킹 후 재검수 또는 승인 기록이 필요합니다."
                ),
                target=target,
            )
        )
    return audit
