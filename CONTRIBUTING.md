# Contributing to Clothss

Thank you for your interest in contributing! This document covers how to set up your environment, the branching strategy, coding conventions, and how to submit a pull request.

---

## Table of Contents

- [Code of Conduct](#code-of-conduct)
- [Getting Started](#getting-started)
- [Branching Strategy](#branching-strategy)
- [Development Workflow](#development-workflow)
- [Writing Tests](#writing-tests)
- [Coding Conventions](#coding-conventions)
- [Submitting a Pull Request](#submitting-a-pull-request)
- [Areas That Need Help](#areas-that-need-help)

---

## Code of Conduct

Be kind, collaborative, and constructive. We welcome contributors of all experience levels.

---

## Getting Started

### 1. Fork and clone

```bash
git clone https://github.com/your-username/clothss.git
cd clothss
```

### 2. Set up the backend

```bash
cd backend
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
```

### 3. Set up the frontend

```bash
cd frontend
npm install
```

### 4. Start dependent services (Postgres + Redis)

```bash
docker compose up postgres redis -d
```

### 5. Configure environment

```bash
cp .env.example .env
# Set DATABASE_URL, REDIS_URL, HF_API_KEY
```

### 6. Run migrations

```bash
cd backend
alembic upgrade head
```

---

## Branching Strategy

| Branch | Purpose |
|---|---|
| `main` | Stable, always deployable |
| `feature/<name>` | New features |
| `fix/<name>` | Bug fixes |
| `chore/<name>` | Dependencies, CI, docs |

Branch from `main`, open a PR back to `main`.

---

## Development Workflow

### Backend changes

1. Make your change in `backend/app/`
2. Write tests in `backend/tests/` — **tests are required for all new behaviour**
3. Run the test suite: `cd backend && pytest`
4. Ensure no linting errors: `cd backend && python -m py_compile app/**/*.py`

### Frontend changes

1. Make your change in `frontend/src/`
2. Run the dev server and test in a browser: `npm run dev`
3. Check for TypeScript errors: `npm run build`

### Adding a new scraper

1. Create `backend/app/scrapers/marketplaces/<name>.py` (or `editorial/`)
2. Subclass `BaseScraper` and implement `scrape_listings()` and `scrape_outfits()`
3. Add the scraper to the appropriate Celery task in `backend/app/scrapers/tasks.py`
4. Write tests in `backend/tests/test_scraper_<name>.py` — at minimum test `_parse_*` methods and `scrape_outfits()`
5. Document it in `README.md` under Scrapers

### Adding an API endpoint

1. Add the route to the appropriate file in `backend/app/api/routes/`
2. Add a `@limiter.limit(...)` decorator with an appropriate limit
3. Add Pydantic schema validation for all inputs
4. Add integration tests in `backend/tests/test_api_<resource>.py`

---

## Writing Tests

All tests live in `backend/tests/`. The naming convention is:

| File | Contents |
|---|---|
| `test_preference_engine.py` | Unit tests for the scoring/update logic |
| `test_deck_curator.py` | Unit tests for deck assembly |
| `test_scraper_<name>.py` | Unit tests for scraper parsing methods |
| `test_api_<resource>.py` | Integration tests for API endpoints |
| `test_api_security.py` | Cross-cutting security assertions |

### Rules

- **Every new public function/method needs at least one test.**
- **Every new API endpoint needs: 200 happy path, 404/422 error paths, input validation.**
- **Every new scraper needs: parser unit tests, `scrape_outfits()` stub test.**
- Tests must not make real network calls. Mock httpx/Playwright.
- Tests must not require a running database. Mock `AsyncSession`.

### Running tests

```bash
cd backend
pytest                           # all tests
pytest -v                        # verbose output
pytest tests/test_preference_engine.py   # single file
pytest -k "TestScoreOutfit"      # single class
pytest --tb=short                # compact tracebacks
```

---

## Coding Conventions

### Python

- Type hints on all public functions
- `async/await` throughout — no blocking I/O in request path
- Use SQLAlchemy 2.0 `select()` style, not legacy `session.query()`
- Logging: `logger = logging.getLogger(__name__)` in each module
- Constants in `UPPER_SNAKE_CASE` at module level, with a comment explaining the value

### TypeScript / React

- Functional components only (no class components)
- Use React Query for all server state; Zustand only for pure client state
- API calls go through `src/lib/api.ts` — never `fetch()` directly in components
- Prefer named exports over default exports for components

### Git commits

Follow [Conventional Commits](https://www.conventionalcommits.org/):

```
feat: add Vinted scraper
fix: correct time decay formula for vectors older than 365 days
chore: update pgvector to 0.4.0
docs: add self-hosted CLIP setup guide
test: add unit tests for NikeScraper._parse_product
```

---

## Submitting a Pull Request

1. Ensure `pytest` passes with no failures
2. Ensure the TypeScript build compiles: `npm run build`
3. Fill out the PR template (it will appear automatically)
4. Link the related issue if one exists
5. Request a review from a maintainer

PRs that add features without tests will not be merged.

---

## Areas That Need Help

These are open contributions we'd love help with:

- **Scrapers**: ASOS, Zara, MR PORTER, HBX
- **Social scrapers**: Reddit WAYWT image posts, Pinterest boards
- **Self-hosted CLIP guide**: RunPod / vast.ai deployment instructions
- **Admin dashboard**: Scrape job monitoring, tag overrides
- **Account system**: JWT auth, preference vector migration from anonymous session
- **Image CDN**: Cloudflare R2 integration for outfit image caching
- **Mobile-first UI improvements**: drawer animations, swipe physics tuning
- **i18n**: multi-currency support in Vinted scraper

Open an issue before starting large features so we can discuss the approach first.

---

## Questions?

Open a GitHub Discussion or file an issue with the `question` label.
