import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { browseListings } from "../lib/api";
import { FilterPanel } from "../components/browse/FilterPanel";
import { BrowseGrid } from "../components/browse/BrowseGrid";

export function BrowsePage() {
  const [filters, setFilters] = useState<Record<string, string>>({});

  const { data: listings = [], isLoading } = useQuery({
    queryKey: ["browse", filters],
    queryFn: () => browseListings(filters),
    staleTime: 60_000,
  });

  function handleFilterChange(key: string, value: string) {
    setFilters((prev) => ({ ...prev, [key]: value }));
  }

  function handleClear() {
    setFilters({});
  }

  return (
    <div className="max-w-5xl mx-auto px-4 pt-20 pb-12">
      <h1 className="text-2xl font-bold text-white mb-6">Browse</h1>
      <div className="flex gap-8">
        <FilterPanel filters={filters} onChange={handleFilterChange} onClear={handleClear} />
        <div className="flex-1 min-w-0">
          <p className="text-sm text-zinc-500 mb-4">{listings.length} results</p>
          <BrowseGrid listings={listings} isLoading={isLoading} />
        </div>
      </div>
    </div>
  );
}
