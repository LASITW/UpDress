import { useState } from "react";
import type { Outfit } from "../../types";
import { TagBadge } from "../ui/TagBadge";
import { OutfitDetail } from "./OutfitDetail";

interface SwipeCardProps {
  outfit: Outfit;
  isTop: boolean;
  stackIndex: number; // 0 = top, 1 = second, 2 = third
}

export function SwipeCard({ outfit, isTop, stackIndex }: SwipeCardProps) {
  const [detailOpen, setDetailOpen] = useState(false);
  const { tags } = outfit;

  const scale = 1 - stackIndex * 0.04;
  const translateY = stackIndex * 12;

  return (
    <>
      <div
        className="absolute inset-0 rounded-3xl overflow-hidden cursor-pointer shadow-2xl"
        style={{
          transform: `scale(${scale}) translateY(${translateY}px)`,
          zIndex: 10 - stackIndex,
          transformOrigin: "bottom center",
          transition: isTop ? "none" : "transform 0.3s ease",
          pointerEvents: isTop ? "auto" : "none",
        }}
        onClick={() => isTop && setDetailOpen(true)}
      >
        {/* Outfit Image */}
        <img
          src={outfit.image_url}
          alt={`${tags.brands?.[0] ?? ""} ${tags.item_types?.[0] ?? "outfit"}`.trim()}
          className="w-full h-full object-cover"
          draggable={false}
        />

        {/* Bottom gradient overlay */}
        <div className="absolute inset-0 bg-gradient-to-t from-black/80 via-black/20 to-transparent" />

        {/* Info overlay */}
        <div className="absolute bottom-0 left-0 right-0 p-5 space-y-2">
          {/* Aesthetic tags */}
          <div className="flex flex-wrap gap-1.5">
            {tags.aesthetic_primary && (
              <TagBadge label={tags.aesthetic_primary} variant="aesthetic" />
            )}
            {tags.aesthetic_secondary?.slice(0, 2).map((a) => (
              <TagBadge key={a} label={a} variant="aesthetic" />
            ))}
            {tags.item_types?.slice(0, 2).map((t) => (
              <TagBadge key={t} label={t} variant="type" />
            ))}
          </div>

          {/* Brands + price */}
          <div className="flex items-center justify-between">
            <p className="text-sm text-zinc-300 font-medium truncate">
              {tags.brands?.slice(0, 3).join(" · ") || ""}
            </p>
            {tags.price_tier && (
              <span className="text-sm font-semibold text-white bg-black/40 px-2 py-0.5 rounded-lg">
                {tags.price_tier}
              </span>
            )}
          </div>
        </div>

        {/* Completeness indicator — subtle dot if not fully linked */}
        {outfit.completeness_score < 0.4 && (
          <div className="absolute top-4 right-4 w-2 h-2 rounded-full bg-zinc-500 opacity-60" />
        )}
      </div>

      {detailOpen && (
        <OutfitDetail outfit={outfit} onClose={() => setDetailOpen(false)} />
      )}
    </>
  );
}
