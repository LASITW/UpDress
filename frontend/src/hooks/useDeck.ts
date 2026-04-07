import { useEffect } from "react";
import { useQuery } from "@tanstack/react-query";
import { getDeck } from "../lib/api";
import { useSwipeStore } from "../store/swipeStore";

export function useDeck() {
  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["deck"],
    queryFn: getDeck,
    staleTime: 60_000,
    refetchOnWindowFocus: false,
  });

  const setDeck = useSwipeStore((s) => s.setDeck);

  useEffect(() => {
    if (data) setDeck(data);
  }, [data, setDeck]);

  return { isLoading, error, refetch };
}
