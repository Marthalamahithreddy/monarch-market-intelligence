import { SITE } from "./api";

type Place = { key: string; to: string; name: string };
/** Pressed after G. A letter alone would do things by accident, and gets in the way of people who dictate. */
const APP: Place[] = [
  { key: "m", to: "/", name: "Market" },
  { key: "w", to: "/watchlist", name: "Watchlist" },
  { key: "p", to: "/portfolio", name: "Portfolio" },
  { key: "c", to: "/compare", name: "Compare" },
  { key: "t", to: "/practice", name: "Practice" },
  { key: "a", to: "/alerts", name: "Alerts" },
  { key: "h", to: "/changes", name: "What changed" },
  { key: "g", to: "/guide", name: "Guide" },
  { key: "s", to: "/settings", name: "Settings" },
];
export const GO = SITE ? APP.filter((p) => !["w", "p", "t", "a"].includes(p.key)) : APP;

/** Whether this key press belongs to something else: a box to type in, or a shortcut of the browser. */
export function isTaken(e: KeyboardEvent): boolean {
  const at = e.target as HTMLElement;
  return e.defaultPrevented || e.metaKey || e.ctrlKey || e.altKey || !!at.closest?.("input, select, textarea, [contenteditable]");
}

const asking = new Set<() => void>();
/** Opens the list of shortcuts, from anywhere. */
export const showKeys = () => asking.forEach((open) => open());
export function onShowKeys(open: () => void) {
  asking.add(open);
  return () => void asking.delete(open);
}
