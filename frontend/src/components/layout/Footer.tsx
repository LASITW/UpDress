import { Link, useLocation } from "react-router-dom";

export function Footer() {
  const { pathname } = useLocation();
  if (pathname === "/swipe") return null; // the deck fills the screen
  return (
    <footer className="max-w-5xl mx-auto px-4 py-8 text-xs text-zinc-500 border-t border-zinc-800">
      Photos and names belong to the brands shown, and every item links to its shop. UpDress isn&apos;t affiliated
      with them.{" "}
      <Link to="/report" className="text-zinc-300 underline hover:text-white">
        Ask us to remove something
      </Link>
    </footer>
  );
}
