import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { getProfile, saveProfile } from "../lib/api";
import { useSwipeStore } from "../store/swipeStore";

export function useProfile() {
  return useQuery({ queryKey: ["profile"], queryFn: getProfile, staleTime: 60_000 });
}

export function useSaveProfile() {
  const queryClient = useQueryClient();
  const clearDeck = useSwipeStore((s) => s.clearDeck);

  return useMutation({
    mutationFn: saveProfile,
    onSuccess: (profile) => {
      queryClient.setQueryData(["profile"], profile);
      // Everything ranked for the old section or vibes is now wrong
      clearDeck();
      for (const key of ["deck", "feed", "browse"]) {
        queryClient.resetQueries({ queryKey: [key] });
      }
    },
  });
}
