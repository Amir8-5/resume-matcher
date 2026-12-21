# Resume matcher

Upload a resume, get ranked Canadian job postings, each with the resume bullets that match its requirements and the gaps it doesn't cover.

Postings come from public company job boards. Matching is vector search over resume bullets and job requirements, then a reranking step that scores how well your experience covers each job's must-haves and how well the seniority fits. The search layer sits behind a small `VectorIndex` interface. It runs on pgvector today, and a custom C++ vector engine will replace it later.

## Status

Early development; the site is targeted for December 2026.

| Milestone | What it delivers | State |
|---|---|---|
| Skeleton | Repo, Docker Compose stack, CI, health check | Done |
| M0.5 | Greenhouse ingestion for a small set of companies, jobs API, simple jobs list and detail pages | Done |
| M0 | Resume upload and parsing, embeddings, two-stage matching with explanations and gaps, accounts, alerts, deployment | In progress (upload, review and matching work; accounts, alerts and deployment to come) |
| M1 | C++ vector engine (separate repo) implementing the same `VectorIndex` interface | Planned |

What works today:

- One command loads about 6,000 postings from 26 company boards into Postgres, about 950 of them in Canada.
- `/jobs` lists the open Canadian postings with filters and pagination, and each job has a detail page.
- A second command splits those postings into must-have and nice-to-have requirements and embeds them.
- The API accepts a PDF or DOCX resume, parses it into bullets you can edit, embeds them, and ranks jobs in two stages: vector search, then how many of the required skills your resume shows and how well the job's level fits yours. Resumes are kept in Redis only and expire after an hour.

- The web app covers the same flow: upload, review your bullets and level, then see each match with the skills it shares with your resume and the ones that are missing.

Not built yet: accounts and saved resumes, nightly refresh, alerts and deployment.

## Architecture

```mermaid
flowchart LR
    browser([Browser]) --> web["web<br/>Next.js"]
    web -->|"/api/v1"| api["api<br/>FastAPI"]
    api --> pg[("Postgres + pgvector<br/>source of truth")]
    api --> redis[("Redis<br/>queue, cache, sessions")]
    worker["worker<br/>CPU-limited"] --> pg
    worker --> redis
    boards["Greenhouse<br/>job boards"] -->|ingestion| worker
```

- **web** (`web/`): Next.js (App Router, TypeScript). It talks to the API server-side, using types generated from the API's OpenAPI spec.
- **api** (`api/`): FastAPI. All routes live under `/api/v1`, and interactive docs are at `/api/v1/docs`.
- **worker** (`worker/`): background jobs, namely resume parsing and embedding, and job ingestion. It runs in its own container with a CPU limit so heavy work can't starve the API. Ingestion runs as a one-off command for now. The long-running process is an [RQ](https://python-rq.org) worker that parses and embeds uploaded resumes from a Redis queue.
- **core** (`core/`): Python code shared by the api and worker: settings, the SQLAlchemy models, database sessions and the Alembic migrations. It also holds the `VectorIndex` interface, the embedding code and the Redis resume store.
- **Postgres + pgvector** is the source of truth and keeps every vector, so any search index can be rebuilt from it. **Redis** holds queues, caches and sessions.
- **Search goes only through `VectorIndex`** (`upsert`, `delete`, `search`). pgvector implements it now; the M1 C++ engine will implement the same interface without changes elsewhere.

## Data sources

Job postings come from the public [Greenhouse Job Board API](https://docs.greenhouse.io/job-board.html), the read-only API that companies use to power their own careers pages. It needs no key. The companies are listed in [`worker/seeds/greenhouse.toml`](worker/seeds/greenhouse.toml). Ingestion makes one request per company, spaces requests out (about one per second), and sends back each board's ETag so unchanged boards are skipped. A posting counts as Canadian if its location or any of its offices is in Canada, including "Remote Canada". The app stores postings so it can search them, but will show only a short snippet of each description and link every listing back to the original posting on the company's board.

## Running locally

### Prerequisites

- [Docker Desktop](https://www.docker.com/products/docker-desktop/) (or Docker Engine with Compose v2)
- To develop outside Docker you also need Python 3.12 with [uv](https://docs.astral.sh/uv/), and Node.js 22 with pnpm 10 (`corepack enable` installs the pnpm version pinned in `web/package.json`)

### Run the whole stack

```sh
git clone https://github.com/Amir8-5/resume-matcher.git
cd resume-matcher
docker compose up -d --build --wait
```

Then open:

- Web app: http://localhost:3000
- API docs: http://localhost:8000/api/v1/docs
- Health check: http://localhost:8000/api/v1/healthz

Compose starts Postgres and Redis, runs the database migrations (the one-shot `migrate` service), then starts the api, worker and web containers. Stop the stack with `docker compose down`. Add `-v` to also delete the database volume.

| Service | Host port |
|---|---|
| web | 3000 |
| api | 8000 |
| Postgres | **5433** (container port 5432) |
| Redis | 6379 |

Postgres is published on 5433 so it doesn't clash with a Postgres already installed on 5432. To change ports or the database credentials, copy `.env.example` to `.env` and edit it.

### Load job postings

The database starts empty. Fetch the seeded Greenhouse boards (26 companies, about 30 seconds):

```sh
docker compose run --rm worker worker ingest-greenhouse
```

Running it again only downloads boards that changed. Useful options:

```sh
docker compose run --rm worker worker ingest-greenhouse --token faire   # one board (repeat --token for more)
docker compose run --rm worker worker ingest-greenhouse --force         # ignore ETags, re-process everything
```

Outside Docker, the same command is `uv run worker ingest-greenhouse`.

### Embed the postings

Matching needs embedded jobs. This splits each open Canadian posting written in English into requirements and embeds them with `e5-small-v2` on the CPU:

```sh
docker compose run --rm worker worker embed-jobs
```

It also works out each job's level (intern to staff) from its title and the years of experience it asks for. Running it again only embeds postings that changed, and refreshes the levels. Add `--force` to rebuild all of them, or `--limit 50` to try a few first.

### Try matching

Upload a resume, then use the returned `id` to check its status and get matches. The [API docs](http://localhost:8000/api/v1/docs) list every option.

```sh
curl -F "file=@resume.pdf" http://localhost:8000/api/v1/resumes
curl http://localhost:8000/api/v1/resumes/<id>           # wait for "ready"
curl http://localhost:8000/api/v1/resumes/<id>/matches
```

### Develop with hot reload

Run the databases in Docker and the app code on your machine:

```sh
docker compose up -d postgres redis   # databases only
uv sync                               # Python deps for core, api, worker + dev tools
uv run migrate                        # create or upgrade the schema
uv run uvicorn api.main:app --reload  # API on http://localhost:8000
uv run worker                         # resume worker (RQ); needed for uploads to finish
```

In a second terminal:

```sh
cd web
pnpm install
pnpm dev                              # web on http://localhost:3000
```

The web app calls the API at `http://localhost:8000` by default. Set `API_INTERNAL_URL` to point it elsewhere. If the full Compose stack is also running, stop its `api` and `web` containers first (`docker compose stop api web`) so the ports are free.

### Codespaces

The repo includes a dev container. Open it in GitHub Codespaces (**Code → Codespaces → Create codespace**). It installs the toolchain and starts the full stack automatically, and the web app opens on the forwarded port 3000.

## Development

### Tests and checks

Python tests run against a real Postgres and Redis. Start them first with `docker compose up -d postgres redis`; the tests create and reset their own `resume_matcher_test` database and use Redis database 15, which they flush.

```sh
uv run pytest                                              # all Python tests
uv run pytest api/tests/test_healthz.py::test_healthz_ok   # a single test
uv run ruff check .
uv run ruff format .
```

```sh
cd web
pnpm test                                                  # Vitest
pnpm vitest run app/health-status.test.tsx -t "ok"         # a single test
pnpm lint
pnpm typecheck
pnpm build
```

### Database migrations

Models live in `core/src/core/models.py`. After changing them:

```sh
uv run migrate revision -m "describe the change"   # autogenerate a migration
uv run migrate                                     # apply it
uv run migrate downgrade -1                        # roll back one step
```

A test fails if the models and migrations drift apart.

### CI

GitHub Actions runs on every push to `main` and on every pull request:

- **python**: ruff, plus pytest against a pgvector service
- **web**: lint, typecheck, Vitest, production build
- **compose**: builds and boots the whole stack, then checks the health endpoint and the home page

## Repository layout

```
api/        FastAPI service
core/       shared Python: settings, models, DB sessions, migrations
worker/     background worker
web/        Next.js frontend
db/init/    SQL run when the Postgres volume is first created
.devcontainer/  Codespaces / dev container setup
```
