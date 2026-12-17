import { useCallback, useEffect, useRef } from "react";
import {
  motion,
  useMotionValue,
  useTransform,
  useAnimation,
  type PanInfo,
} from "framer-motion";
import { SwipeCard } from "./SwipeCard";
import { useSwipeSession } from "../../hooks/useSwipeSession";
import { useSwipeStore } from "../../store/swipeStore";
import { useDeck } from "../../hooks/useDeck";

const SWIPE_THRESHOLD = 100;   // px offset to trigger swipe
const VELOCITY_THRESHOLD = 500; // px/s velocity to trigger swipe
const REFILL_AT = 10;           // cards left when the next batch is fetched
const PHOTOS_AHEAD = 8;         // photos loaded before their card is reached

export function SwipeDeck() {
  const { isLoading, isError, isFetching, refetch } = useDeck();
  const { deck, currentIndex } = useSwipeStore();
  const { swipe } = useSwipeSession();

  const x = useMotionValue(0);
  const rotate = useTransform(x, [-300, 0, 300], [-18, 0, 18]);
  const likeOpacity = useTransform(x, [20, 100], [0, 1]);
  const nopeOpacity = useTransform(x, [-100, -20], [1, 0]);
  const controls = useAnimation();
  const swiping = useRef(false);
  const dragged = useRef(false);

  const visibleCards = deck.slice(currentIndex, currentIndex + 3);
  const topCard = visibleCards[0];

  // Fetch more well before the deck runs out. Swiping on must not restart a fetch
  // already under way, or a fast swiper would never get the next batch.
  useEffect(() => {
    if (deck.length > 0 && currentIndex >= deck.length - REFILL_AT) refetch({ cancelRefetch: false });
  }, [currentIndex, deck.length, refetch]);

  useEffect(() => {
    for (const card of deck.slice(currentIndex, currentIndex + PHOTOS_AHEAD)) {
      new Image().src = card.image_url;
    }
  }, [currentIndex, deck]);

  const triggerSwipe = useCallback(
    async (direction: "right" | "left") => {
      // Ignore input while a card is flying off, or it would be swiped twice
      if (!topCard || swiping.current) return;
      swiping.current = true;
      try {
        const target = direction === "right" ? 600 : -600;
        await controls.start({ x: target, opacity: 0, transition: { duration: 0.18 } });
        controls.set({ x: 0, opacity: 1 });
        x.set(0);
        swipe(topCard.id, direction);
      } finally {
        swiping.current = false;
      }
    },
    [topCard, controls, x, swipe]
  );

  // Keyboard support
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "ArrowRight") triggerSwipe("right");
      if (e.key === "ArrowLeft") triggerSwipe("left");
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [triggerSwipe]);

  function onDragEnd(_: unknown, info: PanInfo) {
    const shouldSwipeRight =
      info.offset.x > SWIPE_THRESHOLD || info.velocity.x > VELOCITY_THRESHOLD;
    const shouldSwipeLeft =
      info.offset.x < -SWIPE_THRESHOLD || info.velocity.x < -VELOCITY_THRESHOLD;

    if (shouldSwipeRight) {
      triggerSwipe("right");
    } else if (shouldSwipeLeft) {
      triggerSwipe("left");
    } else {
      // Snap back
      controls.start({ x: 0, transition: { type: "spring", stiffness: 400, damping: 30 } });
    }
  }

  if (isLoading || (!topCard && isFetching)) {
    return (
      <div className="flex items-center justify-center h-full">
        <div className="w-12 h-12 rounded-full border-2 border-violet-500 border-t-transparent animate-spin" />
      </div>
    );
  }

  if (!topCard) {
    return (
      <div className="flex flex-col items-center justify-center h-full gap-4 text-zinc-500">
        <p className="text-lg">
          {isError ? "Couldn't load looks" : "You've seen every look in this section"}
        </p>
        <button
          onClick={() => refetch()}
          className="px-6 py-2 bg-violet-700 text-white rounded-full text-sm hover:bg-violet-600 transition-colors"
        >
          Check again
        </button>
      </div>
    );
  }

  return (
    <div className="flex flex-col w-full h-full select-none">
      {/* Card stack: takes whatever height the buttons leave */}
      <div className="relative flex-1 min-h-0">
      {/* Background cards (stack effect) */}
      {visibleCards.slice(1).map((card, idx) => (
        <SwipeCard
          key={card.id}
          outfit={card}
          isTop={false}
          stackIndex={idx + 1}
        />
      ))}

      {/* Top draggable card */}
      <motion.div
        key={topCard.id}
        className="absolute inset-0 rounded-3xl"
        style={{ x, rotate, zIndex: 20 }}
        animate={controls}
        drag="x"
        dragConstraints={{ left: 0, right: 0 }}
        dragElastic={0.8}
        onPointerDownCapture={() => (dragged.current = false)}
        onDragStart={() => (dragged.current = true)}
        onDragEnd={onDragEnd}
        // Letting go of a drag also counts as a click, which would open the details
        onClickCapture={(e) => dragged.current && e.stopPropagation()}
      >
        {/* Like indicator */}
        <motion.div
          className="absolute top-8 left-6 z-30 border-2 border-green-400 text-green-400 font-bold text-2xl px-3 py-1 rounded-lg rotate-[-15deg]"
          style={{ opacity: likeOpacity }}
        >
          LIKE
        </motion.div>

        {/* Nope indicator */}
        <motion.div
          className="absolute top-8 right-6 z-30 border-2 border-red-400 text-red-400 font-bold text-2xl px-3 py-1 rounded-lg rotate-[15deg]"
          style={{ opacity: nopeOpacity }}
        >
          NOPE
        </motion.div>

        <SwipeCard outfit={topCard} isTop stackIndex={0} />
      </motion.div>
      </div>

      {/* Action buttons: top margin clears the 24px the stacked cards peek out below */}
      <div className="shrink-0 mt-10 flex justify-center gap-6">
        <button
          onClick={() => triggerSwipe("left")}
          className="w-14 h-14 rounded-full bg-zinc-800 border border-zinc-700 flex items-center justify-center text-red-400 hover:bg-zinc-700 transition-colors shadow-lg"
          aria-label="Dislike"
        >
          <svg className="w-6 h-6" fill="none" viewBox="0 0 24 24" stroke="currentColor">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2.5} d="M6 18L18 6M6 6l12 12" />
          </svg>
        </button>
        <button
          onClick={() => triggerSwipe("right")}
          className="w-14 h-14 rounded-full bg-violet-700 border border-violet-600 flex items-center justify-center text-white hover:bg-violet-600 transition-colors shadow-lg"
          aria-label="Like"
        >
          <svg className="w-6 h-6" fill="none" viewBox="0 0 24 24" stroke="currentColor">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2.5} d="M4.318 6.318a4.5 4.5 0 000 6.364L12 20.364l7.682-7.682a4.5 4.5 0 00-6.364-6.364L12 7.636l-1.318-1.318a4.5 4.5 0 00-6.364 0z" />
          </svg>
        </button>
      </div>
    </div>
  );
}
