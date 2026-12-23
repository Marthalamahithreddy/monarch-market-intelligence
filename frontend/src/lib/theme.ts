import { useSyncExternalStore } from "react";
import { flushSync } from "react-dom";

export type Theme = "light" | "dark";
const KEY = "mmi-theme"; // index.html reads this too, so that the first paint is already right
const system = matchMedia("(prefers-color-scheme: dark)");
const listeners = new Set<() => void>();
const root = document.documentElement;

const systemTheme = (): Theme => (system.matches ? "dark" : "light");
const current = (): Theme => (root.dataset.theme === "dark" ? "dark" : "light");
function apply(theme: Theme) {
  root.dataset.theme = theme;
  for (const tell of listeners) tell();
}
function chosen(): string | null {
  try {
    return localStorage.getItem(KEY);
  } catch {
    return null;
  }
}
system.addEventListener("change", () => {
  if (!chosen()) apply(systemTheme());
});

export function useTheme(): Theme {
  return useSyncExternalStore((tell) => {
    listeners.add(tell);
    return () => listeners.delete(tell);
  }, current);
}

/** Switches the theme. The new one spreads out from the button that was pressed. */
export function switchTheme(button: HTMLElement) {
  const next: Theme = current() === "dark" ? "light" : "dark";
  try {
    // Choosing what the computer already uses means following the computer again.
    if (next === systemTheme()) localStorage.removeItem(KEY);
    else localStorage.setItem(KEY, next);
  } catch {
    // Without storage the choice lasts until the page is closed.
  }
  if (!document.startViewTransition || matchMedia("(prefers-reduced-motion: reduce)").matches) return apply(next);
  const { left, top, width, height } = button.getBoundingClientRect();
  const [x, y] = [left + width / 2, top + height / 2];
  const reach = Math.hypot(Math.max(x, innerWidth - x), Math.max(y, innerHeight - y));
  document
    .startViewTransition(() => flushSync(() => apply(next)))
    .ready.then(() =>
      root.animate(
        { clipPath: [`circle(0 at ${x}px ${y}px)`, `circle(${reach}px at ${x}px ${y}px)`] },
        { duration: 450, easing: "cubic-bezier(0.4, 0, 0.2, 1)", pseudoElement: "::view-transition-new(root)" },
      ),
    )
    .catch(() => {}); // a second press skips the first animation
}
