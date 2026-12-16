# UpDress — Configuration & Design Decisions

## Table of Contents
1. [Environment Variables](#environment-variables)
2. [Infrastructure Configuration](#infrastructure-configuration)
3. [ML Inference Configuration](#ml-inference-configuration)
4. [Scraper Configuration](#scraper-configuration)
5. [Recommendation Engine Tuning](#recommendation-engine-tuning)
6. [Design Decisions](#design-decisions)

---

## Environment Variables

Copy `.env.example` to `.env` and fill in your values. The backend reads all variables at startup via Pydantic Settings — if a required variable is missing the app fails fast with a clear error.

### Backend (`/.env`)

```env
# ── Database ────────────────────────────────────────────────────────────────
DATABASE_URL=postgresql+asyncpg://clothss:clothss@localhost:5432/clothss

# ── Redis / Celery ──────────────────────────────────────────────────────────
REDIS_URL=redis://localhost:6379/0

# ── ML Inference ─────────────────────────────────────────────────────────────
# Prototype: HuggingFace Inference API (free tier, no setup)
# Production: change this one variable to your self-hosted CLIP server URL.
#             Zero code changes required anywhere in the codebase.
CLASSIFIER_BASE_URL=https://api-inference.huggingface.co
HF_API_KEY=hf_your_key_here

# ── Image Storage ─────────────────────────────────────────────────────────────
# Cloudflare R2 (S3-compatible). Can be replaced with AWS S3 by keeping
# the same env var names — the storage client is abstracted.
R2_BUCKET=clothss-images
R2_ACCOUNT_ID=your_account_id
R2_ACCESS_KEY_ID=your_access_key
R2_SECRET_ACCESS_KEY=your_secret_key
R2_PUBLIC_URL=https://pub-xxxx.r2.dev

# ── App ───────────────────────────────────────────────────────────────────────
FRONTEND_URL=http://localhost:5173     # CORS origin whitelist
SECRET_KEY=change_me_in_production     # For future JWT signing
ENVIRONMENT=development                # development | production

# ── Scraper Behaviour ─────────────────────────────────────────────────────────
DEFAULT_RPS=0.5    # Requests per second per domain (token bucket)
MAX_RETRIES=3      # Max retry attempts before dead-lettering a scrape job
```

### Frontend (`/frontend/.env`)

```env
VITE_API_URL=http://localhost:8000
```

The frontend has exactly one variable. The API base URL is injected at build time via Vite's `import.meta.env`. For production, set `VITE_API_URL=https://api.yoursite.com` in your Vercel/Netlify environment.

---

## Infrastructure Configuration

### Docker Compose

`docker-compose.yml` runs four services:

| Service | Image / Build | Role |
|---|---|---|
| `db` | `pgvector/pgvector:pg16` | PostgreSQL 16 with pgvector pre-installed |
| `redis` | `redis:7-alpine` | Celery broker + result backend |
| `backend` | `./backend/Dockerfile` | FastAPI API server (uvicorn, hot-reload in dev) |
| `worker` | `./backend/Dockerfile` | Celery worker (concurrency=4, runs scrape + classify tasks) |
| `beat` | `./backend/Dockerfile` | Celery beat scheduler (triggers periodic jobs) |

**Why separate worker and beat containers?**
Beat is a single-instance scheduler that emits task messages on a schedule. Worker is a pool that consumes those messages. Merging them into one process means a worker crash also kills the scheduler, causing all periodic jobs to stop silently. Keeping them separate means beat keeps firing even if a worker crashes.

### PostgreSQL

```
Host:     localhost:5432  (or db:5432 inside Docker)
User:     clothss
Password: clothss
Database: clothss
```

**Extensions enabled at migration time:**
- `vector` (pgvector) — 512-dim CLIP embedding storage + ANN search
- `pgcrypto` — `gen_random_uuid()` for primary key generation

**Indexes:**

| Table | Index | Type | Purpose |
|---|---|---|---|
| `outfits` | `clip_embedding` | HNSW (cosine) | Sub-10ms ANN search for similar outfits and brand vectors |
| `outfits` | `tags` | GIN | Fast filtering by aesthetic, type, color inside JSONB |
| `listings` | `tags` | GIN | Browse page filters on JSONB tag fields |
| `listings` | `(source, source_id)` | B-tree (unique) | Scraper deduplication check |
| `listings` | `brand` | B-tree | Brand listing lookup |
| `swipes` | `session_id`, `timestamp` | B-tree | Trending score computation, seen-outfits lookup |

**HNSW index parameters:**
```sql
USING hnsw (clip_embedding vector_cosine_ops)
WITH (m = 16, ef_construction = 200)
```
- `m = 16`: each node connects to 16 neighbours. Higher = better recall, more memory. 16 is the standard default for 512-dim at this scale.
- `ef_construction = 200`: search width during index build. Higher = better recall, slower build time. 200 is a good balance for an offline build.
- At query time, set `SET hnsw.ef_search = 100` for a recall/speed tradeoff (default is 40).

### Redis

Default config, no authentication in development. For production:
```env
REDIS_URL=rediss://:your_password@redis-host:6379/0
```
(`rediss://` = TLS-enabled Redis)

### Celery Beat Schedule (configured in `app/scrapers/tasks.py`)

| Task | Schedule | Purpose |
|---|---|---|
| `scrape_editorial_sources` | Daily at 02:00 UTC | Scrape Highsnobiety, END lookbooks |
| `refresh_brand_catalog` | Every 6 hours | Current products and looks from brand stores |
| `compute_brand_vectors` | Daily at 03:30 UTC | Mean CLIP embedding per brand (≥5 listings) |
| `update_trending_scores` | Hourly at :05 | 7-day rolling swipe-right rate per outfit |
| `retry_low_completeness_outfits` | Nightly at 04:00 | Re-attempt item linkage for outfits with <30% completeness |

Schedules are deliberately offset from midnight to avoid all jobs competing for DB connections simultaneously.

---

## ML Inference Configuration

### ClassifierClient — HuggingFace → Self-Hosted Swap

All ML inference is routed through a single `ClassifierClient` class (`app/ml/classifier_client.py`). The client reads `CLASSIFIER_BASE_URL` from the environment and constructs all API calls relative to that base.

**Prototype (free, zero setup):**
```env
CLASSIFIER_BASE_URL=https://api-inference.huggingface.co
HF_API_KEY=hf_your_key_here
```
Calls `POST {base_url}/models/openai/clip-vit-large-patch14` with zero-shot classification payloads.

**Production (self-hosted on GPU):**
```env
CLASSIFIER_BASE_URL=https://your-runpod-url.runpod.io
HF_API_KEY=                    # leave blank if your server has no auth
```
Deploy `open_clip` with a FastAPI wrapper that accepts the same request/response shape as the HuggingFace Inference API. No code changes required — only this one env var changes.

**Recommended self-hosted setup:**
- Provider: RunPod or vast.ai (spot instances ~$0.20/hr)
- GPU: RTX 3090 or A10 (24GB VRAM, enough for CLIP + concurrent requests)
- Model: `openai/clip-vit-large-patch14` via `open_clip` Python library
- Target latency: p95 < 200ms per image at batch size 32

### Classification Thresholds

These values are constants in `classifier_client.py` and `outfit_tagger.py`:

| Parameter | Value | Effect |
|---|---|---|
| Season detection threshold | `0.25` | Seasons with CLIP probability > 0.25 are included. Lower = more inclusive. |
| Flat-lay rejection threshold | `0.60` | Images where CLIP assigns > 60% probability to "flat lay" are rejected from the deck. |
| Quality score minimum | `0.50` | Images scoring below 0.5 on "high-quality fashion photograph" are filtered out. |
| Aesthetic blend — mono threshold | `0.60` | If a single aesthetic scores > 60%, outfit is treated as mono-aesthetic. |
| Aesthetic blend — secondary threshold | `0.15` | Aesthetics above 15% probability appear in `aesthetic_secondary`. |
| Low-confidence re-queue threshold | `0.60` | Outfits with overall confidence < 60% are queued for weekly re-classification. |

---

## Scraper Configuration

### Rate Limiting

Each scraper sets its own `rps` (requests per second). The `TokenBucket` in `base.py` enforces this per-domain:

| Scraper | RPS | Reason |
|---|---|---|
| `HighsnobietyScraper` | 0.3 | Editorial site — aggressive crawling gets IP-blocked |
| `ENDClothingScraper` | 0.3 | Same — editorial |
| `GrailedScraper` | 0.4 | Marketplace, slightly more tolerant |
| `DepopScraper` | 0.4 | Marketplace |

To change: override the `rps` class variable in the scraper, or add per-scraper env vars when needed for dynamic tuning.

### robots.txt Compliance

`BaseScraper._fetch_robots()` fetches and parses `robots.txt` on first use, then caches it in memory for the lifetime of the scraper instance. All URLs are checked via `_is_allowed()` before any request is made. If a URL is disallowed, the scraper skips it and logs a warning — no override flag exists intentionally.

### Deduplication

Two-layer dedup in `tasks.py._ingest_outfit()`:
1. **SHA-256 of `image_url`** — exact URL match. Fast, catches 99% of duplicates.
2. **Perceptual hash (phash)** — catches the same image served from a different CDN URL or with minor resizing. Hamming distance threshold: 8 (images with phash distance ≤ 8 are considered duplicates).

For listings: `(source, source_id)` unique index in PostgreSQL is the authoritative dedup. The scraper checks this before inserting.

---

## Recommendation Engine Tuning

All tunable values live in `app/services/preference_engine.py` as module-level constants.

### Preference Vector

```python
LEARNING_RATE = 0.15
# Effect: how quickly the vector shifts per swipe.
# Lower (0.05) = more stable, needs more swipes to personalise.
# Higher (0.30) = fast adaptation, more reactive to individual swipes.

DECAY_LAMBDA = 0.02
# Exponential decay: effective_weight = weight × exp(-λ × days_since_last_swipe)
# At λ=0.02: half-life ≈ 35 days.
# Increase λ to shorten half-life (more recency-biased).
# Decrease λ for longer memory (taste changes slowly).

CLIP_MIN = -1.0
CLIP_MAX = +1.0
# All weights are hard-clipped to this range.
# Prevents runaway values after thousands of swipes.
```

### Swipe Signals

```python
EVENT_SIGNALS = {
    "tap":    0.3,   # Curiosity signal — weaker than a like
    "save":   1.5,   # Strong positive intent (saved = want to buy later)
    "buy":    2.0,   # Strongest signal — revealed preference
    "share":  1.8,   # Social signal — strong positive
}

DIRECTION_SIGNALS = {
    "right":  +1.0,  # Like
    "left":   -0.5,  # Dislike (asymmetric: dislikes carry less weight than likes)
}

DIRECTION_SIGNALS_AFTER_DETAIL = {
    "right":  +1.0,
    "left":   -1.0,  # Deliberate rejection after viewing detail = stronger negative
}
```

**Why asymmetric dislike?** Users swipe left quickly for many reasons unrelated to genuine dislike — bad photo, wrong price, wrong condition, not their size. A gentle -0.5 prevents the system from over-penalising aesthetics the user might like but happened to swipe past. Explicit `swipe_after_detail` (-1.0) is reserved for cases where the user actively inspected the item then rejected it, which is a much stronger signal.

### Deck Curation

```python
DECK_SIZE = 20
EXPLORATION_FRACTION = 0.20   # 20% of deck = exploration cards
COLD_START_THRESHOLD = 10     # swipes before switching to scored mode
```

### Outfit Scoring Weights

```python
DIMENSION_WEIGHTS = {
    "aesthetic":  0.40,   # Dominant signal — what a look feels like
    "color":      0.15,
    "fit":        0.15,
    "type":       0.10,
    "brand_tier": 0.20,
}
```

**Bonuses applied at scoring time:**
```python
recency_bonus  → max +0.20  (linear decay over 30 days from outfit creation date)
trending_bonus → max +0.20  (7-day swipe-right rate, normalised to [0,1])
quality_bonus  → max +0.10  (CLIP image quality score × 0.10)
seen_penalty   → -1000      (effectively removes already-seen outfits)
```

To adjust how much trending content appears relative to personalised content, change `trending_bonus` ceiling. Set to 0 to make the feed purely preference-driven.

---

## Design Decisions

Every significant architectural choice is documented here with its reasoning, trade-offs considered, and the alternative that was rejected.

---

### 1. PostgreSQL as the single database for relational, JSONB, and vector data

**Decision:** Use PostgreSQL with pgvector for all persistence — relational joins, semi-structured tag storage (JSONB), and 512-dim CLIP embedding similarity search — all in one system.

**Why:** The alternative is a three-database architecture: a relational DB (PostgreSQL/MySQL) for structured data, a document store (MongoDB) for flexible tags, and a vector DB (Pinecone/Weaviate) for embeddings. That means three systems to operate, three connection pools, three billing accounts, and three points of failure. It also makes atomic operations across these systems impossible — you cannot commit a swipe event and its preference vector update atomically across two databases.

pgvector eliminates the vector DB entirely. JSONB eliminates the document store. The result is one database, one connection pool, one backup procedure, and full ACID guarantees across all data.

**Trade-off acknowledged:** pgvector's ANN recall is slightly lower than dedicated vector databases at extreme scale (100M+ vectors). At the scale this product will reach before needing to reconsider (low millions of outfit embeddings), pgvector with an HNSW index delivers sub-10ms queries with >95% recall. This is a decision to revisit if the embeddings table exceeds ~10M rows.

---

### 2. JSONB for tag storage instead of normalised columns

**Decision:** Tags for both listings and outfits are stored as a JSONB blob in a single `tags` column rather than individual typed columns.

**Why:** The tag taxonomy evolves. New aesthetics get added (a new micro-trend emerges), new classification dimensions are introduced (body type fit, occasion, gender expression), existing ones are refined. With normalised columns, every taxonomy change requires a schema migration, a deployment, and a data backfill. With JSONB, new tag fields are written by the classifier and immediately queryable — no migration required.

PostgreSQL's GIN index on JSONB means tag-based filtering (`aesthetic = 'gorpcore'`, `color_primary = 'black'`) is as fast as a B-tree index on a typed column for the query patterns used here. The `tag_version` field inside the JSONB enables the classifier to know which schema version produced a given tag, making backfills controlled and auditable.

**Trade-off acknowledged:** JSONB cannot enforce a schema. A bug in the classifier could write malformed tags that pass DB insertion. This is mitigated by Pydantic models (`OutfitTagSet`, `ListingTagSet`) that validate tags at the API boundary and before any tag is written.

---

### 3. FastAPI over Django or Flask

**Decision:** Python FastAPI for the backend API.

**Why:** The backend has three distinct workloads that all benefit from async I/O: (a) HTTP API requests that query PostgreSQL, (b) scraping tasks that do concurrent HTTP fetches and Playwright automation, (c) ML classification calls that wait on the HuggingFace API. FastAPI is built on `asyncio` and `uvicorn` natively. Django's async support is bolted on (ORM still blocks in many scenarios). Flask has no native async model.

Keeping the backend in Python also means the ML pipeline (CLIP, DistilBERT, colorthief) runs in the same runtime as the API and scrapers. No cross-language RPC, no subprocess calls, no serialisation overhead between the inference layer and the data layer.

Pydantic v2 (FastAPI's validation layer) enforces strict typing on all request/response boundaries. Every TagSet, SwipeEvent, and PreferenceVector is validated on the way in and on the way out. This catches classification bugs at the API boundary before bad data reaches the DB.

---

### 4. React with Framer Motion for the swipe UI

**Decision:** React 18 + TypeScript + Framer Motion for the frontend, specifically the swipe deck.

**Why:** The swipe deck requires precise gesture physics: drag tracking, velocity detection, spring-based snap-back, directional throw animation, and card stacking with scale/translate transforms. Framer Motion provides all of this through `useMotionValue`, `useTransform`, and `useAnimation` — composable primitives that let the card rotation follow the drag offset in real time with a single line (`useTransform(x, [-300, 0, 300], [-18, 0, 18])`). Building equivalent gesture physics from scratch with raw browser events would require significant custom code and produce an inferior result.

React Query handles server state (deck cards, listings, recommendations) with built-in caching and background refetch. The deck prefetches the next card immediately after each swipe via the `next_card` field in the swipe response — users never wait for a network round-trip between cards.

Zustand manages the swipe session state (current deck, index, seen IDs) as simple client state that doesn't need to go to the server until a swipe event is explicitly recorded.

---

### 5. Anonymous sessions via localStorage UUID

**Decision:** No login required. A `session_id` (UUID v4) is generated client-side on first load, stored in localStorage, and sent as `X-Session-ID` on every request. The backend creates a `sessions` row on first sight.

**Why:** Requiring signup before showing value is the primary reason users abandon discovery apps. The swipe deck and preference engine work identically for anonymous users. If a user later creates an account, the `sessions.user_id` column is populated and their history is migrated — the preference vector, swipe history, and bookmarks all carry over. Zero data lost, zero friction to start.

**Trade-off acknowledged:** localStorage is per-device, per-browser. A user who switches devices loses their preference history. This is an acceptable trade-off for launch — the fix (offer account creation after N swipes) is a Phase 4 feature, not a blocker for the core value proposition.

---

### 6. Outfit images (full looks) instead of individual listings in the swipe deck

**Decision:** The swipe deck shows curated outfit photos (a full styled look), not photos of individual items.

**Why:** Users' aesthetic preferences are holistic. A person who loves streetwear is not necessarily responding to any one hoodie — they're responding to a silhouette, a colour palette, a brand combination, a styling approach. Swiping on individual items produces noisy preference signals (the user might like the item but hate the way it's styled in the photo, or love the styling but not want that specific item).

Outfit images also produce better preference vectors faster. One swipe on a full look updates aesthetic, silhouette, fit, colour, brand tier, and type dimensions simultaneously. An equivalent amount of signal from individual item swipes would require 4–5x more swipes.

The detail view (tapping the card) reveals the individual purchasable items underneath the look — so the discovery path (swipe on look) and the purchase path (shop individual items) are both served.

---

### 7. Two-branch classification pipeline (CLIP + item aggregation, merged)

**Decision:** Outfit tags are derived from two parallel processes: CLIP zero-shot image classification (Branch B) and deterministic aggregation of constituent item tags (Branch A). The results are merged with image-level aesthetic overriding item-level aesthetic.

**Why:** Each branch catches what the other misses.

Branch A (item aggregation) is highly accurate for structured facts: exact brand names, exact prices, exact item types. These come directly from the structured listing data. No ML model will be more accurate at identifying the brand than the listing's own `brand` field.

Branch B (CLIP) is the only source for emergent outfit-level properties: the overall aesthetic, the silhouette gestalt, the mood. A streetwear hoodie paired with minimalist trousers and clean sneakers creates a "minimalist-leaning streetwear" aesthetic that cannot be derived by aggregating the individual items' tags. CLIP sees the full visual composition and classifies it holistically.

Image-level aesthetic takes precedence over item-level aesthetic in the merge because CLIP's visual assessment of the complete look is more informative than averaging three items' aesthetic labels. The item-level data fills in the structural fields (color palette, fits, brand tiers, price tier) where CLIP is less reliable than structured data.

---

### 8. Aesthetic_blend as a probability distribution, not a single label

**Decision:** Outfits store `aesthetic_blend: {"streetwear": 0.72, "minimalist": 0.28}` rather than a single `aesthetic: "streetwear"` string.

**Why:** Forcing a single aesthetic label destroys information. Most interesting outfits blend multiple aesthetics — that's the point of fashion. A user who likes "streetwear meets minimalist" outfits would receive no signal if their liked outfits were all hard-labeled "streetwear" and their disliked outfits were hard-labeled "minimalist". The preference vector would receive conflicting and incoherent updates.

With the blend approach, a swipe on a 72%/28% streetwear/minimalist outfit updates both axes proportionally. Over time the vector correctly learns "high streetwear, moderate minimalist" rather than "maximum streetwear, negative minimalist". This produces a much more nuanced and accurate preference model.

The `aesthetic_primary` and `aesthetic_secondary` fields are derived labels for display purposes only (badge on the card, filter chips). All recommendation scoring uses the full `aesthetic_blend` dict.

---

### 9. Exploration quota (20% of each deck)

**Decision:** 20% of every scored deck is randomly sampled from aesthetics outside the user's top-3 preferences.

**Why:** A pure exploitation algorithm converges. If a user swipes right on streetwear 10 times, the deck fills with streetwear, the user keeps swiping right, and the system never learns that the same user also loves gorpcore. Tastes evolve. People discover new aesthetics through exposure.

20% is the balance between "enough exploration to surface new things" and "not so much that the deck feels irrelevant". At a 20-card deck, that's 4 exploration cards — enough to occasionally surface a category the user hasn't seen without making the experience feel random.

The exploration pool is constrained to aesthetics not in the user's top-3 (not the bottom of their preferences). This prevents surfacing things the user has actively disliked while still introducing novelty.

---

### 10. Time decay applied on read, not write

**Decision:** The preference vector stores raw weights. Decay is applied at scoring time (when the vector is read to rank outfits) rather than via a background job that periodically decays all weights.

**Why:** Applying decay on write requires a background job that runs constantly, touching every active session's preference vector on a schedule. At scale this is millions of writes per day with no direct user-facing value — pure maintenance overhead.

Applying decay on read is a single `exp(-λ × days)` multiplication per weight at scoring time — microseconds of compute. The decay factor is derived from `last_updated` stored in the vector itself. A session that hasn't been active for 30 days automatically has a heavily-decayed vector the next time it's used. No background job required.

The mathematical result is identical. The implementation is dramatically simpler.

---

### 11. Celery + Redis for background work

**Decision:** Celery with Redis as both broker and result backend for scraping, classification, and scheduled jobs.

**Why:** Scraping and ML classification are slow (seconds to minutes per item), blocking, and should not run in the FastAPI request cycle. Celery moves this work out of the request path entirely. The scrape/classify pipeline is a chain of async tasks; Celery's task chaining primitives express this naturally.

Redis as the broker is simple to operate and sufficient at this scale. The alternative (RabbitMQ) offers more durability guarantees but adds significant operational complexity for modest benefit at early scale.

**Celery beat** is a separate process that emits task messages on a schedule. This is preferable to cron jobs because: tasks are tracked (success/failure visible in the result backend), retries are automatic, and the schedule is defined in code and version-controlled rather than in system crontabs.

---

### 12. HuggingFace Inference API → self-hosted CLIP abstraction

**Decision:** All ML inference is behind a single `ClassifierClient` class. In development it calls the HuggingFace Inference API. In production, setting `CLASSIFIER_BASE_URL` to a self-hosted server requires zero code changes.

**Why:** The HuggingFace free tier is enough for development and early testing. Paying for API calls at production classification volume ($0.06 per 1,000 calls × thousands of new listings per day) compounds quickly. Self-hosting `open_clip` on a spot GPU instance (~$0.20/hr) becomes significantly cheaper beyond ~5,000 classifications/day.

Abstracting behind `ClassifierClient` means this migration happens with one environment variable change. The entire classification pipeline — `outfit_tagger.py`, `tasks.py`, all consumers — remains unchanged. The interface is stable; only the endpoint moves.

---

### 13. Tier-based outfit dataset strategy

**Decision:** Outfit images are sourced in priority order: (1) editorial with direct item links, (2) social/community images with partial linkage, (3) academic datasets for bootstrapping, (4) synthetic outfits for testing only.

**Why:** The quality of item linkage directly affects the "Shop This Look" feature — the primary commercial value of the product. Editorial sources (END Clothing, Mr Porter, Highsnobiety) have explicitly tagged items on the same page as the outfit image. This is the highest-confidence linkage possible and requires no ML inference to establish.

Social sources (Pinterest, Reddit WAYWT) provide volume but low linkage confidence. They're valuable because they represent real people's outfits — not brand-curated content — which produces more realistic preference signal. Partial linkage is handled gracefully: unlinked items surface as "Similar Items" via CLIP ANN search, turning a partial data problem into a discovery feature.

Academic datasets (DeepFashion2) are used only for classification pipeline development and testing. Their images are not shown in the product — they exist to let engineers test the full ingestion pipeline without waiting for live scrapers.

Synthetic outfits (assembled from catalog items) are explicitly flagged and never shown in production. They exist only for unit testing the recommendation pipeline with controlled data.

---

### 14. Partial outfit linkage is acceptable

**Decision:** Outfits with 0 linked purchasable items are still ingested and shown in the swipe deck (deprioritised, not excluded).

**Why:** Excluding unlinked outfits would make the dataset dramatically smaller and would block the system from bootstrapping. More importantly, the preference signal from a swipe does not depend on item linkage — it depends entirely on tags, which are derived from the image via CLIP. An unlinked outfit still updates the user's aesthetic, color, fit, and silhouette preferences correctly.

`completeness_score` tracks linkage progress (0 = no items, 1 = fully linked). Outfits with `completeness_score < 0.2` are deprioritised in deck scoring (lower recency bonus, not excluded). A nightly background worker continuously attempts to improve linkage as new listings are ingested, so `completeness_score` tends to increase over time without manual intervention.

---

### 15. Cold-start deck is maximally diverse

**Decision:** For sessions with fewer than 10 swipes, the deck is assembled by taking the top 1–2 highest-quality outfits from each of the 14 aesthetic categories, shuffled randomly.

**Why:** The preference vector cannot be scored against until it has meaningful signal. The first 10 swipes are a calibration phase — the goal is to extract maximum information about the user's tastes in minimum swipes. A diverse deck achieves this: each swipe eliminates whole regions of aesthetic space or confirms interest in them.

If the cold-start deck were random or popularity-sorted, it might show 10 streetwear outfits to a user who prefers minimalism. All 10 swipes left would only confirm "dislikes streetwear" — far less information than one swipe from each of 10 different aesthetics.

The `COLD_START_THRESHOLD = 10` constant in `deck_curator.py` controls when the system transitions from cold-start to scored mode. Raising it produces more calibration, lowering it personalises faster at the cost of accuracy.
