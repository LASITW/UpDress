import { useCallback } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { recordSwipe } from "../lib/api";
import { useSwipeStore } from "../store/swipeStore";
import type { SwipeDirection } from "../types";

export function useSwipeSession() {
  const advance = useSwipeStore((s) => s.advance);
  const queryClient = useQueryClient();

  const { mutate } = useMutation({
    mutationFn: ({ outfitId, direction }: { outfitId: string; direction: SwipeDirection }) =>
      recordSwipe(outfitId, direction),
    onSuccess: () => {
      for (const key of ["profile", "feed"]) {
        queryClient.invalidateQueries({ queryKey: [key] });
      }
    },
  });

  const swipe = useCallback(
    (outfitId: string, direction: SwipeDirection) => {
      advance();
      mutate({ outfitId, direction });
    },
    [advance, mutate]
  );

  return { swipe };
}
