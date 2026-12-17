import { getSessionId } from "./session";
import type {
  Because, Brand, BrandSubmission, Listing, Outfit, Profile, Report, ShopFor, SwipeDirection, SwipeEventType, Vibe,
} from "../types";

const BASE_URL = import.meta.env.VITE_API_URL ?? (import.meta.env.PROD ? "/api" : "http://localhost:8000");

async function send(path: string, options: RequestInit = {}): Promise<Response> {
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
  return res;
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const res = await send(path, options);
  return res.status === 204 ? (undefined as T) : res.json();
}

// ── Profile ───────────────────────────────────────────────────────────────
export const getProfile = (): Promise<Profile> => request("/profile");

export const saveProfile = (profile: { shop_for: ShopFor; vibes: string[] }): Promise<Profile> =>
  request("/profile", { method: "PUT", body: JSON.stringify(profile) });

export const getVibes = (shopFor: ShopFor): Promise<Vibe[]> =>
  request(`/vibes?shop_for=${shopFor}`);

// ── Deck ──────────────────────────────────────────────────────────────────
/** `queued`: cards already in hand, in order, so the new ones follow on from them. */
export const getDeck = (queued: string[]): Promise<Outfit[]> =>
  request(`/deck?${new URLSearchParams(queued.map((id) => ["queued", id]))}`);

// ── Swipes ────────────────────────────────────────────────────────────────
export const recordSwipe = (
  outfitId: string,
  direction: SwipeDirection,
  eventType: SwipeEventType = "swipe"
): Promise<{ id: string }> =>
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
export type BrowseSort = "featured" | "newest" | "price_low" | "price_high";

export async function browseListings(
  filters: Record<string, string>,
  sort: BrowseSort,
  page: number
): Promise<{ listings: Listing[]; total: number }> {
  const set = Object.entries(filters).filter(([, v]) => v !== "");
  const qs = new URLSearchParams([...set, ["sort", sort], ["page", String(page)]]);
  const res = await send(`/listings?${qs}`);
  return { listings: await res.json(), total: Number(res.headers.get("X-Total-Count")) };
}

export const getListing = (id: string): Promise<Listing> =>
  request(`/listings/${id}`);

// ── Feed ──────────────────────────────────────────────────────────────────
export const getFeed = (page: number, type: string): Promise<Listing[]> =>
  request(`/feed?page=${page}${type ? `&type=${type}` : ""}`);

export const getBecause = (): Promise<Because[]> => request("/feed/because");

// ── Brand submissions ─────────────────────────────────────────────────────
export const getSubmissionTerms = (): Promise<{ permission: string }> =>
  request("/brand-submissions/terms");

export const submitBrand = (submission: BrandSubmission): Promise<{ status: string }> =>
  request("/brand-submissions", { method: "POST", body: JSON.stringify(submission) });

export const sendReport = (report: Report): Promise<{ status: string }> =>
  request("/reports", { method: "POST", body: JSON.stringify(report) });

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
