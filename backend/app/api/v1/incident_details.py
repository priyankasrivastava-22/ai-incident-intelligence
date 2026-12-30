from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.core.dependencies import get_current_user
from backend.app.models.user import User
from backend.app.repositories.incident_repository import IncidentRepository
from backend.app.repositories.incident_evidence_repository import (
    IncidentEvidenceRepository,
)
from backend.app.repositories.incident_signal_repository import (
    IncidentSignalRepository,
)
from backend.app.schemas.incident import IncidentListItem
from backend.app.schemas.incident_detail import (
    IncidentDetailResponse,
    IncidentEvidenceResponse,
    IncidentSignalResponse,
)


router = APIRouter(
    prefix="/incidents",
    tags=["Incident Management"],
)


@router.get(
    "/{incident_id}",
    response_model=IncidentDetailResponse,
)
def get_incident_details(
    incident_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Retrieve an incident with its linked evidence and detection signals."""

    incident_repository = IncidentRepository(db)
    incident = incident_repository.get_by_id(incident_id)

    if incident is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Incident not found: {incident_id}",
        )

    evidence_repository = IncidentEvidenceRepository(db)
    signal_repository = IncidentSignalRepository(db)

    evidence = evidence_repository.get_for_incident(incident_id)
    signals = signal_repository.get_for_incident(incident_id)

    return IncidentDetailResponse(
        incident=IncidentListItem.model_validate(incident),
        evidence=[
            IncidentEvidenceResponse.model_validate(item)
            for item in evidence
        ],
        signals=[
            IncidentSignalResponse.model_validate(item)
            for item in signals
        ],
    )
