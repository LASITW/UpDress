# Clothss — Product Specification

## Vision

A clothing discovery platform that beats Grailed by combining marketplace aggregation, AI-powered aesthetic classification, and a preference-learning recommendation engine. Users discover clothes and brands they actually love — not just what's popular.

---

## Decisions & Constraints

| Decision | Choice | Rationale |
|---|---|---|
| Auth | Anonymous sessions (`session_id` UUID in localStorage) | Reduce onboarding friction; history migrates to account on signup |
| Swipe content | Curated outfit images (not individual listings) | Better aesthetic signal; users react to full looks, not isolated items |
| Aesthetic prioritization | Fully adaptive to user — no preset niche | System learns from swipes; cold-start deck is maximally diverse |
| ML inference | HuggingFace Inference API now → self-hosted CLIP on GPU in production | Zero setup for prototyping; abstracted behind a single `ClassifierClient` so swapping endpoints requires no code changes. RunPod/vast.ai GPU at ~$10-30/mo at scale |

---

## Product Components

### 1. Scraper & Data Ingestion Layer
### 2. Classification & Tagging Pipeline
### 3. Swipe-Based Preference Engine
### 4. Brand & Product Recommendation Feed

---

## Component 1 — Scraper & Data Ingestion Layer

### Goal
Aggregate listings from resale marketplaces and brand storefronts into a unified product catalog.

### Target Sources
| Source | Type | Method |
|---|---|---|
| Depop | Resale marketplace | Playwright (JS-heavy) |
| Grailed | Resale marketplace | Playwright + API reverse-engineering |
| Vinted | Resale marketplace | REST API (documented) |
| Nike | Brand storefront | REST API (public endpoints) |
| ASOS | Brand aggregator | REST API (public endpoints) |
| Zara | Brand storefront | Playwright |
| END Clothing | Brand storefront | Playwright |
| Farfetch | Luxury aggregator | REST API |

### Scraped Fields Per Listing
```
listing_id        string    — source-unique ID
source            enum      — depop | grailed | vinted | nike | ...
url               string    — canonical product URL
title             string    — raw listing title
description       string    — full description text
price             float     — listed price (USD normalized)
currency          string    — original currency
brand             string    — extracted or user-provided brand
category          string    — source category label
condition         enum      — new | like_new | good | fair | poor
images            string[]  — ordered list of image URLs
seller_id         string    — seller/vendor identifier
listed_at         datetime  — original listing date
scraped_at        datetime  — ingestion timestamp
available         bool      — is item still purchasable
```

### Scraper Architecture
- **Runtime**: Python, async (asyncio + Playwright)
- **Scheduling**: Celery + Redis — each source runs on configurable cron interval
- **Rate limiting**: Per-domain token bucket — configurable RPS, respects Retry-After headers
- **Deduplication**: SHA-256 hash of (source, listing_id) — skip if already in DB
- **Robots.txt**: Respected by default; override flag for sources that explicitly permit scraping
- **Proxy support**: Pluggable proxy pool for sources with IP rate limits
- **Storage**: Raw JSON archived to S3/local, normalized records written to PostgreSQL

### Failure Handling
- Retry with exponential backoff (max 3 attempts)
- Dead-letter queue for permanently failing items
- Alerting when a scraper's success rate drops below 80%

---

## Component 2 — Classification & Tagging Pipeline

### Goal
Transform raw listings into structured, searchable, and comparable items by applying AI-generated tags across multiple dimensions.

### Tag Dimensions

#### Color
- Primary color (dominant): `black`, `white`, `grey`, `navy`, `beige`, `brown`, `red`, `green`, `blue`, `purple`, `orange`, `yellow`, `pink`, `multicolor`
- Secondary colors (up to 2)
- Pattern: `solid`, `striped`, `plaid`, `graphic`, `floral`, `camo`, `tie-dye`, `abstract`

#### Type / Category
- Tops: `t-shirt`, `longsleeve`, `shirt`, `hoodie`, `crewneck`, `polo`, `tank`, `jacket`, `coat`, `vest`, `cardigan`, `sweater`
- Bottoms: `jeans`, `trousers`, `shorts`, `skirt`, `sweatpants`, `cargo`
- Footwear: `sneakers`, `boots`, `loafers`, `sandals`, `heels`, `dress-shoes`
- Accessories: `hat`, `bag`, `belt`, `scarf`, `jewelry`, `sunglasses`, `watch`
- Full-length: `dress`, `jumpsuit`, `suit`, `overalls`

#### Silhouette
- Fit: `oversized`, `relaxed`, `regular`, `slim`, `skinny`, `cropped`, `boxy`
- Length: `mini`, `midi`, `maxi`, `cropped`, `full-length`
- Structure: `structured`, `unstructured`, `draped`, `tailored`

#### Aesthetic
- `streetwear`, `minimalist`, `preppy`, `old-money`, `gorpcore`, `techwear`, `y2k`, `vintage`, `workwear`, `cottagecore`, `dark-academia`, `avant-garde`, `sport`, `luxury-casual`

#### Brand Tier
- `luxury` (Prada, Bottega, etc.)
- `designer` (Stussy, Stone Island, etc.)
- `contemporary` (COS, Arket, etc.)
- `fast-fashion` (Zara, ASOS, etc.)
- `streetwear` (Supreme, Palace, etc.)
- `sportswear` (Nike, Adidas, etc.)
- `vintage` / `no-brand`

### Classification Pipeline

```
Raw Listing / Outfit Image
    │
    ├─► Text Classifier (brand, type, condition extraction)
    │       Model: DistilBERT via HuggingFace Inference API
    │       → swap to self-hosted when volume justifies it
    │
    ├─► Image Classifier (aesthetic, silhouette, color, type)
    │       Model: CLIP via HuggingFace Inference API (openai/clip-vit-large-patch14)
    │       Input: first 3 listing images / outfit image
    │       → swap to self-hosted open_clip on GPU at scale
    │
    └─► Tag Merger
            Logic: confidence-weighted merge of text + image outputs
            Output: structured TagSet with confidence scores

All classifier calls go through a single ClassifierClient interface:
    classify_image(image_url) → TagSet
    classify_text(title, description) → TagSet
Swapping HuggingFace → self-hosted = change one base_url env var, zero code changes.
```

### Tag Storage
Each listing stores a `tags` JSONB field:
```json
{
  "color_primary": "black",
  "color_secondary": ["white"],
  "pattern": "graphic",
  "type": "hoodie",
  "fit": "oversized",
  "aesthetic": ["streetwear", "y2k"],
  "brand_tier": "streetwear",
  "confidence": 0.87
}
```

### Re-classification Triggers
- On any listing image update
- Scheduled weekly re-run for low-confidence items (< 0.6)
- Manual override available via admin UI

---

## Component 3 — Swipe-Based Preference Engine

### Goal
Learn the user's aesthetic preferences through low-friction binary feedback (like/dislike) on outfit images, then use that signal to personalize their feed.

### Swipe Flow
1. User lands on app — no signup required. A `session_id` (UUID v4) is generated and stored in localStorage
2. Cold-start deck: 20 curated outfit images spanning maximally diverse aesthetics (streetwear, minimalist, vintage, preppy, gorpcore, etc.) — chosen to reveal preference signal as fast as possible
3. Each card shows: outfit image, aesthetic tags, constituent brands/pieces (optional overlay)
4. User swipes **right** (like) or **left** (dislike) — or taps for detail view
5. After 10 swipes, deck refreshes with preference-informed selections
6. Preference profile updates in real-time after each swipe, stored server-side keyed by `session_id`
7. If user later creates an account, `session_id` history is merged into their account

### Outfit Images
- Outfits are curated collections — not single listings. An outfit links to multiple individual listings (the hoodie, trousers, shoes shown)
- Source: scraped from public Instagram/Pinterest embeds, editorial lookbooks, and brand campaign images
- Each outfit is tagged the same way as individual listings (aesthetic, color palette, brand tier, etc.)
- Tapping an outfit card reveals the individual purchasable items that make up the look

### Swipe Card Data
```
outfit_id     string    — unique outfit ID
image_url     string    — primary outfit image
aesthetic     string[]  — e.g. ["streetwear", "minimalist"]
brands        string[]  — brands featured in the outfit
price_range   string    — e.g. "$" | "$$" | "$$$" | "$$$$"
tags          TagSet    — color, type, fit, aesthetic
items         ListingRef[]  — purchasable items in the outfit
```

### Preference Profile Model
Each user accumulates a weighted tag preference vector:
```
{
  "aesthetic": { "streetwear": 0.82, "minimalist": 0.45, "y2k": -0.3 },
  "type":      { "hoodie": 0.9, "trousers": 0.6, "dress": -0.5 },
  "color":     { "black": 0.75, "beige": 0.4 },
  "brand_tier": { "streetwear": 0.8, "luxury": 0.2 },
  "fit":       { "oversized": 0.85 }
}
```
- Weights decay over time (recency bias)
- Explicit dislikes apply negative weight (-0.5 to -1.0)
- Neutral/skipped cards contribute 0

### Deck Curation Algorithm
```
score(listing) =
    Σ preference_vector[tag] × tag_weight
    + recency_bonus (newer listings score higher)
    - seen_penalty (already shown items deprioritized)
    - diversity_bonus (inject variety to avoid filter bubbles)
```
- Minimum 20% of each deck is "exploration" (outside top preferences)
- No listing shown more than once per session

### Interaction Events Tracked
| Event | Weight |
|---|---|
| Swipe right | +1.0 |
| Swipe left | -0.5 |
| Tap for detail | +0.3 |
| Save/bookmark | +1.5 |
| Click to buy | +2.0 |
| Share | +1.8 |
| Swipe left after detail | -1.0 |

---

## Component 4 — Brand & Product Recommendation Feed

### Goal
Surface brands and specific products the user is likely to love but hasn't discovered yet, based on their preference profile and aggregate taste data.

### Two Feed Types

#### 4a — "New To You" Brand Recommendations
- Brands the user has not interacted with
- Ranked by similarity to brands they've liked
- Shows brand overview card: logo, aesthetic tags, price range, top items
- User can follow/unfollow brands

#### 4b — Curated Product Feed
- Personalized grid of individual listings
- Pulls from across all scraped sources
- Filters out: already-seen, unavailable, outside set price range
- Sorted by recommendation score (preference match + freshness + trending)

### Brand Similarity Model
```
brand_vector = mean(tag_vectors of all listings for that brand)
similarity(brand_a, brand_b) = cosine_similarity(brand_vector_a, brand_vector_b)
```
- "If you like [Brand A], you might like [Brand B]" logic
- Updated nightly as new listings are ingested

### Trending Layer
- Tracks aggregate swipe-right rate per listing and per brand over 7-day rolling window
- Trending items get a score boost (+0.2)
- Prevents purely algorithmic feeds — surfaces culturally relevant items

### Price Range Personalization
- Learns preferred price range from liked items
- Soft filter: penalizes items far outside the learned range
- User can set hard price cap in settings

---

## Data Models

### Core Tables
```
sessions            — session_id (UUID), created_at, user_id (nullable — set on account creation)
users               — id, email, created_at, session_id (migrated from), preferences (JSONB)
listings            — id, source, source_id, url, title, brand, price, images[], tags (JSONB), available, listed_at
outfits             — id, image_url, tags (JSONB), listing_ids[], source_url, created_at
swipes              — id, session_id, outfit_id, direction, timestamp
bookmarks           — id, user_id, listing_id, created_at
brand_follows       — id, user_id, brand_name, created_at
brands              — id, name, tier, aesthetic_tags[], price_range, logo_url, vector (float[])
scrape_jobs         — id, source, status, started_at, completed_at, listings_found, errors
```

---

## Frontend — React

### Pages
| Route | Description |
|---|---|
| `/` | Landing / onboarding swipe deck |
| `/swipe` | Main swipe interface |
| `/browse` | Filterable grid of all listings |
| `/for-you` | Personalized product feed |
| `/brands` | Brand discovery page |
| `/brands/:name` | Brand profile + their listings |
| `/saved` | User's bookmarked items |
| `/item/:id` | Listing detail page |
| `/settings` | Price range, preferences, account |

### Key UI Components
- `SwipeDeck` — Tinder-style card stack with drag gesture + keyboard support
- `SwipeCard` — Individual listing card (image, brand, tags, price)
- `BrowseGrid` — Filterable, infinite-scroll listing grid
- `FilterPanel` — Multi-select filters (aesthetic, type, color, brand, price)
- `BrandCard` — Brand discovery tile with follow action
- `ForYouFeed` — Personalized infinite scroll feed
- `TagBadge` — Aesthetic/type/color display chip

### State Management
- React Query for server state (listings, recommendations)
- Zustand for client state (preference profile, swipe session)

---

## Tech Stack Summary

| Layer | Technology |
|---|---|
| Frontend | React 18, TypeScript, Tailwind CSS, Framer Motion |
| Backend API | Python, FastAPI |
| Database | PostgreSQL (listings, users, swipes) |
| Cache | Redis (sessions, recommendation cache) |
| Task Queue | Celery + Redis |
| Scrapers | Python, Playwright, BeautifulSoup, httpx |
| ML Classification | CLIP + DistilBERT via HuggingFace Inference API → self-hosted open_clip on GPU (RunPod/vast.ai) |
| Image Storage | S3-compatible (Cloudflare R2 or AWS S3) |
| Auth | JWT + refresh tokens (or Clerk for managed auth) |
| Hosting | Vercel (frontend), Railway/Render (backend + workers) |

---

## Phased Build Plan

### Phase 1 — Foundation (Weeks 1–2)
- [ ] PostgreSQL schema + migrations
- [ ] FastAPI skeleton with auth (JWT)
- [ ] Scraper for 2 sources (Grailed + Depop)
- [ ] Basic classification pipeline (CLIP colors + type)
- [ ] React app scaffold with routing

### Phase 2 — Swipe MVP (Weeks 3–4)
- [ ] SwipeDeck UI component with gesture support
- [ ] Preference vector computation from swipes
- [ ] Deck curation endpoint (basic scoring)
- [ ] Listing detail page
- [ ] Browse + filter page

### Phase 3 — Recommendation Engine (Weeks 5–6)
- [ ] Full tag classification pipeline (aesthetic, silhouette)
- [ ] Brand similarity model
- [ ] "For You" feed endpoint + UI
- [ ] Brand discovery page + follow system
- [ ] Trending computation job

### Phase 4 — Scale & Polish (Weeks 7–8)
- [ ] Add remaining scrapers (Vinted, Nike, ASOS, Zara)
- [ ] Proxy pool + robust error handling
- [ ] Recommendation confidence tuning
- [ ] Price range personalization
- [ ] Performance: caching, pagination, image CDN
- [ ] Admin dashboard (scrape job monitoring, tag overrides)
