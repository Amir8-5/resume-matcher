# Build context: repo root (the uv workspace), so core/ is available.
FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.10 /uv /uvx /bin/

ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PROJECT_ENVIRONMENT=/app/.venv
WORKDIR /app

COPY pyproject.toml uv.lock .python-version ./
COPY core core
COPY worker worker
COPY api/pyproject.toml api/pyproject.toml
# The uv cache lives in a build cache mount, not in the image (torch alone is ~800 MB).
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --no-editable --package worker

ENV PATH="/app/.venv/bin:$PATH" PYTHONUNBUFFERED=1 HF_HOME=/app/hf
# Bake the embedding model into the image, then never reach Hugging Face at runtime.
RUN python -c "from core.embedding import Embedder; Embedder().embed_passages(['warm up'])"
ENV HF_HUB_OFFLINE=1
# Not root: this container handles files and requests from strangers.
RUN useradd --create-home --uid 1000 app
USER app
CMD ["worker"]
