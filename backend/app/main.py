
"""ASGI composition root for QualityMind AI."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.failure_analysis import router as failure_analysis_router
from app.api.v1.test_design import router as test_design_router
from app.api.v1.automation_hub import router as automation_hub_router
from app.api.v1.execution_evidence import router as execution_evidence_router
from app.api.v1.risk import router as risk_router
from app.api.v1.traceability import router as traceability_router
from app.api.v1.releases import router as releases_router
from app.api.v1.release_challenges import router as challenges_router
from app.api.v1.quality_analysis import router as quality_router
from app.api.v1.ai_analysis import router as ai_router
from app.api.v1.imports import router as imports_router
from app.api.v1.requirements import router as requirements_router
from app.api.v1.acceptance_criteria import router as acceptance_criteria_router
from app.core.config import get_cors_origins

from fastapi import Depends, Request
from fastapi.exceptions import RequestValidationError
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.responses import JSONResponse
from app.access import authorize, router as access_router

app = FastAPI(
    dependencies=[Depends(authorize)], openapi_url=None, redirect_slashes=False,
    title="QualityMind AI",
    description="Enterprise AI-Powered Quality Engineering Platform",
    version="0.1.0",
)

# Allow only explicitly configured frontend origins.
app.add_middleware(
    CORSMiddleware,
    allow_origins=get_cors_origins(),
    allow_credentials=False,
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["Content-Type"],
)

@app.middleware("http")
async def private_response(request, call_next):
    response = await call_next(request)
    response.headers["Cache-Control"] = "private, no-store"
    return response


@app.exception_handler(RequestValidationError)
async def validation(request: Request, exc):
    if request.url.path.startswith("/access/"):
        return JSONResponse({"detail": "Invalid request"}, status_code=422)
    return await request_validation_exception_handler(request, exc)


app.include_router(access_router)
app.include_router(requirements_router)
app.include_router(imports_router)
app.include_router(ai_router)
app.include_router(quality_router)
app.include_router(releases_router)
app.include_router(challenges_router)
app.include_router(acceptance_criteria_router)
app.include_router(test_design_router)
app.include_router(automation_hub_router)
app.include_router(execution_evidence_router)
app.include_router(failure_analysis_router)
app.include_router(risk_router)
app.include_router(traceability_router)


@app.get("/health")
def health_check():
    return {"status": "ok"}
