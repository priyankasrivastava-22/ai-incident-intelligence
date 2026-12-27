from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.core.dependencies import get_current_user
from backend.app.models.copilot_message import CopilotMessage
from backend.app.models.user import User
from backend.app.schemas.copilot import (
    CopilotRequest,
    CopilotResponse,
)
from backend.app.schemas.root_cause_analysis import RootCauseAnalysisResponse
from backend.app.services.copilot_context_service import CopilotContextService
from backend.app.services.copilot_response_service import CopilotResponseService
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


@router.post(
    "/{incident_id}/copilot",
    response_model=CopilotResponse,
)
def ask_incident_copilot(
    incident_id: UUID,
    request: CopilotRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Answer an incident investigation question using recorded context."""

    question = request.message.strip()

    if not question:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="message must contain non-whitespace characters",
        )

    try:
        context_service = CopilotContextService(db)
        context = context_service.build_context(
            incident_id=incident_id,
            user_id=current_user.id,
        )

        response_service = CopilotResponseService()
        result = response_service.generate_response(
            context,
            question=question,
        )

        user_message = CopilotMessage(
            user_id=current_user.id,
            incident_id=incident_id,
            role="user",
            message=question,
        )

        copilot_message = CopilotMessage(
            user_id=current_user.id,
            incident_id=incident_id,
            role="assistant",
            message=result["answer"],
        )

        db.add_all([user_message, copilot_message])
        db.flush()

        response = {
            "incident_id": incident_id,
            "user_message_id": user_message.id,
            "copilot_message_id": copilot_message.id,
            "question": question,
            **result,
        }

        # Persist both conversation messages together.
        db.commit()

        return response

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
