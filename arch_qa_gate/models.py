"""Shared data models for arch_qa_gate.

All checks return a :class:`CheckResult`; the CLI aggregates them into a
single JSON/Markdown/HTML report through :func:`build_report`.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Iterable

TOOL_NAME = "arch_qa_gate"
TOOL_VERSION = "0.1.0"


class Severity(str, Enum):
    INFO = "info"
    WARN = "warn"
    FATAL = "fatal"


@dataclass
class Finding:
    code: str
    severity: Severity
    message: str
    location: str = ""
    evidence: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["severity"] = self.severity.value
        return data


@dataclass
class CheckResult:
    name: str
    findings: list[Finding] = field(default_factory=list)

    def add(
        self,
        code: str,
        severity: Severity,
        message: str,
        location: str = "",
        **evidence: Any,
    ) -> Finding:
        finding = Finding(
            code=code,
            severity=severity,
            message=message,
            location=location,
            evidence=dict(evidence),
        )
        self.findings.append(finding)
        return finding

    @property
    def fatal(self) -> int:
        return sum(1 for f in self.findings if f.severity is Severity.FATAL)

    @property
    def warn(self) -> int:
        return sum(1 for f in self.findings if f.severity is Severity.WARN)

    @property
    def info(self) -> int:
        return sum(1 for f in self.findings if f.severity is Severity.INFO)

    @property
    def passed(self) -> bool:
        return self.fatal == 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "passed": self.passed,
            "fatal": self.fatal,
            "warn": self.warn,
            "info": self.info,
            "findings": [f.to_dict() for f in self.findings],
        }


def build_report(
    results: Iterable[CheckResult],
    *,
    inputs: Iterable[str] | None = None,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Aggregate check results into a serialisable report payload."""
    result_list = list(results)
    fatal = sum(r.fatal for r in result_list)
    warn = sum(r.warn for r in result_list)
    info = sum(r.info for r in result_list)
    return {
        "tool": TOOL_NAME,
        "version": TOOL_VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "inputs": list(inputs or []),
        "summary": {
            "checks": len(result_list),
            "passed": sum(1 for r in result_list if r.passed),
            "failed": sum(1 for r in result_list if not r.passed),
            "fatal": fatal,
            "warn": warn,
            "info": info,
        },
        "results": [r.to_dict() for r in result_list],
        "extra": dict(extra or {}),
    }
