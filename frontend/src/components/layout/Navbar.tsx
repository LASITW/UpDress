import { NavLink } from "react-router-dom";

const links = [
  { to: "/swipe", label: "Discover" },
  { to: "/browse", label: "Browse" },
  { to: "/for-you", label: "For You" },
  { to: "/brands", label: "Brands" },
  { to: "/saved", label: "Saved" },
];

export function Navbar() {
  return (
    <header className="fixed top-0 left-0 right-0 z-40 bg-zinc-950/80 backdrop-blur-md border-b border-zinc-800">
      <div className="max-w-5xl mx-auto px-4 h-14 flex items-center justify-between">
        <NavLink to="/" className="hidden sm:block text-lg font-bold text-white tracking-tight">
          UpDress
        </NavLink>
        <nav className="flex gap-1 overflow-x-auto no-scrollbar">
          {links.map(({ to, label }) => (
            <NavLink
              key={to}
              to={to}
              className={({ isActive }) =>
                `shrink-0 px-2 sm:px-3 py-1.5 rounded-lg text-sm transition-colors ${
                  isActive
                    ? "bg-zinc-800 text-white font-medium"
                    : "text-zinc-500 hover:text-zinc-300"
                }`
              }
            >
              {label}
            </NavLink>
          ))}
        </nav>
      </div>
    </header>
  );
}
