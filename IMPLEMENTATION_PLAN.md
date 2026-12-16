# UpDress — Implementation Plan

## Stack Justification

### PostgreSQL + FastAPI (Backend)

**PostgreSQL**
- **pgvector extension** — stores 512-dim CLIP embeddings natively and runs approximate nearest-neighbor (ANN) queries for "similar items" and brand matching. No separate vector DB needed.
- **JSONB columns** — TagSets and preference vectors are semi-structured data that evolve over time. JSONB gives schema flexibility without sacrificing queryability (you can index and filter inside JSONB fields).
- **ACID transactions** — swipe events, preference vector updates, and outfit_items records must all commit atomically. PostgreSQL guarantees this; document stores do not.
- **Mature ecosystem** — Alembic for migrations, SQLAlchemy for ORM, pg_cron for scheduled jobs. All battle-tested at scale.
- **Cost** — free, self-hostable on Railway/Render/Supabase from day one.

**FastAPI**
- **Async-native** — scraping, CLIP API calls, and pgvector queries all benefit from async I/O. FastAPI is built on asyncio; Flask/Django are not.
- **Auto-generated OpenAPI docs** — every endpoint is documented at `/docs` automatically. The React frontend can import types directly from the schema.
- **Pydantic validation** — request/response models are enforced at the boundary. Tag structures, swipe payloads, and preference vectors are all validated without manual boilerplate.
- **Speed** — benchmarks near Node.js; well above Django/Flask for I/O-bound workloads like this one.
- **Python ecosystem** — CLIP, DistilBERT, colorthief, Playwright, Celery all have mature Python libraries. Keeping the backend in Python means the ML pipeline and API share a runtime with no inter-process overhead.

**PostgreSQL + FastAPI vs alternatives:**
| Concern | PostgreSQL + FastAPI | Alternatives |
|---|---|---|
| Vector search | pgvector built-in | Pinecone ($$$), Weaviate (separate infra) |
| Semi-structured tags | JSONB, indexed | MongoDB (no ACID), DynamoDB (expensive) |
| Async I/O | Native asyncio | Django (bolted-on), Express (JS, separate ML runtime) |
| ML integration | Same Python runtime as CLIP/Celery | Node backend = subprocess calls to Python |
| Type safety | Pydantic models | Express = manual, Django = verbose |

### React (Frontend)

- **Component model** — `SwipeDeck`, `SwipeCard`, `BrowseGrid`, `FilterPanel` map cleanly to React components. State is local or lifted; no over-engineering needed.
- **Framer Motion** — best-in-class gesture/animation library for React. The swipe drag interaction (spring physics, velocity-based throw, rotation on drag) is built for this.
- **React Query** — server state (deck cards, listings, brand data) handled with caching, background refresh, and optimistic updates out of the box. Preference vector updates are fire-and-forget.
- **Zustand** — lightweight client state for swipe session (current deck, swipe history, in-progress card). No Redux boilerplate.
- **Ecosystem** — Tailwind CSS, shadcn/ui, React Router, TypeScript support all first-class.
- **Vercel deployment** — zero-config, edge CDN, preview deployments per branch.

---

## Project Structure

```
UpDress/
├── backend/
│   ├── app/
│   │   ├── main.py                  # FastAPI app entry point
│   │   ├── core/
│   │   │   ├── config.py            # Settings (env vars, DB URL, HF API key)
│   │   │   └── dependencies.py      # DB session, session_id middleware
│   │   ├── db/
│   │   │   ├── base.py              # SQLAlchemy base + engine
│   │   │   └── migrations/          # Alembic migration files
│   │   ├── models/
│   │   │   ├── session.py           # Sessions table
│   │   │   ├── listing.py           # Listings table
│   │   │   ├── outfit.py            # Outfits + outfit_items tables
│   │   │   ├── swipe.py             # Swipes table
│   │   │   └── brand.py             # Brands table
│   │   ├── schemas/
│   │   │   ├── outfit.py            # Pydantic: OutfitOut, OutfitTagSet
│   │   │   ├── swipe.py             # Pydantic: SwipeIn, SwipeEventType
│   │   │   ├── listing.py           # Pydantic: ListingOut, ListingTagSet
│   │   │   └── preference.py        # Pydantic: PreferenceVector
│   │   ├── api/
│   │   │   └── routes/
│   │   │       ├── deck.py          # GET /deck — swipe deck curation
│   │   │       ├── swipes.py        # POST /swipes — record swipe + update vector
│   │   │       ├── outfits.py       # GET /outfits/:id — outfit detail
│   │   │       ├── listings.py      # GET /listings — browse + filter
│   │   │       ├── brands.py        # GET /brands — brand discovery + follow
│   │   │       └── feed.py          # GET /feed — personalized product feed
│   │   ├── services/
│   │   │   ├── deck_curator.py      # Scoring + deck assembly logic
│   │   │   ├── preference_engine.py # Preference vector update + scoring
│   │   │   ├── brand_recommender.py # Brand similarity + scoring
│   │   │   └── similar_items.py     # pgvector ANN search
│   │   └── ml/
│   │       ├── classifier_client.py # ClassifierClient (HF API → self-hosted swap)
│   │       ├── outfit_tagger.py     # Two-branch pipeline: item agg + CLIP
│   │       └── color_extractor.py   # colorthief dominant color extraction
│   ├── scrapers/
│   │   ├── base.py                  # BaseScraper: rate limiting, retry, dedup
│   │   ├── editorial/
│   │   │   ├── highsnobiety.py      # Tier 1 editorial scraper
│   │   │   └── end_clothing.py      # Tier 1 editorial scraper
│   │   ├── marketplaces/
│   │   │   ├── grailed.py           # Listing scraper
│   │   │   └── depop.py             # Listing scraper
│   │   └── tasks.py                 # Celery task definitions
│   ├── tests/
│   │   ├── test_preference_engine.py
│   │   ├── test_deck_curator.py
│   │   └── test_classifier_client.py
│   ├── alembic.ini
│   ├── pyproject.toml
│   └── Dockerfile
├── frontend/
│   ├── src/
│   │   ├── app/
│   │   │   ├── layout.tsx           # Root layout + session_id init
│   │   │   ├── page.tsx             # Landing → redirect to /swipe
│   │   │   ├── swipe/page.tsx       # Main swipe interface
│   │   │   ├── browse/page.tsx      # Filterable listing grid
│   │   │   ├── for-you/page.tsx     # Personalized product feed
│   │   │   ├── brands/page.tsx      # Brand discovery
│   │   │   ├── brands/[name]/page.tsx # Brand profile
│   │   │   ├── saved/page.tsx       # Bookmarked items
│   │   │   └── item/[id]/page.tsx   # Listing detail
│   │   ├── components/
│   │   │   ├── swipe/
│   │   │   │   ├── SwipeDeck.tsx    # Card stack, gesture handling
│   │   │   │   ├── SwipeCard.tsx    # Individual outfit card
│   │   │   │   └── OutfitDetail.tsx # Expanded view: Shop This Look + Similar
│   │   │   ├── browse/
│   │   │   │   ├── BrowseGrid.tsx   # Infinite-scroll listing grid
│   │   │   │   └── FilterPanel.tsx  # Multi-select aesthetic/type/color/price filters
│   │   │   ├── feed/
│   │   │   │   └── ForYouFeed.tsx   # Personalized infinite scroll
│   │   │   ├── brands/
│   │   │   │   ├── BrandCard.tsx    # Brand discovery tile + follow
│   │   │   │   └── BrandProfile.tsx # Brand page with listings
│   │   │   └── ui/
│   │   │       ├── TagBadge.tsx     # Aesthetic/type/color chip
│   │   │       ├── PriceBadge.tsx   # Price tier display
│   │   │       └── ImageCarousel.tsx
│   │   ├── hooks/
│   │   │   ├── useSwipeSession.ts   # session_id management + swipe dispatch
│   │   │   ├── useDeck.ts           # React Query: fetch + refresh deck
│   │   │   ├── usePreferenceVector.ts # Read current preference state
│   │   │   └── useBrands.ts         # Brand data + follow state
│   │   ├── lib/
│   │   │   ├── api.ts               # Typed API client (fetch wrappers)
│   │   │   └── session.ts           # localStorage session_id init/read
│   │   ├── store/
│   │   │   └── swipeStore.ts        # Zustand: current deck, swipe history
│   │   └── types/
│   │       ├── outfit.ts
│   │       ├── listing.ts
│   │       ├── preference.ts
│   │       └── brand.ts
│   ├── public/
│   ├── package.json
│   ├── tailwind.config.ts
│   └── tsconfig.json
├── docker-compose.yml               # PostgreSQL + Redis + backend + worker
├── SPEC.md
└── IMPLEMENTATION_PLAN.md
```

---

## Phase 1 — Foundation (Week 1–2)

### Goal
Running backend with schema, session handling, CLIP classification, and 500+ ingested outfit records before any frontend work begins.

### Tasks

#### 1.1 — Project Scaffold
- [ ] `backend/`: init Python project with `pyproject.toml` (FastAPI, SQLAlchemy, Alembic, asyncpg, pgvector, httpx, Playwright, Celery, redis, pydantic-settings, colorthief)
- [ ] `frontend/`: `npx create-react-app clothss --template typescript` or Vite equivalent
- [ ] `docker-compose.yml`: PostgreSQL 16 (with pgvector), Redis, backend service, Celery worker
- [ ] `.env.example`: `DATABASE_URL`, `REDIS_URL`, `HF_API_KEY`, `CLASSIFIER_BASE_URL`, `R2_BUCKET`, `FRONTEND_URL`

#### 1.2 — Database Schema
- [ ] Enable `pgvector` extension in first migration
- [ ] Create all tables: `sessions`, `listings`, `outfits`, `outfit_items`, `swipes`, `brands`, `brand_follows`, `bookmarks`, `scrape_jobs`
- [ ] Add HNSW index on `outfits.clip_embedding` for ANN search
- [ ] Add GIN index on `outfits.tags` and `listings.tags` for JSONB field filtering

Key migration:
```sql
CREATE EXTENSION IF NOT EXISTS vector;
CREATE TABLE outfits (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  image_url TEXT NOT NULL,
  source_url TEXT,
  source_type TEXT CHECK (source_type IN ('editorial','pinterest','reddit','instagram','synthetic')),
  tags JSONB NOT NULL DEFAULT '{}',
  clip_embedding VECTOR(512),
  completeness_score FLOAT DEFAULT 0.0,
  trending_score FLOAT DEFAULT 0.0,
  available BOOL DEFAULT TRUE,
  created_at TIMESTAMPTZ DEFAULT NOW()
);
CREATE INDEX ON outfits USING hnsw (clip_embedding vector_cosine_ops);
CREATE INDEX ON outfits USING gin (tags);
```

#### 1.3 — FastAPI Skeleton + Session Middleware
- [ ] `app/main.py`: FastAPI app, CORS, router registration
- [ ] `app/core/dependencies.py`: async DB session dependency; `get_session_id` middleware that reads `X-Session-ID` header and creates a `sessions` row if it doesn't exist
- [ ] `app/api/routes/deck.py`: stub `GET /deck` → returns empty list for now
- [ ] `app/api/routes/swipes.py`: stub `POST /swipes`
- [ ] Health check: `GET /health` → `{"status": "ok"}`

#### 1.4 — ClassifierClient
- [ ] `app/ml/classifier_client.py`:
  ```python
  class ClassifierClient:
      base_url: str  # reads from CLASSIFIER_BASE_URL env var
      async def classify_image(self, image_url: str) -> ImageTagResult
      async def classify_text(self, title: str, description: str) -> TextTagResult
  ```
- [ ] HuggingFace Inference API implementation: calls `{base_url}/models/openai/clip-vit-large-patch14` with zero-shot classification payload
- [ ] `app/ml/color_extractor.py`: colorthief wrapper → `extract_palette(image_url) -> list[str]`

#### 1.5 — Outfit Tagger
- [ ] `app/ml/outfit_tagger.py`:
  - `classify_outfit_image(image_url)` → Branch B (CLIP): aesthetic_blend, silhouette, mood, season, quality_score
  - `aggregate_item_tags(items)` → Branch A (deterministic): color_palette, fits, brand_tiers, price_tier
  - `derive_outfit_tagset(items, image_url)` → merge both branches into full OutfitTagSet

#### 1.6 — Tier 1 Scrapers (Editorial)
- [ ] `scrapers/base.py`: `BaseScraper` with token-bucket rate limiter, retry (3x exponential backoff), SHA-256 dedup check, robots.txt fetch + parse
- [ ] `scrapers/editorial/highsnobiety.py`: Playwright scraper
  - Target: style/outfits section
  - Extract: hero image, linked product names/brands/URLs
  - Output: raw JSON → S3/local → queue for ingestion pipeline
- [ ] `scrapers/editorial/end_clothing.py`: same pattern for END lookbooks
- [ ] `scrapers/tasks.py`: Celery tasks — `ingest_outfit(raw_json)` runs the 8-step pipeline (crawl → dedup → quality filter → item linkage → classify → embed → write → index)

**Milestone:** Run `ingest_outfit` task manually on 20 sample editorial pages. Confirm outfits land in DB with `tags.aesthetic_blend` populated and `clip_embedding` set.

---

## Phase 2 — Swipe MVP (Week 3–4)

### Goal
A working swipe UI connected to the live backend. Sessions are created, swipes are recorded, and the preference vector updates in real time.

### Tasks

#### 2.1 — Deck Curation Endpoint
- [ ] `app/services/deck_curator.py`:
  - `get_cold_start_deck(n=20)`: query top-2 outfits per aesthetic category by `image_quality_score`, exclude already-seen
  - `get_scored_deck(session_id, n=20)`: run scoring function against preference vector, 80/20 exploit/explore split
  - Switch: `total_swipes < 10` → cold start deck, `>= 10` → scored deck
- [ ] `GET /deck?session_id=...` returns 20 `OutfitOut` objects

#### 2.2 — Swipe Event Handler + Preference Vector Update
- [ ] `app/services/preference_engine.py`:
  - `update_preference_vector(vector, outfit, event_type)` — exact formula from plan
  - `score_outfit(outfit, vector)` — weighted dot product + bonuses
  - Time decay applied when scoring (read-time, not write-time)
- [ ] `POST /swipes` body: `{outfit_id, direction, event_type, session_id}`
  - Inserts row into `swipes` table
  - Calls `update_preference_vector`
  - Writes updated vector back to `sessions.preference_vector`
  - Returns `{next_card: OutfitOut | null}` (prefetch next card)

#### 2.3 — React: Session Initialisation
- [ ] `src/lib/session.ts`: on app load, check localStorage for `clothss_session_id`; if missing, generate UUID v4 and store it; attach to all API requests as `X-Session-ID` header
- [ ] `src/hooks/useSwipeSession.ts`: exposes `sessionId`, `recordSwipe(outfitId, direction, eventType)`

#### 2.4 — SwipeDeck Component
- [ ] `src/components/swipe/SwipeDeck.tsx`:
  - Renders top 3 cards in a stack (z-indexed, slightly scaled/rotated for depth)
  - Framer Motion `useDragControls` + `useMotionValue` for drag tracking
  - Velocity threshold: throw right if `velocityX > 500` || `offsetX > 100`, throw left if `velocityX < -500` || `offsetX < -100`
  - Card rotates proportionally to horizontal drag offset (max ±15deg)
  - On swipe: animate card off screen, call `recordSwipe`, pop from deck, fetch next card in background
  - Keyboard: → key = swipe right, ← key = swipe left
- [ ] `src/components/swipe/SwipeCard.tsx`:
  - Full-bleed outfit image
  - Bottom overlay: aesthetic badges, brand list, price tier
  - Tap/click → opens `OutfitDetail`

#### 2.5 — Outfit Detail View
- [ ] `src/components/swipe/OutfitDetail.tsx`:
  - Slide-up sheet (bottom drawer on mobile, modal on desktop)
  - "Shop This Look" section: `outfit_items` with `confidence > 0.6` shown with price + buy link
  - "Similar Items" section: calls `GET /outfits/:id/similar` → pgvector ANN results
  - Save/bookmark button → `POST /swipes` with `event_type: save`
- [ ] `GET /outfits/:id/similar` endpoint → `app/services/similar_items.py` → pgvector cosine query

**Milestone:** Open browser, swipe 15 outfits, check DB that `sessions.preference_vector` has updated weights on streetwear/minimalist/etc., check that deck card 16+ shows outfits skewed toward liked aesthetics.

---

## Phase 3 — Recommendation Engine (Week 5–6)

### Goal
Full personalized "For You" feed, brand discovery, and the listing catalog populated from marketplace scrapers.

### Tasks

#### 3.1 — Listing Scrapers
- [ ] `scrapers/marketplaces/grailed.py`: Playwright scraper
  - Paginate Men's → All sections
  - Extract: listing_id, title, brand, price, condition, images[], description, category, seller_id
  - Dedup by `(source=grailed, source_id)`
  - Queue each listing for `classify_listing` Celery task
- [ ] `scrapers/marketplaces/depop.py`: same pattern
- [ ] `app/ml/outfit_tagger.py`: add `classify_listing(listing)` path (text + first image → listing TagSet)

#### 3.2 — Brand Vector Computation
- [ ] Nightly Celery beat task: `compute_brand_vectors`
  - For each brand with ≥ 5 listings: compute `mean(clip_embedding)` across all listings
  - Upsert into `brands.vector` (pgvector column)
- [ ] `app/services/brand_recommender.py`:
  - `score_brand(brand, session)`: `cosine_similarity(brand.vector, user_aesthetic_embedding)` + `brand_tier` weight
  - `user_aesthetic_embedding`: weighted mean of CLIP embeddings of all right-swiped outfits for this session
  - `get_new_to_you_brands(session_id, limit=20)`: brands with score > 0.5, not in `brand_follows` or previously interacted

#### 3.3 — For You Feed Endpoint
- [ ] `app/services/deck_curator.py`: add `get_personalized_feed(session_id, page, page_size)`
  - Queries `listings` table (individual items, not outfits)
  - Scores each listing against preference vector using same scoring function
  - Excludes: already bookmarked, out of price range (soft filter: penalty if > 2× preferred range)
  - Returns paginated, scored results
- [ ] `GET /feed?session_id=...&page=...` → `ListingOut[]`

#### 3.4 — Brand Discovery Page
- [ ] `GET /brands/recommended?session_id=...` → `BrandOut[]` (sorted by score)
- [ ] `POST /brands/:name/follow` and `DELETE /brands/:name/follow` → updates `brand_follows`
- [ ] `GET /brands/:name/listings` → paginated listings for that brand

#### 3.5 — Frontend: For You + Brands Pages
- [ ] `src/app/for-you/page.tsx`: infinite scroll using React Query `useInfiniteQuery`
- [ ] `src/app/brands/page.tsx`: grid of `BrandCard` components with follow toggle
- [ ] `src/app/brands/[name]/page.tsx`: brand hero + listings grid

**Milestone:** After 20 swipes toward streetwear, visit `/for-you` and confirm feed shows streetwear listings. Visit `/brands` and confirm streetwear brands rank above minimalist brands.

---

## Phase 4 — Scale & Polish (Week 7–8)

### Tasks

#### 4.1 — Additional Scrapers
- [ ] `scrapers/marketplaces/vinted.py` — Vinted has a documented REST API, use httpx
- [ ] `scrapers/marketplaces/nike.py` — Nike public product API
- [ ] `scrapers/marketplaces/asos.py` — ASOS public API
- [ ] `scrapers/social/pinterest.py` — Tier 2 outfit images (Pinterest boards)
- [ ] `scrapers/social/reddit.py` — WAYWT threads via Reddit API

#### 4.2 — Trending Score Computation
- [ ] Celery beat task (runs every hour): for each outfit, count `swipes` with `direction=right` in last 7 days, normalise to 0.0–1.0, write to `outfits.trending_score`
- [ ] Same for brands: aggregate swipe-right rate on outfits featuring that brand

#### 4.3 — Performance
- [ ] HNSW index tuning: `m=16, ef_construction=200` for pgvector (optimal for 512-dim at this scale)
- [ ] Redis caching: deck responses cached for 60s per session (prevents duplicate scoring on fast swipes)
- [ ] Image CDN: pipe outfit images through Cloudflare R2 + transform URL for resizing (`/cdn/outfit/{id}?w=800`)
- [ ] React Query `staleTime` + `prefetchQuery` for the next deck card on card render

#### 4.4 — Self-Hosted CLIP Migration
- [ ] Provision RunPod/vast.ai GPU instance (~$0.20/hr, spot)
- [ ] Deploy `open_clip` inference server (FastAPI wrapper around `open_clip.create_model_and_transforms`)
- [ ] Set `CLASSIFIER_BASE_URL=https://your-gpu-host/` in env — zero code changes required
- [ ] Benchmark: confirm p95 latency < 200ms per image at batch size 32

#### 4.5 — Background Linkage Improvement Worker
- [ ] Celery beat task (nightly): query outfits where `completeness_score < 0.3`
  - Re-run Path C (CLIP ANN search) against newly ingested listings
  - Update `outfit_items` and recalculate `completeness_score`

#### 4.6 — Browse Page
- [ ] `GET /listings?aesthetic=&type=&color=&brand_tier=&price_min=&price_max=&page=`
  - JSONB GIN index makes aesthetic/type/color filters fast
- [ ] `src/app/browse/page.tsx`: `FilterPanel` + `BrowseGrid` with infinite scroll

#### 4.7 — Admin Tooling
- [ ] `/admin/scrape-jobs`: table of scrape job statuses, success rates, last run
- [ ] `/admin/outfits`: manual tag override UI, completeness review queue
- [ ] Alerting: if a scraper's success rate drops below 80% over 1hr, log an error + send email

---

## API Contract Summary

| Method | Endpoint | Auth | Description |
|---|---|---|---|
| GET | `/health` | none | Health check |
| GET | `/deck` | session | 20 outfit cards (cold-start or scored) |
| POST | `/swipes` | session | Record swipe + update preference vector |
| GET | `/outfits/:id` | session | Outfit detail + linked items |
| GET | `/outfits/:id/similar` | session | CLIP ANN similar outfits |
| GET | `/listings` | session | Browse + filter all listings |
| GET | `/listings/:id` | session | Listing detail |
| GET | `/feed` | session | Personalized product feed (paginated) |
| GET | `/brands/recommended` | session | Brand recommendations |
| GET | `/brands/:name` | session | Brand profile |
| GET | `/brands/:name/listings` | session | Listings for a brand |
| POST | `/brands/:name/follow` | session | Follow a brand |
| DELETE | `/brands/:name/follow` | session | Unfollow a brand |
| POST | `/bookmarks` | session | Save a listing |
| DELETE | `/bookmarks/:id` | session | Remove bookmark |
| GET | `/bookmarks` | session | All saved items |

*Auth = session means `X-Session-ID` header required.*

---

## Key Decisions Log

| Decision | Rationale |
|---|---|
| pgvector over Pinecone | Keeps vector search in the same DB as relational data; one less infra dependency; free |
| JSONB over separate tag columns | TagSet schema evolves (new aesthetics added); JSONB + GIN index gives schema flexibility without losing query performance |
| Preference update on write, decay on read | Avoids a background job to decay all vectors; decay is cheap to compute at scoring time |
| Outfit-level aesthetic from CLIP, not item aggregation | CLIP sees the full visual composition; a streetwear hoodie + minimalist trousers = "minimalist-leaning streetwear" that item-level aggregation can't detect |
| 80/20 exploit/explore deck split | Prevents filter bubbles; allows taste evolution; 20% is enough diversity without frustrating users who want what they like |
| Partial linkage is OK | Forces item linkage to be complete before showing outfits blocks the dataset from growing; a good detail-view "Similar Items" fallback covers the gap |
| HuggingFace API → self-hosted CLIP | Zero setup for dev; abstracted behind ClassifierClient so swapping is one env var change |
| Anonymous sessions first | Reduces onboarding friction to zero; session history migrates to account on signup |
