from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.core.dependencies import get_current_user
from backend.app.models.user import User
from backend.app.schemas.root_cause_analysis import RootCauseAnalysisResponse
from backend.app.services.root_cause_analysis_service import (
    RootCauseAnalysisService,
)


router = APIRouter(
    prefix="/incidents",
    tags=["Incident Management"],
)


@router.post(
    "/{incident_id}/root-cause-analysis",
    response_model=RootCauseAnalysisResponse,
)
def analyze_incident_root_cause(
    incident_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Analyze an incident using its linked evidence and correlated signals."""

    analysis_service = RootCauseAnalysisService(db)

    try:
        result = analysis_service.analyze(incident_id)

        # Persist the analysis at the API transaction boundary.
        db.commit()

        return result

    except ValueError as exc:
        db.rollback()

        if str(exc).startswith("Incident not found:"):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=str(exc),
            ) from exc

        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc

    except Exception:
        db.rollback()
        raise
