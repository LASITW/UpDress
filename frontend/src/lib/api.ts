import { getSessionId } from "./session";
import type { Outfit, Listing, Brand, SwipeDirection, SwipeEventType } from "../types";

const BASE_URL = import.meta.env.VITE_API_URL ?? "http://localhost:8000";

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const res = await fetch(`${BASE_URL}${path}`, {
    ...options,
    headers: {
      "Content-Type": "application/json",
      "X-Session-ID": getSessionId(),
      ...options.headers,
    },
  });
  if (!res.ok) {
    throw new Error(`API error ${res.status}: ${await res.text()}`);
  }
  return res.json();
}

// ── Deck ──────────────────────────────────────────────────────────────────
export const getDeck = (): Promise<Outfit[]> =>
  request("/deck");

// ── Swipes ────────────────────────────────────────────────────────────────
export const recordSwipe = (
  outfitId: string,
  direction: SwipeDirection,
  eventType: SwipeEventType = "swipe"
): Promise<{ id: string; next_card: Outfit | null }> =>
  request("/swipes", {
    method: "POST",
    body: JSON.stringify({ outfit_id: outfitId, direction, event_type: eventType }),
  });

// ── Outfits ───────────────────────────────────────────────────────────────
export const getOutfit = (id: string): Promise<Outfit> =>
  request(`/outfits/${id}`);

export const getSimilarOutfits = (id: string): Promise<Outfit[]> =>
  request(`/outfits/${id}/similar`);

// ── Listings ──────────────────────────────────────────────────────────────
export const browseListings = (params: Record<string, string | number>): Promise<Listing[]> => {
  const qs = new URLSearchParams(
    Object.entries(params).map(([k, v]) => [k, String(v)])
  ).toString();
  return request(`/listings?${qs}`);
};

export const getListing = (id: string): Promise<Listing> =>
  request(`/listings/${id}`);

// ── Feed ──────────────────────────────────────────────────────────────────
export const getFeed = (page = 1): Promise<Listing[]> =>
  request(`/feed?page=${page}`);

// ── Brands ────────────────────────────────────────────────────────────────
export const getRecommendedBrands = (): Promise<Brand[]> =>
  request("/brands/recommended");

export const getBrand = (name: string): Promise<Brand> =>
  request(`/brands/${encodeURIComponent(name)}`);

export const getBrandListings = (name: string, page = 1): Promise<Listing[]> =>
  request(`/brands/${encodeURIComponent(name)}/listings?page=${page}`);

export const followBrand = (name: string): Promise<void> =>
  request(`/brands/${encodeURIComponent(name)}/follow`, { method: "POST" });

export const unfollowBrand = (name: string): Promise<void> =>
  request(`/brands/${encodeURIComponent(name)}/follow`, { method: "DELETE" });

// ── Bookmarks ─────────────────────────────────────────────────────────────
export const getBookmarks = (): Promise<Listing[]> =>
  request("/bookmarks");

export const addBookmark = (listingId: string): Promise<void> =>
  request(`/bookmarks/${listingId}`, { method: "POST" });

export const removeBookmark = (listingId: string): Promise<void> =>
  request(`/bookmarks/${listingId}`, { method: "DELETE" });
