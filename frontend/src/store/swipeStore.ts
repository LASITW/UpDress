import { create } from "zustand";
import type { Outfit } from "../types";

interface SwipeStore {
  deck: Outfit[];
  currentIndex: number;
  seenIds: Set<string>;
  setDeck: (cards: Outfit[]) => void;
  appendCard: (card: Outfit) => void;
  advance: () => void;
  markSeen: (id: string) => void;
}

export const useSwipeStore = create<SwipeStore>((set) => ({
  deck: [],
  currentIndex: 0,
  seenIds: new Set(),

  setDeck: (cards) =>
    set({
      deck: cards,
      currentIndex: 0,
      seenIds: new Set(cards.map((c) => c.id)),
    }),

  appendCard: (card) =>
    set((state) => ({
      deck: [...state.deck, card],
      seenIds: new Set([...state.seenIds, card.id]),
    })),

  advance: () =>
    set((state) => ({ currentIndex: state.currentIndex + 1 })),

  markSeen: (id) =>
    set((state) => ({ seenIds: new Set([...state.seenIds, id]) })),
}));
