from fastapi import APIRouter

from backend.app.api.v1.admin import router as admin_router
from backend.app.api.v1.auth import router as auth_router
from backend.app.api.v1.incidents import router as incidents_router
from backend.app.api.v1.logs import router as logs_router
from backend.app.api.v1.log_analytics import router as log_analytics_router
from backend.app.api.v1.anomalies import router as anomalies_router
from backend.app.api.v1.incident_queries import router as incident_queries_router
from backend.app.api.v1.incident_details import router as incident_details_router


router = APIRouter(
    prefix="/api/v1",
)


router.include_router(auth_router)
router.include_router(admin_router)
router.include_router(logs_router)
router.include_router(log_analytics_router)
router.include_router(incidents_router)
router.include_router(incident_queries_router)
router.include_router(incident_details_router)
router.include_router(anomalies_router)


@router.get("/health")
async def health_check_v1():
    return {
        "status": "healthy",
        "version": "v1",
    }
