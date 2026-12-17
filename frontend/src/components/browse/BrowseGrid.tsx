import type { Listing } from "../../types";
import { useBookmarks } from "../../hooks/useBookmarks";
import { vibeLabel } from "../profile/labels";
import { SaveButton } from "../ui/SaveButton";
import { photo } from "../../lib/photo";

interface BrowseGridProps {
  listings: Listing[];
  isLoading: boolean;
}

interface ListingTileProps {
  listing: Listing;
  saved: boolean;
  onToggleSaved: () => void;
}

/** Partner products earn a commission, which visitors must be told about. */
const isAffiliate = (listing: Listing) => listing.source.startsWith("feed:");

export function ListingTile({ listing, saved, onToggleSaved }: ListingTileProps) {
  const aesthetic = (listing.tags?.aesthetic as string[] | undefined)?.[0];

  return (
    <a
      href={listing.url}
      target="_blank"
      rel={`noopener noreferrer${isAffiliate(listing) ? " sponsored" : ""}`}
      className="group relative bg-zinc-900 rounded-2xl overflow-hidden hover:ring-1 hover:ring-violet-600 transition-all"
    >
      <SaveButton saved={saved} onClick={onToggleSaved} />

      {/* Image */}
      <div className="aspect-[3/4] overflow-hidden bg-zinc-800">
        {listing.images[0] ? (
          <img
            src={photo(listing.images[0], 480)}
            alt={listing.title}
            loading="lazy"
            className="w-full h-full object-cover group-hover:scale-105 transition-transform duration-300"
          />
        ) : (
          <div className="w-full h-full flex items-center justify-center text-zinc-700">
            <svg className="w-8 h-8" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M4 16l4.586-4.586a2 2 0 012.828 0L16 16m-2-2l1.586-1.586a2 2 0 012.828 0L20 14m-6-6h.01M6 20h12a2 2 0 002-2V6a2 2 0 00-2-2H6a2 2 0 00-2 2v12a2 2 0 002 2z" />
            </svg>
          </div>
        )}
      </div>

      {/* Info */}
      <div className="p-3 space-y-1">
        <p className="text-sm font-medium text-white truncate">{listing.title}</p>
        <div className="flex items-center justify-between">
          <p className="text-xs text-zinc-500">{listing.brand ?? listing.source}</p>
          {listing.price && (
            <p className="text-sm font-semibold text-white">${listing.price.toFixed(0)}</p>
          )}
        </div>
        {aesthetic && (
          <p className="text-xs text-violet-400">{vibeLabel(aesthetic)}</p>
        )}
      </div>
    </a>
  );
}

export function BrowseGrid({ listings, isLoading }: BrowseGridProps) {
  const { isSaved, toggleSaved } = useBookmarks();

  if (isLoading) {
    return (
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 gap-4">
        {Array.from({ length: 12 }).map((_, i) => (
          <div key={i} className="aspect-[3/4] bg-zinc-800 rounded-2xl animate-pulse" />
        ))}
      </div>
    );
  }

  if (!listings.length) {
    return (
      <div className="flex flex-col items-center justify-center py-24 text-zinc-600">
        <p className="text-lg">No listings found</p>
        <p className="text-sm mt-1">Try adjusting your filters</p>
      </div>
    );
  }

  return (
    <>
    {listings.some(isAffiliate) && (
      <p className="text-xs text-zinc-400 mb-3">
        We may earn a commission when you buy through links here.
      </p>
    )}
    <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 gap-4">
      {listings.map((listing) => (
        <ListingTile
          key={listing.id}
          listing={listing}
          saved={isSaved(listing.id)}
          onToggleSaved={() => toggleSaved(listing)}
        />
      ))}
    </div>
    </>
  );
}
