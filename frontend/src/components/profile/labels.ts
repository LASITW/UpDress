import type { ShopFor } from "../../types";

export const SECTIONS: { value: ShopFor; label: string }[] = [
  { value: "men", label: "Men" },
  { value: "women", label: "Women" },
  { value: "all", label: "Everything" },
];

const SPECIAL: Record<string, string> = { y2k: "Y2K", "avant-garde": "Avant-garde" };

export function vibeLabel(name: string): string {
  return SPECIAL[name] ?? name.replace(/-/g, " ").replace(/^\w/, (c) => c.toUpperCase());
}
