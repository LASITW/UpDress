import { useQuery } from "@tanstack/react-query";
import { getBookmarks } from "../lib/api";
import { BrowseGrid } from "../components/browse/BrowseGrid";

export function SavedPage() {
  const { data: listings = [], isLoading } = useQuery({
    queryKey: ["bookmarks"],
    queryFn: getBookmarks,
    staleTime: 30_000,
  });

  return (
    <div className="max-w-5xl mx-auto px-4 pt-20 pb-12">
      <div className="mb-6">
        <h1 className="text-2xl font-bold text-white">Saved</h1>
        <p className="text-sm text-zinc-500 mt-1">
          {listings.length} item{listings.length !== 1 ? "s" : ""} saved
        </p>
      </div>
      <BrowseGrid listings={listings} isLoading={isLoading} />
    </div>
  );
}
