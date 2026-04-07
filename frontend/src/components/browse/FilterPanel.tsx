interface FilterPanelProps {
  filters: Record<string, string>;
  onChange: (key: string, value: string) => void;
  onClear: () => void;
}

const AESTHETICS = [
  "streetwear", "minimalist", "preppy", "old-money", "gorpcore",
  "techwear", "y2k", "vintage", "workwear", "cottagecore",
  "dark-academia", "avant-garde", "sport", "luxury-casual",
];

const TYPES = [
  "t-shirt", "hoodie", "jacket", "coat", "shirt", "sweater",
  "jeans", "trousers", "shorts", "sneakers", "boots", "hat", "bag",
];

const BRAND_TIERS = ["luxury", "designer", "streetwear", "contemporary", "sportswear", "fast-fashion"];
const CONDITIONS = ["new", "like_new", "good", "fair"];

interface FilterSelectProps {
  label: string;
  options: string[];
  value: string;
  onChange: (v: string) => void;
}

function FilterSelect({ label, options, value, onChange }: FilterSelectProps) {
  return (
    <div>
      <p className="text-xs text-zinc-500 uppercase tracking-wider mb-2">{label}</p>
      <div className="flex flex-wrap gap-1.5">
        {options.map((opt) => (
          <button
            key={opt}
            onClick={() => onChange(value === opt ? "" : opt)}
            className={`px-3 py-1 rounded-full text-xs border transition-colors ${
              value === opt
                ? "bg-violet-700 border-violet-600 text-white"
                : "bg-zinc-800 border-zinc-700 text-zinc-400 hover:border-zinc-500"
            }`}
          >
            {opt}
          </button>
        ))}
      </div>
    </div>
  );
}

export function FilterPanel({ filters, onChange, onClear }: FilterPanelProps) {
  const hasFilters = Object.values(filters).some(Boolean);

  return (
    <aside className="w-64 flex-shrink-0 space-y-6">
      <div className="flex items-center justify-between">
        <h2 className="font-semibold text-white">Filters</h2>
        {hasFilters && (
          <button onClick={onClear} className="text-xs text-violet-400 hover:text-violet-300">
            Clear all
          </button>
        )}
      </div>

      <FilterSelect
        label="Aesthetic"
        options={AESTHETICS}
        value={filters.aesthetic ?? ""}
        onChange={(v) => onChange("aesthetic", v)}
      />
      <FilterSelect
        label="Type"
        options={TYPES}
        value={filters.type ?? ""}
        onChange={(v) => onChange("type", v)}
      />
      <FilterSelect
        label="Brand Tier"
        options={BRAND_TIERS}
        value={filters.brand_tier ?? ""}
        onChange={(v) => onChange("brand_tier", v)}
      />
      <FilterSelect
        label="Condition"
        options={CONDITIONS}
        value={filters.condition ?? ""}
        onChange={(v) => onChange("condition", v)}
      />

      {/* Price range */}
      <div>
        <p className="text-xs text-zinc-500 uppercase tracking-wider mb-2">Price</p>
        <div className="flex gap-2">
          <input
            type="number"
            placeholder="Min"
            value={filters.price_min ?? ""}
            onChange={(e) => onChange("price_min", e.target.value)}
            className="w-full bg-zinc-800 border border-zinc-700 rounded-lg px-3 py-1.5 text-sm text-white placeholder-zinc-600 focus:outline-none focus:border-violet-500"
          />
          <input
            type="number"
            placeholder="Max"
            value={filters.price_max ?? ""}
            onChange={(e) => onChange("price_max", e.target.value)}
            className="w-full bg-zinc-800 border border-zinc-700 rounded-lg px-3 py-1.5 text-sm text-white placeholder-zinc-600 focus:outline-none focus:border-violet-500"
          />
        </div>
      </div>
    </aside>
  );
}
