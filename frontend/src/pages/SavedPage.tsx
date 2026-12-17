import { useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { getBookmarks, removeBookmark } from "../lib/api";
import type { Listing } from "../types";
import { photo } from "../lib/photo";

function SavedListingTile({ listing, onRemove }: { listing: Listing; onRemove: () => void }) {
  const [removing, setRemoving] = useState(false);
  const aesthetic = (listing.tags?.aesthetic as string[] | undefined)?.[0];

  const handleRemove = async (e: React.MouseEvent) => {
    e.preventDefault();
    e.stopPropagation();
    setRemoving(true);
    try {
      await onRemove();
    } finally {
      setRemoving(false);
    }
  };

  return (
    <div className="group relative bg-zinc-900 rounded-2xl overflow-hidden border border-zinc-800 hover:border-zinc-700 transition-colors">
      {/* Remove button */}
      <button
        onClick={handleRemove}
        disabled={removing}
        aria-label="Remove bookmark"
        className="absolute top-2 right-2 z-10 w-7 h-7 rounded-full bg-black/60 backdrop-blur flex items-center justify-center opacity-0 group-hover:opacity-100 transition-opacity hover:bg-red-900/60"
      >
        {removing ? (
          <span className="w-3 h-3 border border-white/40 border-t-white rounded-full animate-spin" />
        ) : (
          <svg className="w-3.5 h-3.5 text-white" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
            <path strokeLinecap="round" strokeLinejoin="round" d="M6 18L18 6M6 6l12 12" />
          </svg>
        )}
      </button>

      <a href={listing.url} target="_blank" rel="noopener noreferrer">
        {/* Image */}
        <div className="aspect-[3/4] overflow-hidden bg-zinc-800">
          {listing.images[0] ? (
            <img
              src={photo(listing.images[0], 480)}
              loading="lazy"
              alt={listing.title}
              className="w-full h-full object-cover group-hover:scale-105 transition-transform duration-300"
            />
          ) : (
            <div className="w-full h-full flex items-center justify-center text-zinc-700">
              <svg className="w-8 h-8" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5}
                  d="M4 16l4.586-4.586a2 2 0 012.828 0L16 16m-2-2l1.586-1.586a2 2 0 012.828 0L20 14m-6-6h.01M6 20h12a2 2 0 002-2V6a2 2 0 00-2-2H6a2 2 0 00-2 2v12a2 2 0 002 2z" />
              </svg>
            </div>
          )}
        </div>

        {/* Info */}
        <div className="p-3 space-y-1">
          <p className="text-sm font-medium text-white truncate">{listing.title}</p>
          <div className="flex items-center justify-between">
            <p className="text-xs text-zinc-500">{listing.brand ?? listing.source}</p>
            {listing.price != null && (
              <p className="text-sm font-semibold text-white">${listing.price.toFixed(0)}</p>
            )}
          </div>
          {aesthetic && (
            <p className="text-xs text-violet-400">{aesthetic}</p>
          )}
        </div>
      </a>
    </div>
  );
}

export function SavedPage() {
  const queryClient = useQueryClient();

  const { data: listings = [], isLoading, isError } = useQuery({
    queryKey: ["bookmarks"],
    queryFn: getBookmarks,
    staleTime: 30_000,
  });

  const { mutate: remove } = useMutation({
    mutationFn: (listingId: string) => removeBookmark(listingId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["bookmarks"] });
    },
  });

  return (
    <div className="max-w-5xl mx-auto px-4 pt-20 pb-12">
      <div className="mb-6">
        <h1 className="text-2xl font-bold text-white">Saved</h1>
        <p className="text-sm text-zinc-500 mt-1">
          {isLoading ? "Loading…" : `${listings.length} item${listings.length !== 1 ? "s" : ""} saved`}
        </p>
      </div>

      {isError && (
        <div className="flex flex-col items-center justify-center py-16 text-zinc-600">
          <p className="text-lg">Could not load saved items</p>
          <button
            onClick={() => queryClient.invalidateQueries({ queryKey: ["bookmarks"] })}
            className="mt-3 px-4 py-2 rounded-full bg-zinc-800 text-zinc-300 text-sm hover:bg-zinc-700 transition-colors"
          >
            Retry
          </button>
        </div>
      )}

      {isLoading && (
        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 gap-4">
          {Array.from({ length: 8 }).map((_, i) => (
            <div key={i} className="aspect-[3/4] bg-zinc-800 rounded-2xl animate-pulse" />
          ))}
        </div>
      )}

      {!isLoading && !isError && listings.length === 0 && (
        <div className="flex flex-col items-center justify-center py-24 text-zinc-600">
          <svg className="w-12 h-12 mb-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1}>
            <path strokeLinecap="round" strokeLinejoin="round"
              d="M5 5a2 2 0 012-2h10a2 2 0 012 2v16l-7-3.5L5 21V5z" />
          </svg>
          <p className="text-lg">Nothing saved yet</p>
          <p className="text-sm mt-1">Tap the bookmark icon on any item to save it</p>
        </div>
      )}

      {!isLoading && !isError && listings.length > 0 && (
        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 gap-4">
          {listings.map((listing) => (
            <SavedListingTile
              key={listing.id}
              listing={listing}
              onRemove={() => remove(listing.id)}
            />
          ))}
        </div>
      )}
    </div>
  );
}
