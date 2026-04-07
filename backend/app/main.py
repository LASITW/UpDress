from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
from app.api.routes import deck, swipes, outfits, listings, feed, brands, bookmarks

app = FastAPI(
    title="Clothss API",
    description="Clothing recommendation platform — aggregation, classification, and preference learning",
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.FRONTEND_URL, "http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Session-ID"],
)

app.include_router(deck.router)
app.include_router(swipes.router)
app.include_router(outfits.router)
app.include_router(listings.router)
app.include_router(feed.router)
app.include_router(brands.router)
app.include_router(bookmarks.router)


@app.get("/health", tags=["meta"])
async def health():
    return {"status": "ok"}
