import { useState } from "react";
import { Link } from "react-router-dom";
import { useInfiniteQuery, useQuery } from "@tanstack/react-query";
import { getBecause, getFeed } from "../lib/api";
import { BrowseGrid, ListingTile } from "../components/browse/BrowseGrid";
import { LoadMore } from "../components/browse/LoadMore";
import { StyleBar } from "../components/profile/StyleBar";
import { vibeLabel } from "../components/profile/labels";
import { useBookmarks } from "../hooks/useBookmarks";
import { useProfile } from "../hooks/useProfile";
import { SWIPES_TO_UNLOCK, type Because, type Profile } from "../types";

const PAGE_SIZE = 40;
const TYPES: [string, string][] = [
  ["", "All"], ["jacket", "Jackets"], ["coat", "Coats"], ["sweater", "Sweaters"], ["hoodie", "Hoodies"],
  ["shirt", "Shirts"], ["t-shirt", "T-shirts"], ["trousers", "Trousers"], ["jeans", "Jeans"],
  ["dress", "Dresses"], ["skirt", "Skirts"], ["shorts", "Shorts"], ["sneakers", "Sneakers"],
  ["boots", "Boots"], ["bag", "Bags"], ["hat", "Hats"],
];

function Locked({ swipes }: { swipes: number }) {
  const left = SWIPES_TO_UNLOCK - swipes;
  return (
    <div className="max-w-sm mx-auto text-center py-24">
      <h2 className="text-xl font-semibold text-white">
        {left > 0 ? "Swipe to build your page" : "Like a few looks first"}
      </h2>
      <p className="text-sm text-zinc-400 mt-2">
        {left > 0
          ? `Everything here is picked from your swipes. ${left} more to go.`
          : "You've passed on everything so far, so there's nothing to match yet."}
      </p>
      <div className="h-1.5 bg-zinc-800 rounded-full mt-6 overflow-hidden">
        <div
          className="h-full bg-violet-600 rounded-full"
          style={{ width: `${Math.min(100, (swipes / SWIPES_TO_UNLOCK) * 100)}%` }}
        />
      </div>
      <Link
        to="/swipe"
        className="inline-block mt-6 px-8 py-3 rounded-full bg-violet-700 text-white font-medium hover:bg-violet-600 transition-colors"
      >
        Go to Discover
      </Link>
      <p className="text-sm text-zinc-400 mt-4">
        Just looking?{" "}
        <Link to="/browse" className="text-violet-300 hover:text-violet-200">Browse everything</Link>
      </p>
    </div>
  );
}

function StyleSummary({ profile }: { profile: Profile }) {
  const { aesthetic, color, type } = profile.leaning;
  const learned = [...aesthetic.map(vibeLabel), ...color, ...type];
  return (
    <div>
      <h1 className="text-2xl font-bold text-white">For You</h1>
      <p className="text-sm text-zinc-400 mt-1">
        Picked from your {profile.total_swipes} swipes and anything you&apos;ve saved.
        {learned.length > 0 && ` You lean ${learned.join(", ")}.`}
      </p>
    </div>
  );
}

function BecauseRow({ row }: { row: Because }) {
  const { isSaved, toggleSaved } = useBookmarks();
  const { outfit, listings } = row;
  const style = outfit.tags.aesthetic_primary;
  return (
    <section>
      <div className="flex items-center gap-3 mb-3">
        <img src={outfit.image_url} alt="" className="w-11 h-14 object-cover object-top rounded-lg" />
        <h2 className="font-semibold text-white">
          Because you liked this {outfit.tags.brands?.[0]} look
          {style && <span className="block text-xs font-normal text-zinc-400">{vibeLabel(style)}</span>}
        </h2>
      </div>
      <div className="flex gap-4 overflow-x-auto no-scrollbar -mx-4 px-4">
        {listings.map((listing) => (
          <div key={listing.id} className="w-40 sm:w-48 shrink-0">
            <ListingTile
              listing={listing}
              saved={isSaved(listing.id)}
              onToggleSaved={() => toggleSaved(listing)}
            />
          </div>
        ))}
      </div>
    </section>
  );
}

export function ForYouPage() {
  const [type, setType] = useState("");
  const { data: profile } = useProfile();
  const unlocked = !!profile?.shop_for && profile.total_swipes >= SWIPES_TO_UNLOCK;

  const { data, isLoading, fetchNextPage, hasNextPage, isFetchingNextPage } = useInfiniteQuery({
    queryKey: ["feed", type],
    queryFn: ({ pageParam }) => getFeed(pageParam, type),
    getNextPageParam: (last, pages) => (last.length === PAGE_SIZE ? pages.length + 1 : undefined),
    initialPageParam: 1,
    staleTime: 60_000,
    enabled: unlocked,
  });
  const { data: because = [] } = useQuery({
    queryKey: ["feed", "because"],
    queryFn: getBecause,
    staleTime: 60_000,
    enabled: unlocked,
  });

  const listings = data?.pages.flat() ?? [];
  const nothingLiked = unlocked && !isLoading && type === "" && listings.length === 0;

  return (
    <div className="max-w-5xl mx-auto px-4 pt-20 pb-12">
      <StyleBar />
      {profile && (!unlocked || nothingLiked) ? (
        <Locked swipes={profile.total_swipes} />
      ) : (
        <div className="mt-6 space-y-10">
          {profile && <StyleSummary profile={profile} />}
          {because.map((row) => <BecauseRow key={row.outfit.id} row={row} />)}

          <section>
            <h2 className="text-lg font-semibold text-white mb-3">Your closest matches</h2>
            <div className="flex gap-2 overflow-x-auto no-scrollbar mb-6 -mx-4 px-4">
              {TYPES.filter(([value]) => profile?.shop_for !== "men" || !["dress", "skirt"].includes(value)).map(
                ([value, label]) => (
                  <button
                    key={value}
                    onClick={() => setType(value)}
                    aria-pressed={type === value}
                    className={`shrink-0 px-4 py-1.5 rounded-full text-sm transition-colors ${
                      type === value ? "bg-white text-zinc-900 font-medium" : "bg-zinc-900 text-zinc-300 hover:bg-zinc-800"
                    }`}
                  >
                    {label}
                  </button>
                )
              )}
            </div>
            <BrowseGrid listings={listings} isLoading={isLoading || !profile} />
            <LoadMore hasMore={hasNextPage} isLoading={isFetchingNextPage} onLoad={fetchNextPage} />
          </section>
        </div>
      )}
    </div>
  );
}
