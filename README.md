# UpDress

**Tinder for clothes.** Swipe through curated outfits, build a taste profile, and discover marketplace listings that match your aesthetic — powered by CLIP embeddings and a lightweight preference learning engine.

[![CI](https://github.com/LASITW/UpDress/actions/workflows/ci.yml/badge.svg)](https://github.com/LASITW/UpDress/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/)

---

## What is UpDress?

UpDress is a full-stack clothing discovery platform that:

1. **Imports** current products from 25 brand stores, following each one's `robots.txt`
2. **Classifies** every outfit using a two-branch CLIP pipeline — image-level aesthetics + item-level tag aggregation
3. **Learns** your taste from swipe interactions via a weighted preference vector with time decay
4. **Surfaces** outfits and listings ranked by cosine similarity to your evolving taste profile

No account required — preferences live in an anonymous session (UUID in localStorage), kept on the server. Accounts are planned.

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
| ML inference | CLIP ViT-B/32 running locally (ONNX, CPU) |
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
    ├── refresh_brand_catalog        — every 6 hours
    ├── update_trending_scores       — hourly @ :05
    ├── compute_brand_vectors        — daily @ 03:30 UTC
    └── retry_low_completeness_outfits — nightly @ 04:00

PostgreSQL (pgvector)
    ├── outfits.clip_embedding   — HNSW index (512-dim, cosine)
    ├── listings.clip_embedding  — HNSW index (512-dim, cosine)
    ├── outfits.tags             — GIN index (JSONB)
    └── listings.tags            — GIN index (JSONB)
```

### Where products come from

`CATALOG_SOURCES` in `.env` picks either or both:

- **`feeds`**: product files that brands or affiliate networks (Awin, CJ, Rakuten, Impact)
  supply once they approve you. Copy `backend/feeds.example.json` to `backend/feeds.json`, add
  each feed link, then run `docker compose exec backend python -m app.services.catalog`. CSV,
  TSV, pipe-delimited and XML files work, including Google Shopping format, zipped or not.
  `feeds.json` is ignored by git because the links contain private keys. Only USD prices are kept.
- **`stores`**: the public product pages of the brands in `brand_stores.py`. Being public doesn't
  make the photos free to republish, so use this for local development.

**On a public site, set `CATALOG_SOURCES=feeds`** and start from an empty database. Check that
each program's terms cover showing the photos and analysing them with an image model.

Brands can ask to be listed at `/submit-brand`. Review them with
`docker compose exec backend python -m app.services.submissions`.

### How recommendations work

1. **Section.** Each session shops men's, women's or everything. Items are sorted by the
   stores' own labels; unisex items appear in both.
2. **Style tags.** `app/ml/local_clip.py` runs CLIP on the CPU during import. It scores every
   item against 14 aesthetics relative to the rest of the catalogue, and finds the photo in
   each gallery that shows a whole outfit for the swipe deck.
3. **Taste.** `app/services/taste.py` mixes how similar an item looks to your likes (and
   unlike your passes), the preference vector below, and the vibes you picked, which fade as
   swipes build up. Only Discover and For You
   use it: For You stays locked until 10 swipes, and Browse is the same for everyone in a section.
4. **Exploration.** Half of the first deck tests new styles, easing to a fifth by 40 swipes.
5. **Brand variety.** A brand gets at most 4 of the 20 cards in a deck, with at least 3 cards
   from other brands in between (`BRAND_SHARE` and `BRAND_GAP` in `deck_curator.py`).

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
| `BrandStoreScraper` | Brands' own shops | Listings + looks | 1 request per store |

Browse and the swipe deck are filled by `BrandStoreScraper`. Refresh by hand with
`docker compose exec backend python -m app.services.catalog` (20-60 minutes the first time,
a few minutes after). Grailed and Depop block
automated visits, so they are no longer scheduled.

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
| `GET` / `PUT` | `/profile` | Section, vibes and learned style |
| `GET` | `/vibes` | Aesthetics to pick from, with sample photos |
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

## Live site

https://updress.vercel.app runs on Vercel and Supabase free plans. Imports, backups and clean-up run by
themselves on the schedules in [backend/app/jobs.py](backend/app/jobs.py). Celery and Redis are only
used locally.

| Command | What it does |
|---|---|
| `./scripts/setup-production.sh <supabase-project-ref>` | One-time setup |
| `./scripts/deploy.sh` | Test, back up and publish (`--first` the first time, `--undo` to go back) |
| `./scripts/dev.sh test-db` | Test the upkeep jobs on a throwaway database |

From `backend/`, with the live settings loaded: `python -m app.services.reports` reads removal
requests and hides a brand; `python -m app.services.upkeep check` lists problems.
