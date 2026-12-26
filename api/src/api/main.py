from fastapi import APIRouter, FastAPI
from fastapi.exceptions import RequestValidationError

from api import health, jobs, matches, resumes
from api.body_limit import BodyLimitMiddleware
from api.errors import ApiError, api_error_handler, validation_error_handler

API_PREFIX = "/api/v1"

app = FastAPI(
    title="Resume matcher API",
    version="0.1.0",
    openapi_url=f"{API_PREFIX}/openapi.json",
    docs_url=f"{API_PREFIX}/docs",
    redoc_url=None,
)

app.add_exception_handler(ApiError, api_error_handler)
app.add_exception_handler(RequestValidationError, validation_error_handler)
app.add_middleware(BodyLimitMiddleware, skip=f"{API_PREFIX}/resumes")

router = APIRouter(prefix=API_PREFIX)
router.include_router(health.router)
router.include_router(jobs.router)
router.include_router(resumes.router)
router.include_router(matches.router)
app.include_router(router)
