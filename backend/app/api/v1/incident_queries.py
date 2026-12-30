from math import ceil

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from backend.app.core.database import get_db
from backend.app.core.dependencies import get_current_user
from backend.app.models.user import User
from backend.app.repositories.incident_repository import IncidentRepository
from backend.app.schemas.incident import IncidentListItem, IncidentListResponse


router = APIRouter(
    prefix="/incidents",
    tags=["Incident Management"],
)


@router.get("", response_model=IncidentListResponse)
def list_incidents(
    status: str | None = Query(default=None, min_length=1, max_length=30),
    severity: str | None = Query(default=None, min_length=1, max_length=20),
    service: str | None = Query(default=None, min_length=1, max_length=100),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    repository = IncidentRepository(db)

    items, total = repository.list_incidents(
        status=status,
        severity=severity,
        service=service,
        offset=(page - 1) * page_size,
        limit=page_size,
    )

    return IncidentListResponse(
        items=[IncidentListItem.model_validate(item) for item in items],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=ceil(total / page_size) if total else 0,
    )
