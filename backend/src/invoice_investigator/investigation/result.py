"""Structured V1 results stored in the existing investigation columns."""

import json
from datetime import datetime

from pydantic import BaseModel

from ..db.v1.models import Investigation
from ..db.v1.states import InvestigationStatus


class Evidence(BaseModel):
    ref: str
    excerpt: str


class Finding(BaseModel):
    discrepancy_id: int
    check: str
    explanation: str
    evidence_refs: list[str]
    limitations: list[str]
    contradictions: list[str]
    unresolved_questions: list[str]
    interpretation: str | None = None


class Recommendation(BaseModel):
    discrepancy_id: int
    action: str
    reasoning: str


class Result(BaseModel):
    findings: list[Finding]
    evidence: list[Evidence]
    recommendations: list[Recommendation]

    def persist(self, row: Investigation) -> None:
        row.findings = self.model_dump_json(include={"findings"})
        row.evidence = [item.model_dump() for item in self.evidence]
        row.recommendation = self.model_dump_json(include={"recommendations"})


class InvestigationView(BaseModel):
    id: str
    status: InvestigationStatus
    findings: list[Finding]
    evidence: list[Evidence]
    recommendations: list[Recommendation]
    resolution_notes: str | None
    resolved_at: datetime | None

    @classmethod
    def from_record(cls, row: Investigation):
        return cls(
            id=row.id,
            status=row.status,
            evidence=[Evidence.model_validate(item) for item in row.evidence or []],
            resolution_notes=row.resolution_notes,
            resolved_at=row.resolved_at,
            findings=json.loads(row.findings)["findings"] if row.findings else [],
            recommendations=json.loads(row.recommendation)["recommendations"]
            if row.recommendation
            else [],
        )
