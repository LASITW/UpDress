import { useState } from "react";
import type { Brand } from "../../types";
import { followBrand, unfollowBrand } from "../../lib/api";
import { TagBadge } from "../ui/TagBadge";

interface BrandCardProps {
  brand: Brand;
}

export function BrandCard({ brand }: BrandCardProps) {
  const [followed, setFollowed] = useState(brand.is_followed);
  const [loading, setLoading] = useState(false);

  const handleFollow = async (e: React.MouseEvent) => {
    e.preventDefault();
    setLoading(true);
    try {
      if (followed) {
        await unfollowBrand(brand.name);
        setFollowed(false);
      } else {
        await followBrand(brand.name);
        setFollowed(true);
      }
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="bg-zinc-900 rounded-2xl p-4 flex flex-col gap-3 border border-zinc-800 hover:border-zinc-700 transition-colors">
      {/* Logo / placeholder */}
      <div className="flex items-center gap-3">
        <div className="w-12 h-12 rounded-xl bg-zinc-800 flex items-center justify-center overflow-hidden flex-shrink-0">
          {brand.logo_url ? (
            <img src={brand.logo_url} alt={brand.name} className="w-full h-full object-cover" />
          ) : (
            <span className="text-lg font-bold text-zinc-500">
              {brand.name.charAt(0).toUpperCase()}
            </span>
          )}
        </div>
        <div className="flex-1 min-w-0">
          <p className="font-semibold text-white truncate">{brand.name}</p>
          {brand.tier && <p className="text-xs text-zinc-500 capitalize">{brand.tier}</p>}
        </div>
        <button
          onClick={handleFollow}
          disabled={loading}
          className={`px-3 py-1.5 rounded-full text-xs font-medium border transition-colors flex-shrink-0 ${
            followed
              ? "border-violet-600 bg-violet-900/40 text-violet-300 hover:bg-red-900/30 hover:border-red-700 hover:text-red-300"
              : "border-zinc-700 bg-zinc-800 text-zinc-300 hover:border-violet-600 hover:text-violet-300"
          }`}
        >
          {followed ? "Following" : "Follow"}
        </button>
      </div>

      {/* Aesthetic tags */}
      {brand.aesthetic_tags.length > 0 && (
        <div className="flex flex-wrap gap-1">
          {brand.aesthetic_tags.slice(0, 3).map((tag) => (
            <TagBadge key={tag} label={tag} variant="aesthetic" />
          ))}
        </div>
      )}

      {/* Price range + match score */}
      <div className="flex items-center justify-between text-xs text-zinc-500">
        {brand.price_range && <span>{brand.price_range}</span>}
        {brand.score != null && brand.score > 0 && (
          <span className="text-violet-400">{Math.round(brand.score * 100)}% match</span>
        )}
      </div>
    </div>
  );
}
