import { SwipeDeck } from "../components/swipe/SwipeDeck";

export function SwipePage() {
  return (
    <div className="flex flex-col items-center justify-center min-h-svh pt-14 pb-24 px-4">
      <div className="relative w-full max-w-sm" style={{ height: "calc(100svh - 180px)" }}>
        <SwipeDeck />
      </div>
    </div>
  );
}
