import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { addBookmark, getBookmarks, removeBookmark } from "../lib/api";
import type { Listing } from "../types";

export function useBookmarks() {
  const queryClient = useQueryClient();
  const { data = [] } = useQuery({
    queryKey: ["bookmarks"],
    queryFn: getBookmarks,
    staleTime: 30_000,
  });
  const savedIds = new Set(data.map((l) => l.id));

  const { mutate: toggle } = useMutation({
    mutationFn: ({ listing, saved }: { listing: Listing; saved: boolean }) =>
      saved ? removeBookmark(listing.id) : addBookmark(listing.id),
    onMutate: ({ listing, saved }) => {
      const before = queryClient.getQueryData<Listing[]>(["bookmarks"]);
      queryClient.setQueryData<Listing[]>(["bookmarks"], (old = []) =>
        saved ? old.filter((l) => l.id !== listing.id) : [listing, ...old]
      );
      return { before };
    },
    onError: (_e, _v, context) => {
      queryClient.setQueryData(["bookmarks"], context?.before);
    },
    onSuccess: () => {
      // Saves shape For You; refresh it next time it opens rather than
      // reshuffling the grid under the cursor
      queryClient.invalidateQueries({ queryKey: ["feed"], refetchType: "none" });
    },
  });

  return {
    isSaved: (id: string) => savedIds.has(id),
    toggleSaved: (listing: Listing) => toggle({ listing, saved: savedIds.has(listing.id) }),
  };
}
