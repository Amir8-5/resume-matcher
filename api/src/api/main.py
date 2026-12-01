from fastapi import APIRouter, FastAPI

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


app.include_router(router)
