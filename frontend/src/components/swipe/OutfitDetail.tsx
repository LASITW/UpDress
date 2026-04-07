import { useEffect } from "react";
import { useQuery } from "@tanstack/react-query";
import { motion, AnimatePresence } from "framer-motion";
import type { Outfit, Listing } from "../../types";
import { getSimilarOutfits, getListing, addBookmark } from "../../lib/api";
import { TagBadge } from "../ui/TagBadge";

interface OutfitDetailProps {
  outfit: Outfit;
  onClose: () => void;
}

function ListingCard({ listingId }: { listingId: string }) {
  const { data: listing } = useQuery<Listing>({
    queryKey: ["listing", listingId],
    queryFn: () => getListing(listingId),
  });

  if (!listing) return <div className="h-32 bg-zinc-800 rounded-xl animate-pulse" />;

  return (
    <a
      href={listing.url}
      target="_blank"
      rel="noopener noreferrer"
      className="flex items-center gap-3 bg-zinc-800 hover:bg-zinc-700 rounded-xl p-3 transition-colors"
    >
      {listing.images[0] && (
        <img
          src={listing.images[0]}
          alt={listing.title}
          className="w-16 h-16 object-cover rounded-lg flex-shrink-0"
        />
      )}
      <div className="flex-1 min-w-0">
        <p className="text-sm font-medium text-white truncate">{listing.title}</p>
        <p className="text-xs text-zinc-400">{listing.brand}</p>
        {listing.price && (
          <p className="text-sm font-semibold text-white mt-1">
            ${listing.price.toFixed(0)}
          </p>
        )}
      </div>
      <svg className="w-4 h-4 text-zinc-500" fill="none" viewBox="0 0 24 24" stroke="currentColor">
        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M10 6H6a2 2 0 00-2 2v10a2 2 0 002 2h10a2 2 0 002-2v-4M14 4h6m0 0v6m0-6L10 14" />
      </svg>
    </a>
  );
}

export function OutfitDetail({ outfit, onClose }: OutfitDetailProps) {
  const { tags, items } = outfit;

  const { data: similarOutfits } = useQuery<Outfit[]>({
    queryKey: ["similar-outfits", outfit.id],
    queryFn: () => getSimilarOutfits(outfit.id),
    enabled: true,
  });

  // Trap scroll
  useEffect(() => {
    document.body.style.overflow = "hidden";
    return () => { document.body.style.overflow = ""; };
  }, []);

  const handleBookmark = async () => {
    if (items[0]) {
      await addBookmark(items[0].listing_id);
    }
  };

  return (
    <AnimatePresence>
      <motion.div
        className="fixed inset-0 z-50 flex items-end justify-center"
        initial={{ opacity: 0 }}
        animate={{ opacity: 1 }}
        exit={{ opacity: 0 }}
      >
        {/* Backdrop */}
        <div
          className="absolute inset-0 bg-black/70 backdrop-blur-sm"
          onClick={onClose}
        />

        {/* Sheet */}
        <motion.div
          className="relative w-full max-w-lg bg-zinc-900 rounded-t-3xl overflow-hidden max-h-[90svh] flex flex-col"
          initial={{ y: "100%" }}
          animate={{ y: 0 }}
          exit={{ y: "100%" }}
          transition={{ type: "spring", damping: 30, stiffness: 300 }}
        >
          {/* Drag handle */}
          <div className="flex justify-center pt-3 pb-1">
            <div className="w-10 h-1 rounded-full bg-zinc-700" />
          </div>

          <div className="overflow-y-auto no-scrollbar flex-1 px-5 pb-8 pt-2 space-y-6">
            {/* Outfit image + actions */}
            <div className="relative rounded-2xl overflow-hidden aspect-[3/4]">
              <img
                src={outfit.image_url}
                alt={tags.aesthetic_primary ?? "outfit"}
                className="w-full h-full object-cover"
              />
              <button
                onClick={handleBookmark}
                className="absolute top-3 right-3 bg-black/50 backdrop-blur-sm rounded-full p-2"
              >
                <svg className="w-5 h-5 text-white" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M5 5a2 2 0 012-2h10a2 2 0 012 2v16l-7-3.5L5 21V5z" />
                </svg>
              </button>
            </div>

            {/* Tags */}
            <div className="flex flex-wrap gap-2">
              {tags.aesthetic_primary && <TagBadge label={tags.aesthetic_primary} variant="aesthetic" />}
              {tags.aesthetic_secondary?.map((a) => <TagBadge key={a} label={a} variant="aesthetic" />)}
              {tags.item_types?.map((t) => <TagBadge key={t} label={t} variant="type" />)}
              {tags.fits?.map((f) => <TagBadge key={f} label={f} />)}
              {tags.mood && <TagBadge label={tags.mood} />}
            </div>

            {/* Shop This Look */}
            {items.length > 0 && (
              <div>
                <h3 className="text-sm font-semibold text-zinc-400 uppercase tracking-wider mb-3">
                  Shop This Look
                </h3>
                <div className="space-y-2">
                  {items
                    .filter((i) => i.confidence >= 0.6)
                    .map((item) => (
                      <ListingCard key={item.id} listingId={item.listing_id} />
                    ))}
                </div>
              </div>
            )}

            {/* Similar outfits */}
            {similarOutfits && similarOutfits.length > 0 && (
              <div>
                <h3 className="text-sm font-semibold text-zinc-400 uppercase tracking-wider mb-3">
                  Similar Looks
                </h3>
                <div className="grid grid-cols-3 gap-2">
                  {similarOutfits.slice(0, 6).map((o) => (
                    <div key={o.id} className="aspect-[2/3] rounded-xl overflow-hidden">
                      <img
                        src={o.image_url}
                        alt={o.tags.aesthetic_primary ?? "outfit"}
                        className="w-full h-full object-cover"
                      />
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        </motion.div>
      </motion.div>
    </AnimatePresence>
  );
}
