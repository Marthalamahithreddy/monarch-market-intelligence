/**
 * The only place where the app's colours are decided. It turns a person's choices into CSS variables.
 * It knows nothing about the page, so vite.config.ts can also use it to write the default colours into index.html.
 *
 * Two rules hold for every choice: text stays readable, and the accent never replaces the colours that mean data.
 */
import { contrast, fromLch, type Lch, readable, toLch } from "./color";

export type Mode = "light" | "dark";
export type Look = {
  /** null is the app's own ink. */
  accent: string | null;
  surface: "sky" | "neutral" | "paper" | "accent";
  rail: "dark" | "accent" | "page";
  data: "classic" | "green" | "teal";
  strong: boolean;
};
type Tokens = Record<string, string>;

export const DEFAULT_LOOK: Look = { accent: null, surface: "sky", rail: "dark", data: "classic", strong: false };
const VEIN = "#241a16";
const NIGHT = "#0e0a08";
const GOLD = "#f2c14e";
const WHITE = "#ffffff";

/** The app's own surfaces, tuned by hand. Other surfaces take their lightness from SHADES. */
const SKY: Record<Mode, Tokens> = {
  light: { sky: "#edf2f5", sheet: WHITE, band: "#e0e8ed", well: "#dce5eb", thumb: WHITE, rule: "#d0dae0", edge: "#7f909c" },
  dark: { sky: "#15212c", sheet: "#1e2d3a", band: "#22323f", well: "#0f1922", thumb: "#34495a", rule: "#30424f", edge: "#71889a" },
};
const SHADES: Record<Mode, Record<string, number>> = {
  light: { sky: 0.96, sheet: 0.995, band: 0.925, well: 0.912, thumb: 0.998, rule: 0.88, edge: 0.64 },
  dark: { sky: 0.24, sheet: 0.29, band: 0.31, well: 0.205, thumb: 0.395, rule: 0.37, edge: 0.61 },
};
const INK: Record<Mode, { ink: string; muted: string }> = {
  light: { ink: VEIN, muted: "#5c5653" },
  dark: { ink: "#eef3f6", muted: "#a3b0ba" },
};

/** Falling and rising. The map's cells are the same by day and night, apart from the grey for little change. */
export const DATA = {
  classic: {
    name: "Orange and blue",
    falls: "orange",
    rises: "blue",
    map: ["#c24a08", "#f0924f", "#fbd0b0", "#bcd9f8", "#6aabf1", "#1b64be"],
    light: { down: "#c94f0c", up: "#1b64be", "down-text": "#a8400a", "up-text": "#1757ac" },
    dark: { down: "#e8752e", up: "#5aa2ee", "down-text": "#f5a26b", "up-text": "#84b9f3" },
  },
  green: {
    name: "Red and green",
    falls: "red",
    rises: "green",
    map: ["#b3261e", "#ec7d74", "#f9c9c4", "#bfe3c6", "#62b87a", "#1e7a3c"],
    light: { down: "#c4342b", up: "#1e7a3c", "down-text": "#a3201a", "up-text": "#176333" },
    dark: { down: "#ee6b60", up: "#55b873", "down-text": "#ff9d94", "up-text": "#83d19a" },
  },
  teal: {
    name: "Magenta and teal",
    falls: "magenta",
    rises: "teal",
    map: ["#9c2a72", "#dd86bb", "#f4cfe5", "#bfe6e1", "#55b5aa", "#0f766e"],
    light: { down: "#a8327d", up: "#0f766e", "down-text": "#8f2468", "up-text": "#0b5d57" },
    dark: { down: "#dd77b4", up: "#45b3a7", "down-text": "#f0a3d0", "up-text": "#7ad1c7" },
  },
} as const;

/**
 * One colour for each company on Compare, in this order. Every pair was measured to stay apart, also for colour-blind
 * readers, and none looks like the orange and blue that mean a fall and a rise.
 */
const COMPANIES: Record<Mode, string[]> = {
  light: ["#2b2320", "#a47c13", "#51357f", "#006852", "#c36c94"],
  dark: ["#eef3f6", "#d6a20a", "#8c5ed8", "#2f856e", "#f99dc6"],
};

/** White or ink, whichever reads better. On a middling colour only pure black is dark enough. */
function best(fill: string): string {
  const choice = contrast(fill, WHITE) >= contrast(fill, VEIN) ? WHITE : VEIN;
  return contrast(fill, choice) >= 4.5 || contrast(fill, WHITE) >= 4.5 ? choice : "#000000";
}
const shift = (hex: string, by: number) => {
  const { l, c, h } = toLch(hex);
  return fromLch({ l: Math.min(1, Math.max(0, l + by)), c, h });
};

function surfaces({ surface, accent, strong }: Look, mode: Mode): Tokens {
  let out: Tokens;
  if (surface === "sky" || (surface === "accent" && !accent)) out = { ...SKY[mode] };
  else {
    const own = accent ? toLch(accent) : { c: 0, h: 0 };
    const tint: Record<string, Pick<Lch, "c" | "h">> = {
      neutral: { c: 0, h: 0 },
      paper: { c: mode === "light" ? 0.013 : 0.01, h: 80 },
      accent: { c: Math.min(own.c, mode === "light" ? 0.016 : 0.028), h: own.h },
    };
    out = Object.fromEntries(Object.entries(SHADES[mode]).map(([name, l]) => [name, fromLch({ l, ...tint[surface] })]));
  }
  const towards = mode === "light" ? "darker" : "lighter";
  out.edge = readable(out.edge, [out.sky, out.sheet], strong ? 4.5 : 3, towards);
  if (strong) out.rule = shift(out.rule, mode === "light" ? -0.18 : 0.16);
  return out;
}

function accents({ accent, strong }: Look, mode: Mode, base: Tokens, ink: string): Tokens {
  if (!accent) {
    return {
      accent: ink,
      "on-accent": mode === "light" ? WHITE : base.sky,
      "accent-hover": mode === "light" ? "#3f322c" : "#cfd9df",
      "accent-text": ink,
      "accent-line": base.edge,
      "accent-soft": base.band,
    };
  }
  const towards = mode === "light" ? "darker" : "lighter";
  const fill = readable(accent, [base.sky, base.sheet], strong ? 4.5 : 3, towards);
  const on = best(fill);
  const { c, h } = toLch(accent);
  return {
    accent: fill,
    "on-accent": on,
    "accent-hover": shift(fill, on === WHITE ? -0.06 : 0.06), // away from its text, so contrast only grows
    "accent-text": readable(accent, [base.sky, base.sheet, base.band, base.well], strong ? 7 : 4.5, towards),
    "accent-line": fill,
    "accent-soft": fromLch(mode === "light" ? { l: 0.915, c: Math.min(c, 0.045), h } : { l: 0.34, c: Math.min(c, 0.06), h }),
  };
}

function rails({ accent, rail }: Look, mode: Mode, base: Tokens, ink: Tokens): Tokens {
  if (rail === "page") {
    return {
      rail: base.band,
      "rail-soft": base.sheet,
      "on-rail": ink.ink,
      "on-rail-muted": ink.muted,
      "rail-active": accent ? base["accent"] : base.sheet,
      "on-rail-active": accent ? base["on-accent"] : ink.ink,
      "rail-focus": base["accent-text"],
    };
  }
  let out: Tokens = {
    rail: mode === "light" ? VEIN : NIGHT,
    "rail-soft": mode === "light" ? "#3a2d27" : "#2b211c",
    "on-rail": "#fbf7f4",
    "on-rail-muted": "#cfc4bd",
    "rail-focus": GOLD,
  };
  if (rail === "accent" && accent) {
    const { c, h } = toLch(accent);
    const chroma = Math.min(c, mode === "light" ? 0.1 : 0.055);
    const l = mode === "light" ? 0.33 : 0.2;
    out = {
      rail: fromLch({ l, c: chroma, h }),
      "rail-soft": fromLch({ l: l + 0.09, c: chroma, h }),
      "on-rail": fromLch({ l: 0.98, c: Math.min(c, 0.01), h }),
      "on-rail-muted": fromLch({ l: 0.87, c: Math.min(c, 0.03), h }),
      "rail-focus": GOLD,
    };
  }
  const active = accent && rail === "dark" ? readable(accent, [out.rail], 3, "lighter") : null;
  return { ...out, "rail-active": active ?? out["rail-soft"], "on-rail-active": active ? best(active) : out["on-rail"] };
}

/** Every colour the app uses, for one mode. The names match the CSS variables. */
export function tokens(look: Look, mode: Mode): Tokens {
  const light = mode === "light";
  const base = surfaces(look, mode);
  const all = [base.sky, base.sheet, base.band, base.well];
  const towards = light ? "darker" : "lighter";
  const ink = { ink: INK[mode].ink, muted: readable(INK[mode].muted, all, look.strong ? 7 : 4.5, towards) };
  const data = DATA[look.data];
  const [down3, down2, down1, up1, up2, up3] = data.map;
  const page = { ...base, ...ink, ...accents(look, mode, base, ink.ink) };
  const text = (color: string) => readable(color, all, look.strong ? 7 : 4.5, towards);
  return {
    ...page,
    ...rails(look, mode, page, ink),
    vein: light ? VEIN : NIGHT,
    "on-vein": "#fbf7f4",
    gold: GOLD,
    "on-gold": VEIN,
    up: data[mode].up,
    down: data[mode].down,
    "up-text": text(data[mode]["up-text"]),
    "down-text": text(data[mode]["down-text"]),
    "main-line": light ? "#2b2320" : "#eef3f6",
    second: light ? "#a87b00" : "#d3a02a",
    error: text(light ? "#a51d3a" : "#ff9bab"),
    mark: light ? "#fbe2a0" : "#6b5213",
    "mark-gone": light ? "#d9e0e5" : "#3a4c5a",
    down3,
    down2,
    down1,
    flat: light ? "#d0cdca" : "#ebe6e2", // on a pale page the cell has to be darker to be seen
    up1,
    up2,
    up3,
    ...Object.fromEntries(COMPANIES[mode].map((c, i) => [`co${i + 1}`, readable(c, [base.sky, base.sheet], 3, towards)])),
  };
}

const block = (selector: string, mode: Mode, values: Tokens) =>
  `${selector}{color-scheme:${mode};${Object.entries(values)
    .map(([name, value]) => `--${name}:${value}`)
    .join(";")}}`;

/** Both modes at once, so switching between them only changes one attribute. */
export function themeCss(look: Look): string {
  return block(":root", "light", tokens(look, "light")) + block(':root[data-theme="dark"]', "dark", tokens(look, "dark"));
}

/** What a person can check for themselves on the settings page. */
export function ratios(look: Look, mode: Mode): { name: string; ratio: number; needs: number }[] {
  const t = tokens(look, mode);
  return [
    { name: "Text on the page", ratio: contrast(t.ink, t.sky), needs: 4.5 },
    { name: "Quiet text on the page", ratio: contrast(t.muted, t.sky), needs: 4.5 },
    { name: "Text on a main button", ratio: contrast(t["on-accent"], t.accent), needs: 4.5 },
    { name: "Chosen page in the sidebar", ratio: contrast(t["on-rail-active"], t["rail-active"]), needs: 4.5 },
    { name: "A rise", ratio: contrast(t["up-text"], t.sky), needs: 4.5 },
    { name: "A fall", ratio: contrast(t["down-text"], t.sky), needs: 4.5 },
  ];
}
