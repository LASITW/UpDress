# UpDress

**Tinder for clothes.** Swipe through curated outfits, build a taste profile, and discover marketplace listings that match your aesthetic — powered by CLIP embeddings and a lightweight preference learning engine.

[![CI](https://github.com/LASITW/UpDress/actions/workflows/ci.yml/badge.svg)](https://github.com/LASITW/UpDress/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/)

---

## What is UpDress?

UpDress is a full-stack clothing discovery platform that:

1. **Scrapes** editorial outfit images (Highsnobiety, END Clothing) and marketplace listings (Grailed, Depop, Vinted, Nike)
2. **Classifies** every outfit using a two-branch CLIP pipeline — image-level aesthetics + item-level tag aggregation
3. **Learns** your taste from swipe interactions via a weighted preference vector with time decay
4. **Surfaces** outfits and listings ranked by cosine similarity to your evolving taste profile

No account required — preferences live in an anonymous session (UUID in localStorage), migrated to an account on sign-up.

---

## Tech Stack

### Frontend
| | |
|---|---|
| Framework | React 19 + TypeScript |
| Build | Vite 5 |
| Styling | Tailwind CSS 3 |
| Routing | React Router 7 |
| State | Zustand (client) + TanStack React Query (server) |
| Animations | Framer Motion 12 |

### Backend
| | |
|---|---|
| API | FastAPI (async, Python 3.11+) |
| Database | PostgreSQL 16 + pgvector |
| ORM | SQLAlchemy 2.0 (async) + asyncpg |
| Task queue | Celery 5 + Redis |
| ML inference | OpenAI CLIP via HuggingFace API (self-hosted swap: one env var) |
| Scraping | Playwright + httpx |
| Rate limiting | slowapi |

---

## Architecture

```
Frontend (React)
    │   X-Session-ID header
    ▼
FastAPI (uvicorn)
    │
    ├── /deck      → DeckCurator  (cold-start / scored deck)
    ├── /swipes    → PreferenceEngine  (vector update + next card)
    ├── /outfits   → SimilarItemsService  (pgvector ANN)
    ├── /listings  → Browse + filter (GIN index on JSONB tags)
    ├── /feed      → Personalised listing feed
    ├── /brands    → BrandRecommender  (cosine similarity)
    └── /bookmarks → Session-scoped saved items

Celery Workers (Redis broker)
    ├── scrape_editorial_sources     — daily @ 02:00 UTC
    ├── scrape_marketplace_listings  — every 6 hours
    ├── update_trending_scores       — hourly @ :05
    ├── compute_brand_vectors        — daily @ 03:30 UTC
    └── retry_low_completeness_outfits — nightly @ 04:00

PostgreSQL (pgvector)
    ├── outfits.clip_embedding   — HNSW index (512-dim, cosine)
    ├── listings.clip_embedding  — HNSW index (512-dim, cosine)
    ├── outfits.tags             — GIN index (JSONB)
    └── listings.tags            — GIN index (JSONB)
```

### Preference Vector

Each anonymous session stores a JSONB vector:
```json
{
  "aesthetic":  { "streetwear": 0.82, "minimalist": -0.30 },
  "color":      { "black": 0.75, "beige": 0.40 },
  "fit":        { "oversized": 0.85 },
  "type":       { "hoodie": 0.90 },
  "brand_tier": { "streetwear": 0.60, "luxury": -0.20 },
  "last_updated": "2026-04-13T12:00:00Z"
}
```

- Weights clipped to `[-1.0, +1.0]`
- Learning rate: `0.15`
- Time decay: `exp(-0.02 × days)` applied at read time (zero background jobs)
- Signal strengths: `buy=2.0 > share=1.8 > save=1.5 > right=1.0 > tap=0.3 > left=-0.5 > deliberate_left=-1.0`

---

## Quick Start

> **Shortcut:** `./scripts/dev.sh` does steps 2–5 automatically — starts Docker, runs migrations, seeds if empty, and launches the frontend. See the [Scripts](#scripts) section for all sub-commands.

### Prerequisites

- Docker & Docker Compose
- Node.js 20+ (for frontend dev)
- Python 3.11+ (for backend dev outside Docker)

### 1. Clone and configure

```bash
git clone https://github.com/LASITW/UpDress.git
cd UpDress
cp .env.example .env
# Edit .env — set HF_API_KEY for CLIP classification
```

### 2. Start the full stack

```bash
docker compose up
```

Services:
- API: http://localhost:8000
- Docs: http://localhost:8000/docs

### 3. Run database migrations

```bash
docker compose exec backend alembic upgrade head
```

### 4. Seed some data (optional)

```bash
docker compose exec backend python /app/scripts/seed_db.py
```

### 5. Start the frontend

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:5173.

---

## Development

### Backend

```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"

# Run tests
pytest

# Run with hot reload
uvicorn app.main:app --reload
```

### Frontend

```bash
cd frontend
npm install
npm run dev
```

### Running tests

```bash
cd backend
pytest                          # all tests
pytest tests/test_preference_engine.py   # one file
pytest -k "TestScoreOutfit"     # one class
pytest -v                       # verbose
```

---


## Configuration

All tuning constants are documented in [`CONFIGURATION.md`](CONFIGURATION.md).

Key environment variables (see [`.env.example`](.env.example)):

| Variable | Default | Description |
|---|---|---|
| `DATABASE_URL` | `postgresql+asyncpg://...` | Async PostgreSQL DSN |
| `REDIS_URL` | `redis://localhost:6379/0` | Celery broker + rate limiter |
| `CLASSIFIER_BASE_URL` | `https://api-inference.huggingface.co` | CLIP endpoint — change to self-hosted |
| `HF_API_KEY` | *(empty)* | HuggingFace API key |
| `SECRET_KEY` | `change_me_in_production` | Must be changed in production |
| `ENVIRONMENT` | `development` | `development` \| `production` |
| `FRONTEND_URL` | `http://localhost:5173` | CORS allowed origin |

### Self-Hosted CLIP (Production)

Swap from HuggingFace API to a RunPod/vast.ai GPU server with zero code changes:

```bash
CLASSIFIER_BASE_URL=https://your-runpod-url.proxy.runpod.net
```

The `ClassifierClient` reads this env var at startup.

---

## Scrapers

| Scraper | Source | Type | Rate |
|---|---|---|---|
| `HighsnobietyScraper` | Editorial | Outfits | 0.3 RPS |
| `ENDClothingScraper` | Editorial | Outfits | 0.3 RPS |
| `GrailedScraper` | Marketplace | Listings | 0.4 RPS |
| `DepopScraper` | Marketplace | Listings | 0.4 RPS |
| `VintedScraper` | Marketplace | Listings | 0.5 RPS |
| `NikeScraper` | Brand | Listings | 0.8 RPS |

All scrapers inherit from `BaseScraper` which provides:
- Token-bucket rate limiting
- Exponential backoff retry (max 3 attempts)
- `robots.txt` compliance
- SHA-256 deduplication

---

## API Reference

Interactive docs available at `http://localhost:8000/docs` (development only).

| Method | Path | Description |
|---|---|---|
| `GET` | `/health` | Health check |
| `GET` | `/deck` | 20 outfit cards (cold-start or scored) |
| `POST` | `/swipes` | Record swipe, get next card |
| `GET` | `/outfits/{id}` | Outfit detail + linked items |
| `GET` | `/outfits/{id}/similar` | pgvector ANN similar outfits |
| `GET` | `/listings` | Browse with filters |
| `GET` | `/listings/{id}` | Listing detail |
| `GET` | `/feed` | Personalised listing feed |
| `GET` | `/brands/recommended` | Brand recommendations |
| `GET` | `/brands/{name}` | Brand profile |
| `GET` | `/brands/{name}/listings` | Brand's listings |
| `POST` | `/brands/{name}/follow` | Follow brand |
| `DELETE` | `/brands/{name}/follow` | Unfollow brand |
| `GET` | `/bookmarks` | Saved listings |
| `POST` | `/bookmarks/{id}` | Save listing |
| `DELETE` | `/bookmarks/{id}` | Remove bookmark |

All endpoints require an `X-Session-ID` header (UUID). If omitted, a new session is created and its ID is available in the response.

**Rate limits** (per session ID, backed by Redis):

| Endpoint group | Limit |
|---|---|
| Deck | 30/min |
| Swipes | 120/min |
| ANN search | 30/min |
| Browse/Feed | 60/min |
| Bookmark mutations | 30/min |
| Brand follows | 20/min |

---

## Project Structure

```
UpDress/
├── backend/
│   ├── app/
│   │   ├── api/routes/       # FastAPI route handlers
│   │   ├── core/             # Config, dependencies, rate limit, logging
│   │   ├── db/               # SQLAlchemy engine + base
│   │   ├── ml/               # CLIP client, outfit tagger, color extractor
│   │   ├── models/           # SQLAlchemy ORM models
│   │   ├── schemas/          # Pydantic request/response schemas
│   │   ├── scrapers/         # BaseScraper + platform implementations
│   │   └── services/         # Business logic (deck, preferences, brands)
│   ├── alembic/              # Database migrations
│   └── tests/                # Test suite (pytest)
├── frontend/
│   └── src/
│       ├── components/       # React components
│       ├── hooks/            # React Query + Zustand hooks
│       ├── lib/              # API client, session management
│       ├── pages/            # Route-level page components
│       ├── store/            # Zustand store
│       └── types/            # TypeScript types
├── docker-compose.yml
├── CONFIGURATION.md          # All tuning constants documented
├── SPEC.md                   # Product specification
└── IMPLEMENTATION_PLAN.md    # Technical design decisions
```

---

## Scripts

`./scripts/dev.sh` is the one-command dev environment:

| Command | What it does |
|---|---|
| `./scripts/dev.sh` | Start everything (Docker + frontend) |
| `./scripts/dev.sh stop` | Stop all Docker services |
| `./scripts/dev.sh reset` | Wipe database and restart fresh |
| `./scripts/dev.sh test` | Run the backend test suite |
| `./scripts/dev.sh seed` | Seed sample outfits + listings |
| `./scripts/dev.sh logs` | Tail all service logs |

---

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md).

---

## License

MIT — see [LICENSE](LICENSE).
