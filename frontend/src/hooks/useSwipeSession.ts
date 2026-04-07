import { useCallback } from "react";
import { useMutation } from "@tanstack/react-query";
import { recordSwipe } from "../lib/api";
import { useSwipeStore } from "../store/swipeStore";
import type { SwipeDirection, SwipeEventType } from "../types";

export function useSwipeSession() {
  const { advance, appendCard, markSeen } = useSwipeStore();

  const mutation = useMutation({
    mutationFn: ({
      outfitId,
      direction,
      eventType,
    }: {
      outfitId: string;
      direction: SwipeDirection;
      eventType?: SwipeEventType;
    }) => recordSwipe(outfitId, direction, eventType),

    onSuccess: (data) => {
      // Append the pre-fetched next card from server
      if (data.next_card) {
        appendCard(data.next_card);
      }
    },
  });

  const swipe = useCallback(
    (outfitId: string, direction: SwipeDirection, eventType?: SwipeEventType) => {
      advance();
      markSeen(outfitId);
      mutation.mutate({ outfitId, direction, eventType });
    },
    [advance, markSeen, mutation]
  );

  return { swipe, isPending: mutation.isPending };
}
