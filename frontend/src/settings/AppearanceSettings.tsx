import { type CSSProperties, useState } from "react";
import { DEFAULT_LOOK, type Mode, tokens } from "../theme/engine";
import { type Palette, roomForThemes, type SavedTheme } from "../theme/preferences";
import { lookOf, update, useTheme } from "../theme/theme";
import { ColorWheel } from "./ColorWheel";
import { Choose, Setting } from "./Setting";

const PRESETS: SavedTheme[] = [
  { name: "Monarch", accent: null, surface: "sky", rail: "dark" },
  { name: "Milkweed", accent: "#4f7d3a", surface: "paper", rail: "dark" },
  { name: "Goldenrod", accent: "#b7791f", surface: "paper", rail: "dark" },
  { name: "Lagoon", accent: "#0f8b8d", surface: "accent", rail: "accent" },
  { name: "Dusk", accent: "#6a5acd", surface: "accent", rail: "accent" },
  { name: "Aster", accent: "#b83280", surface: "accent", rail: "page" },
  { name: "Graphite", accent: "#4a5568", surface: "neutral", rail: "page" },
];
const INK = "#241a16"; // where the wheel starts when the accent is the app's own

const variables = (values: Record<string, string>) =>
  Object.fromEntries(Object.entries(values).map(([name, value]) => [`--${name}`, value])) as CSSProperties;
const same = (a: Palette, b: Palette) => a.accent === b.accent && a.surface === b.surface && a.rail === b.rail;

/** A small piece of the app in one mode, whichever mode the page is in. */
function Sample({ mode }: { mode: Mode }) {
  const { look } = useTheme();
  return (
    <div className="sample" style={variables(tokens(look, mode))} aria-hidden="true">
      <i />
      <span>
        {mode === "light" ? "Light mode" : "Dark mode"}
        <b>Button</b>
        <u>A link</u>
      </span>
    </div>
  );
}

function ThemeButton({ theme, onRemove }: { theme: SavedTheme; onRemove?: () => void }) {
  const { mode, preferences } = useTheme();
  const { accent, surface, rail, name } = theme;
  const colours = tokens({ ...DEFAULT_LOOK, accent, surface, rail }, mode);
  return (
    <li>
      <button type="button" aria-pressed={same(theme, preferences)} onClick={() => update({ accent, surface, rail })}>
        <span className="swatch" aria-hidden="true">
          <i style={{ background: colours.rail }} />
          <i style={{ background: colours.sky }} />
          <i style={{ background: colours.accent }} />
        </span>
        {name}
      </button>
      {onRemove && (
        <button type="button" className="link quiet remove" aria-label={`Remove ${name}`} onClick={onRemove}>
          Remove
        </button>
      )}
    </li>
  );
}

function SaveTheme() {
  const { preferences } = useTheme();
  const [name, setName] = useState("");
  const { accent, surface, rail, themes } = preferences;
  if (!roomForThemes(preferences)) return <p className="fine">You have 8 themes of your own. Remove one to save another.</p>;
  return (
    <form
      className="results"
      onSubmit={(e) => {
        e.preventDefault();
        const mine = { name: name.trim(), accent, surface, rail };
        update({ themes: [...themes.filter((t) => t.name !== mine.name), mine] });
        setName("");
      }}
    >
      <input
        type="text"
        aria-label="Name for the current colours"
        placeholder="Name these colours"
        maxLength={30}
        value={name}
        onChange={(e) => setName(e.target.value)}
      />
      <button type="submit" disabled={!name.trim()}>
        Save theme
      </button>
    </form>
  );
}

export function AppearanceSettings() {
  const { preferences } = useTheme();
  const { accent, surface, rail, themes } = preferences;
  const adjusted = (["light", "dark"] as const).filter((m) => accent && tokens(lookOf(preferences), m).accent !== accent);
  const original = accent === null && surface === "sky" && rail === "dark";
  return (
    <section>
      <h2 data-part="Appearance">Appearance</h2>
      <Choose of="mode" title="Light or dark" options={{ system: "Follow my computer", light: "Light", dark: "Dark" }} />
      <Setting title="Themes" hint="Pick one, then change anything below." wide>
        <ul className="themes">
          {PRESETS.map((t) => (
            <ThemeButton key={t.name} theme={t} />
          ))}
          {themes.map((t) => (
            <ThemeButton key={`own ${t.name}`} theme={t} onRemove={() => update({ themes: themes.filter((o) => o !== t) })} />
          ))}
        </ul>
        <SaveTheme />
      </Setting>
      <Setting
        title="Accent colour"
        hint="Used for buttons, links, tabs and the chosen page. Prices keep their own colours, so a rise or a fall is never mistaken for decoration."
        wide
      >
        <div className="picker-row">
          <ColorWheel value={accent ?? INK} onChange={(next) => update({ accent: next })} />
        </div>
        <div className="samples">
          <Sample mode="light" />
          <Sample mode="dark" />
        </div>
        <p className="fine" aria-live="polite">
          {adjusted.length
            ? `Made ${adjusted.map((m) => (m === "light" ? "darker in light mode" : "lighter in dark mode")).join(" and ")}, so that it stands out from the page. Yours is kept as ${accent}.`
            : "Shades for text, borders and buttons are worked out from it, for light and dark."}
        </p>
      </Setting>
      <Choose
        of="surface"
        title="Background"
        hint={accent ? undefined : "The accent tint needs an accent colour first."}
        options={{ sky: "Sky", neutral: "Grey", paper: "Paper", accent: "Accent tint" }}
      />
      <Choose
        of="rail"
        title="Sidebar colour"
        options={{ dark: "Dark", accent: "Accent", page: "Like the page" }}
      />
      <Setting title="Start again" hint="Goes back to MMI's own colours. Your saved themes stay.">
        <button
          type="button"
          disabled={original}
          onClick={() => update({ accent: null, surface: "sky", rail: "dark" })}
        >
          Reset colours
        </button>
      </Setting>
    </section>
  );
}
