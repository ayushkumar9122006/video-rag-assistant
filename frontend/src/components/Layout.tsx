import { useEffect, useRef } from "react";
import { NavLink, Outlet, useLocation } from "react-router";
import { ANNOUNCER_ID } from "../services/announce";

export interface NavItem {
  to: string;
  label: string;
}

export function Layout({ items }: { items: NavItem[] }) {
  const { pathname } = useLocation();
  // A new chat gets its own address without being a new page.
  const page = pathname.startsWith("/chat") ? "/chat" : pathname;
  const main = useRef<HTMLElement>(null);
  const shown = useRef(page);
  useEffect(() => {
    if (shown.current !== page) main.current?.focus();
    shown.current = page;
  }, [page]);
  return (
    <div className="min-h-dvh lg:flex">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:z-10 focus:bg-card focus:p-3">
        Skip to content
      </a>
      <nav
        aria-label="Main"
        className="border-b border-line bg-card lg:sticky lg:top-0 lg:h-dvh lg:w-56 lg:shrink-0 lg:border-r lg:border-b-0"
      >
        <NavLink to="/" className="flex items-center gap-2 px-4 pt-4 pb-2 font-semibold lg:px-5 lg:pt-6 lg:pb-5">
          <img src="/favicon.svg" alt="" className="size-6" />
          YouTube Intelligence
        </NavLink>
        <ul className="flex gap-1 overflow-x-auto px-3 pb-3 lg:flex-col">
          {items.map((item) => (
            <li key={item.to}>
              <NavLink
                to={item.to}
                end={item.to === "/"}
                className={({ isActive }) =>
                  `block whitespace-nowrap rounded-lg px-3 py-2 text-sm ${
                    isActive ? "bg-sunk font-medium" : "text-muted hover:bg-sunk hover:text-ink"
                  }`
                }
              >
                {item.label}
              </NavLink>
            </li>
          ))}
        </ul>
      </nav>
      <main ref={main} id="main" tabIndex={-1} className="min-w-0 outline-none flex-1 px-4 py-6 sm:px-6 lg:px-10 lg:py-9">
        <div className="mx-auto max-w-6xl">
          <Outlet />
        </div>
      </main>
      <div id={ANNOUNCER_ID} aria-live="polite" className="sr-only" />
    </div>
  );
}
