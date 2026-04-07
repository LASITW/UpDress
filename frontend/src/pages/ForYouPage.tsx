import { useInfiniteQuery } from "@tanstack/react-query";
import { getFeed } from "../lib/api";
import { BrowseGrid } from "../components/browse/BrowseGrid";
import type { Listing } from "../types";

export function ForYouPage() {
  const {
    data,
    isLoading,
    fetchNextPage,
    hasNextPage,
    isFetchingNextPage,
  } = useInfiniteQuery({
    queryKey: ["feed"],
    queryFn: ({ pageParam = 1 }) => getFeed(pageParam as number),
    getNextPageParam: (lastPage, pages) =>
      lastPage.length === 40 ? pages.length + 1 : undefined,
    initialPageParam: 1,
    staleTime: 60_000,
  });

  const listings: Listing[] = data?.pages.flat() ?? [];

  return (
    <div className="max-w-5xl mx-auto px-4 pt-20 pb-12">
      <div className="mb-6">
        <h1 className="text-2xl font-bold text-white">For You</h1>
        <p className="text-sm text-zinc-500 mt-1">
          Personalised picks based on your taste
        </p>
      </div>

      <BrowseGrid listings={listings} isLoading={isLoading} />

      {hasNextPage && (
        <div className="flex justify-center mt-8">
          <button
            onClick={() => fetchNextPage()}
            disabled={isFetchingNextPage}
            className="px-6 py-2 bg-zinc-800 border border-zinc-700 text-zinc-300 rounded-full text-sm hover:bg-zinc-700 transition-colors disabled:opacity-50"
          >
            {isFetchingNextPage ? "Loading…" : "Load more"}
          </button>
        </div>
      )}
    </div>
  );
}
