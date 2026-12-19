from fastapi import APIRouter, FastAPI

from api import jobs, matches, resumes
from api.errors import ApiError, api_error_handler

API_PREFIX = "/api/v1"

app = FastAPI(
    title="Resume matcher API",
    version="0.1.0",
    openapi_url=f"{API_PREFIX}/openapi.json",
    docs_url=f"{API_PREFIX}/docs",
    redoc_url=None,
)

app.add_exception_handler(ApiError, api_error_handler)

router = APIRouter(prefix=API_PREFIX)


@router.get("/healthz")
def healthz() -> dict[str, str]:
    return {"status": "ok"}


router.include_router(jobs.router)
router.include_router(resumes.router)
router.include_router(matches.router)
app.include_router(router)
