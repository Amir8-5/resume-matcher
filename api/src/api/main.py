from fastapi import APIRouter, FastAPI

from api import jobs

API_PREFIX = "/api/v1"

app = FastAPI(
    title="Resume matcher API",
    version="0.1.0",
    openapi_url=f"{API_PREFIX}/openapi.json",
    docs_url=f"{API_PREFIX}/docs",
    redoc_url=None,
)

router = APIRouter(prefix=API_PREFIX)


@router.get("/healthz")
def healthz() -> dict[str, str]:
    return {"status": "ok"}


router.include_router(jobs.router)
app.include_router(router)
