import { useEffect } from "react";
import { useQuery } from "@tanstack/react-query";
import { getDeck } from "../lib/api";
import { useSwipeStore } from "../store/swipeStore";

const RECENT = 3; // swiped cards that still count when spacing brands out

function fetchMore() {
  const { deck, currentIndex } = useSwipeStore.getState();
  return getDeck(deck.slice(Math.max(0, currentIndex - RECENT)).map((card) => card.id));
}

export function useDeck() {
  const { data, isLoading, isError, isFetching, refetch } = useQuery({
    queryKey: ["deck"],
    queryFn: fetchMore,
    staleTime: Infinity, // topped up by SwipeDeck as cards run low
  });

  const addCards = useSwipeStore((s) => s.addCards);

  useEffect(() => {
    if (data) addCards(data);
  }, [data, addCards]);

  return { isLoading, isError, isFetching, refetch };
}
