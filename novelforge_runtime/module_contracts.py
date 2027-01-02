"""Pure contracts for optional read-only narrative analysis modules.

No discovery, execution, database access, or authorization is performed here.
"""
from dataclasses import dataclass
from typing import Literal, Protocol

Severity = Literal["info", "warning", "error"]


@dataclass(frozen=True)
class EvidenceRef:
    source_id: str
    source_revision: str

    def __post_init__(self):
        if not self.source_id or not self.source_revision:
            raise ValueError("Evidence requires stable source ID and revision")


@dataclass(frozen=True)
class AnalysisFinding:
    rule_id: str
    severity: Severity
    message: str
    evidence: tuple[EvidenceRef, ...]

    def __post_init__(self):
        if not self.rule_id or not self.message or not self.evidence:
            raise ValueError("Finding requires rule, message and evidence")
        if self.severity not in ("info", "warning", "error"):
            raise ValueError("Invalid severity")


@dataclass(frozen=True)
class AnalysisSnapshot:
    """Host-filtered data only; modules cannot authorize additional sources."""

    branch_id: str
    state_version: int
    authorized_evidence: tuple[EvidenceRef, ...]

    def __post_init__(self):
        if not self.branch_id or type(self.state_version) is not int or self.state_version < 0:
            raise ValueError("Invalid branch or state version")
        if len(set(self.authorized_evidence)) != len(self.authorized_evidence):
            raise ValueError("Duplicate evidence identity")


class ReadOnlyAnalysisModule(Protocol):
    module_id: str

    def analyze(self, snapshot: AnalysisSnapshot) -> tuple[AnalysisFinding, ...]: ...


def validate_findings(
    snapshot: AnalysisSnapshot, findings: tuple[AnalysisFinding, ...]
) -> tuple[AnalysisFinding, ...]:
    """Reject unapproved/stale evidence rather than silently filtering findings."""
    if type(findings) is not tuple:
        raise TypeError("Findings must be an immutable tuple")
    allowed = frozenset(snapshot.authorized_evidence)
    for finding in findings:
        if not isinstance(finding, AnalysisFinding):
            raise TypeError("Invalid finding")
        if not set(finding.evidence).issubset(allowed):
            raise ValueError("Finding references unauthorized or stale evidence")
    return findings
