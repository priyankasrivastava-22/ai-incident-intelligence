from uuid import UUID

from pydantic import BaseModel, Field


class CopilotRequest(BaseModel):
    """Validate an incident investigation question."""

    message: str = Field(
        min_length=1,
        max_length=4000,
    )


class CopilotResponse(BaseModel):
    """Structured response from the incident investigation copilot."""

    incident_id: UUID
    user_message_id: UUID
    copilot_message_id: UUID
    question: str
    answer: str

    summary: str
    evidence_explanation: str
    root_cause_explanation: str
    impact_explanation: str

    recommendations: list[str]
    investigation_guidance: list[str]
    uncertainty: list[str]

    evidence_count: int
    signal_count: int

    generator: str
    generation_type: str
