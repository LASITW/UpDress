import { useState } from "react";
import { useProfile, useSaveProfile } from "../../hooks/useProfile";
import { SECTIONS, vibeLabel } from "./labels";
import { StyleSetup } from "./StyleSetup";

/** Section switch, plus the vibe picker on the pages that use vibes. */
export function StyleBar({ showVibes = true }: { showVibes?: boolean }) {
  const [editing, setEditing] = useState(false);
  const { data: profile } = useProfile();
  const { mutate: save, isPending } = useSaveProfile();

  if (!profile?.shop_for) return <div className="h-8" />;

  return (
    <div className="flex items-center justify-between gap-3 h-8">
      <div className="flex bg-zinc-900 rounded-full p-0.5" role="group" aria-label="Shopping for">
        {SECTIONS.map(({ value, label }) => (
          <button
            key={value}
            disabled={isPending}
            aria-pressed={profile.shop_for === value}
            onClick={() =>
              value !== profile.shop_for && save({ shop_for: value, vibes: profile.vibes })
            }
            className={`px-3 py-1 rounded-full text-xs font-medium transition-colors ${
              profile.shop_for === value ? "bg-zinc-700 text-white" : "text-zinc-400 hover:text-white"
            }`}
          >
            {label}
          </button>
        ))}
      </div>
      {showVibes && (
        <button
          onClick={() => setEditing(true)}
          className="min-w-0 truncate text-xs text-violet-300 hover:text-violet-200"
        >
          {profile.vibes.length ? profile.vibes.map(vibeLabel).join(", ") : "Pick your vibes"}
        </button>
      )}
      {editing && <StyleSetup profile={profile} onClose={() => setEditing(false)} />}
    </div>
  );
}
