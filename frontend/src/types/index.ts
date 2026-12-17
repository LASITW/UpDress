export interface OutfitTagSet {
  color_palette: string[];
  patterns: string[];
  item_types: string[];
  fits: string[];
  brand_tiers: string[];
  brand_tier_dominant: string | null;
  brands: string[];
  aesthetic_primary: string | null;
  aesthetic_secondary: string[];
  aesthetic_blend: Record<string, number>;
  silhouette_overall: string | null;
  mood: string | null;
  season: string[];
  price_tier: string | null;
  item_count: number;
  completeness_score: number;
  image_quality_score: number;
  confidence: number;
}

export interface OutfitItem {
  id: string;
  listing_id: string;
  confidence: number;
  item_role: string;
}

export interface Outfit {
  id: string;
  image_url: string;
  source_url: string | null;
  source_type: string | null;
  tags: OutfitTagSet;
  completeness_score: number;
  trending_score: number;
  items: OutfitItem[];
  created_at: string;
}

export interface Listing {
  id: string;
  source: string;
  url: string;
  title: string;
  price: number | null;
  currency: string;
  brand: string | null;
  category: string | null;
  condition: string | null;
  images: string[];
  tags: Record<string, unknown>;
  available: boolean;
  listed_at: string | null;
}

export interface Brand {
  id: string;
  name: string;
  tier: string | null;
  aesthetic_tags: string[];
  price_range: string | null;
  logo_url: string | null;
  score: number | null;
  is_followed: boolean;
}

export const AESTHETICS = [
  "streetwear", "minimalist", "preppy", "old-money", "gorpcore",
  "techwear", "y2k", "vintage", "workwear", "cottagecore",
  "dark-academia", "avant-garde", "sport", "luxury-casual",
];

export interface BrandSubmission {
  brand_name: string;
  website: string;
  contact_email: string;
  sells: "men" | "women" | "unisex";
  aesthetics: string[];
  feed_url: string | null;
  about: string | null;
  permission: true;
}

export type ShopFor = "men" | "women" | "all";

export interface Profile {
  shop_for: ShopFor | null; // null until the first-visit setup is done
  vibes: string[];
  total_swipes: number;
  leaning: { aesthetic: string[]; color: string[]; type: string[] };
}

export interface Vibe {
  name: string;
  count: number;
  images: string[];
}

export interface Because {
  outfit: Outfit;
  listings: Listing[];
}

/** Swipes needed before For You has enough to go on. */
export const SWIPES_TO_UNLOCK = 10;

export type SwipeDirection = "right" | "left";
export type SwipeEventType = "swipe" | "save" | "tap" | "buy" | "share" | "swipe_after_detail";

export interface Report {
  kind: "remove_photos" | "wrong_label" | "other";
  brand: string | null;
  message: string;
  contact_email: string | null;
}
