import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { getRecommendedBrands } from "../lib/api";
import { BrandCard } from "../components/brands/BrandCard";

export function BrandsPage() {
  const { data: brands = [], isLoading } = useQuery({
    queryKey: ["brands-recommended"],
    queryFn: getRecommendedBrands,
    staleTime: 5 * 60_000,
  });

  return (
    <div className="max-w-5xl mx-auto px-4 pt-20 pb-12">
      <div className="mb-6 flex items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-white">Discover Brands</h1>
          <p className="text-sm text-zinc-400 mt-1">
            Brands you might love, based on your style
          </p>
        </div>
        <Link to="/submit-brand" className="shrink-0 text-sm text-violet-300 hover:text-violet-200">
          Submit your brand
        </Link>
      </div>

      {isLoading ? (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
          {Array.from({ length: 9 }).map((_, i) => (
            <div key={i} className="h-32 bg-zinc-800 rounded-2xl animate-pulse" />
          ))}
        </div>
      ) : brands.length === 0 ? (
        <div className="flex flex-col items-center justify-center py-24 text-zinc-600">
          <p className="text-lg">Swipe some outfits first</p>
          <p className="text-sm mt-1">We&apos;ll recommend brands based on your taste</p>
        </div>
      ) : (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
          {brands.map((brand) => (
            <BrandCard key={brand.id} brand={brand} />
          ))}
        </div>
      )}
    </div>
  );
}
