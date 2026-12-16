import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { getVibes } from "../../lib/api";
import { useSaveProfile } from "../../hooks/useProfile";
import type { Profile, ShopFor } from "../../types";
import { SECTIONS, vibeLabel } from "./labels";

const MAX_VIBES = 5;

interface StyleSetupProps {
  profile: Profile;
  onClose?: () => void; // absent on first visit, when a section must be chosen
}

export function StyleSetup({ profile, onClose }: StyleSetupProps) {
  const [shopFor, setShopFor] = useState<ShopFor | null>(profile.shop_for);
  const [vibes, setVibes] = useState<string[]>(profile.vibes);
  const { mutate: save, isPending, isError } = useSaveProfile();

  const { data: options = [], isLoading } = useQuery({
    queryKey: ["vibes", shopFor],
    queryFn: () => getVibes(shopFor!),
    enabled: shopFor !== null,
    staleTime: 5 * 60_000,
  });

  useEffect(() => {
    document.body.style.overflow = "hidden";
    return () => { document.body.style.overflow = ""; };
  }, []);

  useEffect(() => {
    if (!onClose) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  const toggle = (name: string) =>
    setVibes((prev) =>
      prev.includes(name)
        ? prev.filter((v) => v !== name)
        : prev.length < MAX_VIBES ? [...prev, name] : prev
    );

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="style-setup-title"
      className="fixed inset-0 z-50 bg-zinc-950 flex flex-col"
    >
      <div className="flex-1 overflow-y-auto">
        <div className="max-w-3xl mx-auto px-4 py-10 space-y-8">
          <div className="flex items-start justify-between gap-4">
            <div>
              <h1 id="style-setup-title" className="text-2xl font-bold text-white">
                What are you shopping for?
              </h1>
              <p className="text-sm text-zinc-400 mt-1">
                This sets what you see in Discover, Browse and For You.
              </p>
            </div>
            {onClose && (
              <button onClick={onClose} className="text-sm text-zinc-400 hover:text-white">
                Cancel
              </button>
            )}
          </div>

          <div className="grid grid-cols-3 gap-3">
            {SECTIONS.map(({ value, label }) => (
              <button
                key={value}
                onClick={() => setShopFor(value)}
                aria-pressed={shopFor === value}
                className={`py-4 rounded-2xl border font-medium transition-colors ${
                  shopFor === value
                    ? "bg-violet-700 border-violet-500 text-white"
                    : "bg-zinc-900 border-zinc-700 text-zinc-300 hover:border-zinc-500"
                }`}
              >
                {label}
              </button>
            ))}
          </div>

          {shopFor && (
            <section>
              <h2 className="text-lg font-semibold text-white">Pick the vibes you like</h2>
              <p className="text-sm text-zinc-400 mt-1 mb-4">
                Up to {MAX_VIBES}, or skip this and let your swipes decide.
              </p>
              <div className="grid grid-cols-2 sm:grid-cols-3 gap-3">
                {isLoading &&
                  Array.from({ length: 9 }).map((_, i) => (
                    <div key={i} className="h-40 bg-zinc-900 rounded-2xl animate-pulse" />
                  ))}
                {options.map((vibe) => {
                  const selected = vibes.includes(vibe.name);
                  return (
                    <button
                      key={vibe.name}
                      onClick={() => toggle(vibe.name)}
                      aria-pressed={selected}
                      disabled={!selected && vibes.length >= MAX_VIBES}
                      className={`text-left rounded-2xl overflow-hidden border-2 bg-zinc-900 transition-colors disabled:opacity-40 ${
                        selected ? "border-violet-500" : "border-transparent hover:border-zinc-600"
                      }`}
                    >
                      <div className="flex h-32 gap-0.5">
                        {vibe.images.map((src) => (
                          <img key={src} src={src} alt="" className="flex-1 min-w-0 object-cover object-top" />
                        ))}
                      </div>
                      <p className="px-3 py-2 text-sm font-medium text-white">{vibeLabel(vibe.name)}</p>
                    </button>
                  );
                })}
              </div>
            </section>
          )}
        </div>
      </div>

      <div className="border-t border-zinc-800 p-4">
        <div className="max-w-3xl mx-auto flex items-center justify-end gap-4">
          {isError && <p className="text-sm text-red-400">Couldn&apos;t save that. Try again.</p>}
          <button
            disabled={!shopFor || isPending}
            onClick={() => save({ shop_for: shopFor!, vibes }, { onSuccess: onClose })}
            className="px-8 py-3 rounded-full bg-violet-700 text-white font-medium hover:bg-violet-600 transition-colors disabled:opacity-40"
          >
            {isPending ? "Saving…" : profile.shop_for ? "Save" : "Start swiping"}
          </button>
        </div>
      </div>
    </div>
  );
}
