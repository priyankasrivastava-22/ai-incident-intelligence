from pydantic import BaseModel


class RootCauseCandidateResponse(BaseModel):
    cause: str
    label: str
    heuristic_confidence: float
    evidence_ids: list[str]
    signal_ids: list[str]
    reasons: list[str]
    recommendations: list[str]


class RootCauseAnalysisResponse(BaseModel):
    analysis_id: str
    incident_id: str
    summary: str
    root_cause: str | None
    confidence: float
    confidence_type: str
    impact: str
    recommendations: list[str]
    evidence_count: int
    signal_count: int
    candidates: list[RootCauseCandidateResponse]
    model: str
