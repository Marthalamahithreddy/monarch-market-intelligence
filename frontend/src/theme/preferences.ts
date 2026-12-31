/** What a person has chosen, kept in this browser. Nothing here touches the page: theme.ts does that. */
import { cleanClocks, type Clock, LOCAL } from "../lib/clock";
import { plainText } from "../lib/plain";
import { isHex } from "./color";
import { DEFAULT_LOOK, type Look } from "./engine";

const KEY = "mmi-preferences";
const OLD_THEME = "mmi-theme"; // before v1.3 only light or dark was saved
const MOST_THEMES = 8;

/** Every choice with a fixed list of answers. The first is the default. */
const CHOICES = {
  mode: ["system", "light", "dark"],
  surface: ["sky", "neutral", "paper", "accent"],
  rail: ["dark", "accent", "page"],
  data: ["classic", "green", "teal"],
  sidebar: ["full", "icons"],
  side: ["left", "right"],
  density: ["comfortable", "compact", "spacious"],
  size: ["normal", "small", "large", "larger"],
  corners: ["soft", "square", "round"],
  cards: ["shadow", "outline"],
  motion: ["system", "full", "subtle", "none"],
  contrast: ["system", "standard", "more"],
  spacing: ["normal", "relaxed"],
  letters: ["standard", "plain"],
  help: ["show", "hide"],
  keys: ["on", "off"],
  start: ["/", "/watchlist", "/portfolio"],
  range: ["1 year", "6 months", "5 years", "10 years", "All years"],
  clock: ["on", "off"],
  clockHours: ["system", "12-hour", "24-hour"],
  clockSeconds: ["show", "hide"],
  clockDate: ["full", "weekday", "none"],
} as const;
type Choices = { -readonly [K in keyof typeof CHOICES]: (typeof CHOICES)[K][number] };
export type Palette = Pick<Look, "accent" | "surface" | "rail">;
export type SavedTheme = Palette & { name: string };
export type Preferences = Choices & { accent: string | null; themes: SavedTheme[]; clocks: Clock[] };

const KEYS = Object.keys(CHOICES) as (keyof Choices)[];
export const DEFAULTS: Preferences = {
  ...(Object.fromEntries(KEYS.map((k) => [k, CHOICES[k][0]])) as Choices),
  accent: DEFAULT_LOOK.accent,
  themes: [],
  clocks: [LOCAL],
};

/** Keeps only answers the app knows, so an old or damaged copy can never break a page. */
export function clean(saved: unknown): Preferences {
  if (typeof saved !== "object" || saved === null) return DEFAULTS;
  const from = saved as Record<string, unknown>;
  const pick = (values: Record<string, unknown>, keys: (keyof Choices)[]) =>
    Object.fromEntries(
      keys.map((k) => [k, (CHOICES[k] as readonly unknown[]).includes(values[k]) ? values[k] : CHOICES[k][0]]),
    );
  const accent = (value: unknown) => (isHex(value) ? value.toLowerCase() : null);
  const themes = (Array.isArray(from.themes) ? from.themes : [])
    .filter((t) => typeof t?.name === "string" && t.name.trim())
    .slice(0, MOST_THEMES)
    .map((t) => ({ name: plainText(t.name).slice(0, 30), accent: accent(t.accent), ...pick(t, ["surface", "rail"]) }) as SavedTheme);
  return { ...(pick(from, KEYS) as Choices), accent: accent(from.accent), themes, clocks: cleanClocks(from.clocks) };
}

export function load(): Preferences {
  try {
    const saved = localStorage.getItem(KEY);
    if (saved) return clean(JSON.parse(saved));
    return clean({ mode: localStorage.getItem(OLD_THEME) });
  } catch {
    return DEFAULTS;
  }
}

/** False when the browser keeps nothing, so the choice only lasts until the page is closed. */
export function save(preferences: Preferences): boolean {
  try {
    localStorage.setItem(KEY, JSON.stringify(preferences));
    localStorage.removeItem(OLD_THEME);
    return true;
  } catch {
    return false;
  }
}

/** Another tab changed something. */
export function onOtherTab(tell: (preferences: Preferences) => void) {
  addEventListener("storage", (e) => {
    if (e.key === KEY) tell(load());
  });
}
/** What themes from a file would add. `have` marks those the user has under any name, and `kept` those without room. */
export function lookAtThemes(found: SavedTheme[], own: SavedTheme[]): (SavedTheme & { have: boolean; kept: boolean })[] {
  const taken = own.map((t) => t.name.toLowerCase());
  let room = MOST_THEMES - own.length;
  return clean({ themes: found }).themes.map((t) => {
    const have = own.some((o) => o.accent === t.accent && o.surface === t.surface && o.rail === t.rail);
    let name = t.name;
    for (let n = 2; !have && taken.includes(name.toLowerCase()); n++) name = `${t.name.slice(0, 25)} (${n})`;
    taken.push(name.toLowerCase());
    return { ...t, name, have, kept: !have && room-- <= 0 };
  });
}
export const roomForThemes = (p: Preferences) => p.themes.length < MOST_THEMES;
