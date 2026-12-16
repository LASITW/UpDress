import { useEffect, useRef } from "react";

interface LoadMoreProps {
  hasMore: boolean;
  isLoading: boolean;
  onLoad: () => void;
}

/** Loads the next page as it nears the viewport; the button is the fallback. */
export function LoadMore({ hasMore, isLoading, onLoad }: LoadMoreProps) {
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const el = ref.current;
    if (!el || !hasMore || isLoading) return;
    const observer = new IntersectionObserver(
      ([entry]) => entry.isIntersecting && onLoad(),
      { rootMargin: "600px" }
    );
    observer.observe(el);
    return () => observer.disconnect();
  }, [hasMore, isLoading, onLoad]);

  if (!hasMore) return null;
  return (
    <div ref={ref} className="flex justify-center mt-8">
      <button
        onClick={onLoad}
        disabled={isLoading}
        className="px-6 py-2 bg-zinc-800 border border-zinc-700 text-zinc-300 rounded-full text-sm hover:bg-zinc-700 transition-colors disabled:opacity-50"
      >
        {isLoading ? "Loading…" : "Load more"}
      </button>
    </div>
  );
}
