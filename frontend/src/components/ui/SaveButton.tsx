interface SaveButtonProps {
  saved: boolean;
  onClick: () => void;
}

export function SaveButton({ saved, onClick }: SaveButtonProps) {
  return (
    <button
      onClick={(e) => {
        e.preventDefault(); // tiles are links
        onClick();
      }}
      aria-label={saved ? "Remove from saved" : "Save"}
      aria-pressed={saved}
      className="absolute top-2 right-2 z-10 bg-black/50 hover:bg-black/70 backdrop-blur-sm rounded-full p-2 transition-colors"
    >
      <svg
        className={`w-5 h-5 ${saved ? "text-violet-400" : "text-white"}`}
        fill={saved ? "currentColor" : "none"}
        viewBox="0 0 24 24"
        stroke="currentColor"
      >
        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M5 5a2 2 0 012-2h10a2 2 0 012 2v16l-7-3.5L5 21V5z" />
      </svg>
    </button>
  );
}
