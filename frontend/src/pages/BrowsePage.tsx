import { useState } from "react";
import { keepPreviousData, useInfiniteQuery } from "@tanstack/react-query";
import { browseListings, type BrowseSort } from "../lib/api";
import { FilterPanel } from "../components/browse/FilterPanel";
import { BrowseGrid } from "../components/browse/BrowseGrid";
import { LoadMore } from "../components/browse/LoadMore";
import { StyleBar } from "../components/profile/StyleBar";
import { useProfile } from "../hooks/useProfile";

const PAGE_SIZE = 40;

export function BrowsePage() {
  const [filters, setFilters] = useState<Record<string, string>>({});
  const [showFilters, setShowFilters] = useState(false); // small screens only
  const [sort, setSort] = useState<BrowseSort>("featured");
  const { data: profile } = useProfile();

  const { data, isLoading, fetchNextPage, hasNextPage, isFetchingNextPage } = useInfiniteQuery({
    queryKey: ["browse", filters, sort],
    queryFn: ({ pageParam }) => browseListings(filters, sort, pageParam),
    getNextPageParam: (last, pages) =>
      pages.length * PAGE_SIZE < last.total ? pages.length + 1 : undefined,
    initialPageParam: 1,
    staleTime: 60_000,
    placeholderData: keepPreviousData,
    enabled: !!profile?.shop_for,
  });

  const activeCount = Object.values(filters).filter(Boolean).length;
  const total = data?.pages[0].total ?? 0;

  return (
    <div className="max-w-5xl mx-auto px-4 pt-20 pb-12">
      <StyleBar showVibes={false} />
      <div className="my-6">
        <h1 className="text-2xl font-bold text-white">Browse</h1>
        <p className="text-sm text-zinc-400 mt-1">The whole shop, from every brand.</p>
      </div>
      <div className="flex flex-col md:flex-row gap-8">
        <button
          onClick={() => setShowFilters((v) => !v)}
          aria-expanded={showFilters}
          className="md:hidden self-start -mb-4 px-4 py-2 rounded-full bg-zinc-900 text-sm text-zinc-300"
        >
          {showFilters ? "Hide filters" : activeCount ? `Filters (${activeCount})` : "Filters"}
        </button>
        <div className={`${showFilters ? "" : "hidden"} md:block`}>
          <FilterPanel
            filters={filters}
            onChange={(key, value) => setFilters((prev) => ({ ...prev, [key]: value }))}
            onClear={() => setFilters({})}
          />
        </div>
        <div className="flex-1 min-w-0">
          <div className="flex items-center justify-between mb-4">
            <p className="text-sm text-zinc-400">{total.toLocaleString()} results</p>
            <label className="text-sm text-zinc-400">
              Sort{" "}
              <select
                value={sort}
                onChange={(e) => setSort(e.target.value as BrowseSort)}
                className="bg-zinc-900 border border-zinc-700 rounded-lg px-2 py-1 text-white"
              >
                <option value="featured">Featured</option>
                <option value="newest">Newest</option>
                <option value="price_low">Price: low to high</option>
                <option value="price_high">Price: high to low</option>
              </select>
            </label>
          </div>
          <BrowseGrid
            listings={data?.pages.flatMap((p) => p.listings) ?? []}
            isLoading={isLoading || !profile}
          />
          <LoadMore hasMore={hasNextPage} isLoading={isFetchingNextPage} onLoad={fetchNextPage} />
        </div>
      </div>
    </div>
  );
}
