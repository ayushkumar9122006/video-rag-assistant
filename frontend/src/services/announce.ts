import { useEffect, useRef } from "react";

export const ANNOUNCER_ID = "announcer";

/** Tells screen reader users about a change they would otherwise have to find. */
export function announce(text: string): void {
  const region = document.getElementById(ANNOUNCER_ID);
  if (!region) return;
  // Emptying it first makes a repeated message count as a change.
  region.textContent = "";
  setTimeout(() => {
    region.textContent = text;
  }, 50);
}

/** Announces `message` when `busy` turns from true to false. */
export function useAnnounceDone(busy: boolean, message: string): void {
  const before = useRef(busy);
  useEffect(() => {
    if (before.current && !busy) announce(message);
    before.current = busy;
  }, [busy, message]);
}

/** Announces how many items a filter leaves, once typing pauses. */
export function useAnnounceCount(filter: string, count: number): void {
  useEffect(() => {
    if (!filter.trim()) return;
    const timer = setTimeout(() => announce(`${count} ${count === 1 ? "match" : "matches"}`), 700);
    return () => clearTimeout(timer);
  }, [filter, count]);
}
