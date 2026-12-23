/**
 * The theme as it is now. It lives outside React, so it is on the page before the first component draws, and
 * any component can read it without a wrapper around the app.
 */
import { useSyncExternalStore } from "react";
import { flushSync } from "react-dom";
import { type Look, type Mode, themeCss } from "./engine";
import { DEFAULTS, load, onOtherTab, type Preferences, save } from "./preferences";

const BOOT = "mmi-boot"; // the finished result. index.html puts it on the page before the first paint
const root = document.documentElement;
const listeners = new Set<() => void>();
const asks = {
  dark: matchMedia("(prefers-color-scheme: dark)"),
  contrast: matchMedia("(prefers-contrast: more)"),
  calm: matchMedia("(prefers-reduced-motion: reduce)"),
};

type State = {
  preferences: Preferences;
  look: Look;
  mode: Mode;
  /** Changes whenever something drawn by script, such as a chart, has to be drawn again. */
  version: string;
  /** False when this browser does not keep anything. */
  kept: boolean;
};

const systemMode = (): Mode => (asks.dark.matches ? "dark" : "light");

export function lookOf(p: Preferences): Look {
  const strong = p.contrast === "more" || (p.contrast === "system" && asks.contrast.matches);
  return { accent: p.accent, surface: p.surface, rail: p.rail, data: p.data, strong };
}

function show(preferences: Preferences, kept = true): State {
  const look = lookOf(preferences);
  const mode = preferences.mode === "system" ? systemMode() : preferences.mode;
  const css = themeCss(look);
  const { sidebar, side, density, size, corners, cards, spacing, letters, rail } = preferences;
  const motion = preferences.motion === "system" ? (asks.calm.matches ? "none" : "full") : preferences.motion;
  const attributes = { sidebar, side, density, size, corners, cards, spacing, letters, rail, motion };
  Object.assign(root.dataset, attributes, { theme: mode });
  const style = document.getElementById("look")!;
  if (style.textContent !== css) style.textContent = css;
  try {
    localStorage.setItem(BOOT, JSON.stringify({ mode: preferences.mode, motion: preferences.motion, attributes, css }));
  } catch {
    // The next visit then starts with the default look for a moment.
  }
  return { preferences, look, mode, version: `${mode} ${size} ${letters} ${css}`, kept };
}

let state = show(load());

function set(preferences: Preferences, kept = true) {
  state = show(preferences, kept);
  for (const tell of listeners) tell();
}
for (const ask of Object.values(asks)) ask.addEventListener("change", () => set(state.preferences, state.kept));
onOtherTab((preferences) => set(preferences));

const subscribe = (tell: () => void) => {
  listeners.add(tell);
  return () => listeners.delete(tell);
};
export function useTheme(): State {
  return useSyncExternalStore(subscribe, () => state);
}

/** Changes some preferences. The whole app follows at once. */
export function update(change: Partial<Preferences>) {
  const next = { ...state.preferences, ...change };
  set(next, save(next));
}
export function resetAll() {
  update({ ...DEFAULTS, themes: state.preferences.themes });
}

/** Whether to avoid movement that nobody asked for. */
export const calm = () => root.dataset.motion !== "full";

/** Switches between light and dark. The new one spreads out from the button that was pressed. */
export function switchMode(button: HTMLElement) {
  const next: Mode = state.mode === "dark" ? "light" : "dark";
  // Choosing what the computer already uses means following the computer again.
  const change = () => update({ mode: next === systemMode() ? "system" : next });
  if (!document.startViewTransition || calm()) return change();
  const { left, top, width, height } = button.getBoundingClientRect();
  const [x, y] = [left + width / 2, top + height / 2];
  const reach = Math.hypot(Math.max(x, innerWidth - x), Math.max(y, innerHeight - y));
  document
    .startViewTransition(() => flushSync(change))
    .ready.then(() =>
      root.animate(
        { clipPath: [`circle(0 at ${x}px ${y}px)`, `circle(${reach}px at ${x}px ${y}px)`] },
        { duration: 450, easing: "cubic-bezier(0.4, 0, 0.2, 1)", pseudoElement: "::view-transition-new(root)" },
      ),
    )
    .catch(() => {}); // a second press skips the first animation
}
