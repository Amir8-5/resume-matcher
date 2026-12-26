# Build context: repo root (the uv workspace), so core/ is available.
FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.10 /uv /uvx /bin/

ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PROJECT_ENVIRONMENT=/app/.venv
WORKDIR /app

COPY pyproject.toml uv.lock .python-version ./
COPY core core
COPY api api
COPY worker/pyproject.toml worker/pyproject.toml
RUN uv sync --frozen --no-dev --no-editable --package api

ENV PATH="/app/.venv/bin:$PATH" PYTHONUNBUFFERED=1
# Not root: this container handles files and requests from strangers.
RUN useradd --create-home --uid 1000 app
USER app
EXPOSE 8000
CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000"]
