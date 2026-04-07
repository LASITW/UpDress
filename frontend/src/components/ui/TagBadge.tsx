interface TagBadgeProps {
  label: string;
  variant?: "aesthetic" | "type" | "color" | "tier" | "default";
}

const variantClasses: Record<string, string> = {
  aesthetic: "bg-violet-900/60 text-violet-200 border-violet-700/50",
  type:      "bg-zinc-800 text-zinc-300 border-zinc-700",
  color:     "bg-zinc-800 text-zinc-300 border-zinc-700",
  tier:      "bg-amber-900/50 text-amber-200 border-amber-700/50",
  default:   "bg-zinc-800 text-zinc-400 border-zinc-700",
};

export function TagBadge({ label, variant = "default" }: TagBadgeProps) {
  return (
    <span
      className={`inline-flex items-center px-2 py-0.5 rounded-full text-xs font-medium border ${variantClasses[variant]}`}
    >
      {label}
    </span>
  );
}
