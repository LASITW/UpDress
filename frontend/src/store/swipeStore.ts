import { create } from "zustand";
import type { Outfit } from "../types";

interface SwipeStore {
  deck: Outfit[];
  currentIndex: number;
  addCards: (cards: Outfit[]) => void;
  advance: () => void;
  clearDeck: () => void;
}

export const useSwipeStore = create<SwipeStore>((set) => ({
  deck: [],
  currentIndex: 0,

  // New cards join the back of the deck, so the one on screen never changes
  addCards: (cards) =>
    set((state) => {
      const known = new Set(state.deck.map((c) => c.id));
      const fresh = cards.filter((c) => !known.has(c.id));
      return fresh.length ? { deck: [...state.deck, ...fresh] } : state;
    }),

  advance: () => set((state) => ({ currentIndex: state.currentIndex + 1 })),

  clearDeck: () => set({ deck: [], currentIndex: 0 }),
}));
