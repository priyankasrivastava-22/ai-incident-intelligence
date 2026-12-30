from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from backend.app.core.exceptions import unhandled_exception_handler
from backend.app.api.v1.router import router as v1_router


FRONTEND_DIR = Path(__file__).resolve().parents[2] / "frontend"


@asynccontextmanager
async def lifespan(app: FastAPI):
    print("AI Incident Intelligence API starting...")
    yield
    print("AI Incident Intelligence API shutting down...")


app = FastAPI(
    title="AI Incident Intelligence",
    description="AI-powered incident detection, analysis, and intelligence platform.",
    version="1.0.0",
    lifespan=lifespan,
)


app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


app.add_exception_handler(Exception, unhandled_exception_handler)
app.include_router(v1_router)


@app.get("/health")
async def health_check():
    return {"status": "healthy"}


@app.get("/api/health")
async def api_health_check():
    return {
        "status": "healthy",
        "api_version": "v1",
    }


# Serve the frontend after registering API and health routes.
app.mount(
    "/",
    StaticFiles(directory=str(FRONTEND_DIR), html=True),
    name="frontend",
)
