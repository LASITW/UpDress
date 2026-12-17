import { Link } from "react-router-dom";
import { StyleBar } from "../components/profile/StyleBar";
import { vibeLabel } from "../components/profile/labels";
import { SwipeDeck } from "../components/swipe/SwipeDeck";
import { useDeck } from "../hooks/useDeck";
import { useProfile } from "../hooks/useProfile";
import { SWIPES_TO_UNLOCK } from "../types";

function TasteStatus() {
  const { data: profile } = useProfile();
  if (!profile) return <div className="h-5" />;

  const left = SWIPES_TO_UNLOCK - profile.total_swipes;
  const leaning = [...profile.leaning.aesthetic.slice(0, 2).map(vibeLabel), ...profile.leaning.color.slice(0, 1)];

  return (
    <p className="h-5 text-xs text-zinc-400 text-center truncate">
      {left > 0 ? (
        `${left} more ${left === 1 ? "swipe" : "swipes"} to unlock For You`
      ) : (
        <>
          {leaning.length > 0 && <>Leaning {leaning.join(", ")}. </>}
          <Link to="/for-you" className="text-violet-300 hover:text-violet-200">
            See your picks
          </Link>
        </>
      )}
    </p>
  );
}

export function SwipePage() {
  const { data: profile } = useProfile();
  useDeck();   // starts now, alongside the profile rather than after it
  return (
    <div className="flex justify-center h-svh pt-[4.25rem] pb-4 px-4">
      <div className="flex flex-col gap-2 w-full max-w-sm h-full">
        <StyleBar />
        <TasteStatus />
        <div className="flex-1 min-h-0">{profile?.shop_for && <SwipeDeck />}</div>
      </div>
    </div>
  );
}
