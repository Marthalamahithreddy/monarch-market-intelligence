import { useRef, useState } from "react";
import { Failed } from "../components/Bits";
import { Help } from "../components/Help";
import { inWords as rulesInWords, type Matters } from "../components/ReportAlerts";
import { type Filters, request } from "../lib/api";
import { orderWords } from "../lib/arrange";
import { inWords } from "../lib/filters";
import { useWatchlist } from "../lib/watch";
import { lookAtThemes, type SavedTheme } from "../theme/preferences";
import { update, useTheme } from "../theme/theme";
import { Setting } from "./Setting";

type Named = { name: string; have?: boolean };
type Page = { sections: string[]; away: string[] };
/** `have` and `kept` are only there after MMI has looked at a file. */
type SetUp = {
  screens: (Named & { filters: Filters })[];
  groups: (Named & { symbols: string[] })[];
  rivals: (Named & { symbols: string[] })[];
  /** Kept in the browser, so MMI only checks them. */
  themes: (SavedTheme & { have?: boolean; kept?: boolean })[];
  rules: (Matters & { have?: boolean; kept?: boolean }) | null;
  page: (Page & { have?: boolean; kept?: boolean }) | null;
};
type Added = { screens: number; groups: number; rivals: number; stocks: number; rules: boolean; page: boolean; missing: string[] };
type Row = { id: string; title: string; text: string; have?: boolean; kept?: boolean };

const FORMAT = 1; // as in sharing.py
const FILE = "mmi-setup.json";
const count = (n: number, one: string) => (n ? `${n} ${one}${n === 1 ? "" : "s"}` : null);

const SIDEBAR = { dark: "dark", accent: "accent", page: "light" };

const rowsOf = (s: SetUp): Row[] => [
  ...s.screens.map((x, i) => ({ id: `screen ${i}`, title: `Saved screen: ${x.name}`, text: inWords(x.filters), have: x.have })),
  ...s.groups.map((x, i) => ({ id: `group ${i}`, title: `Watchlist group: ${x.name}`, text: x.symbols.join(", "), have: x.have })),
  ...s.rivals.map((x, i) => ({ id: `rivals ${i}`, title: `To compare: ${x.name}`, text: x.symbols.join(", "), have: x.have })),
  ...s.themes.map((x, i) => ({
    id: `theme ${i}`,
    title: `Theme: ${x.name}`,
    text: x.kept ? "There is no room, because you have 8 themes of your own." : `${x.accent ?? "MMI's own accent"}, ${x.surface === "accent" ? "tinted" : x.surface} background, ${SIDEBAR[x.rail]} sidebar`,
    have: x.have,
    kept: x.kept,
  })),
  ...(s.rules ? [{ ...s.rules, id: "rules", title: "What matters in a new report", text: rulesInWords(s.rules) }] : []),
  ...(s.page ? [{ ...s.page, id: "page", title: "Order of a company's page", text: orderWords(s.page) }] : []),
];

/** The file with only what is ticked. */
const chosen = (s: SetUp, off: string[]) =>
  JSON.stringify(
    {
      mmi_setup: FORMAT,
      screens: s.screens.filter((_, i) => !off.includes(`screen ${i}`)).map(({ name, filters }) => ({ name, filters })),
      groups: s.groups.filter((_, i) => !off.includes(`group ${i}`)).map(({ name, symbols }) => ({ name, symbols })),
      rivals: s.rivals.filter((_, i) => !off.includes(`rivals ${i}`)).map(({ name, symbols }) => ({ name, symbols })),
      themes: s.themes.filter((_, i) => !off.includes(`theme ${i}`)).map(({ name, accent, surface, rail }) => ({ name, accent, surface, rail })),
      rules: s.rules && !off.includes("rules") ? s.rules : null,
      page: s.page && !off.includes("page") ? s.page : null,
    },
    (key, value) => (key === "have" || key === "kept" ? undefined : value),
    2,
  );

/** Everything in a set-up, to be read before it is saved or added. */
function Choose({ rows, off, setOff }: { rows: Row[]; off: string[]; setOff: (off: string[]) => void }) {
  return (
    <div className="tick-list">
      {rows.map((r) => {
        const fixed = r.have || r.kept;
        return (
          <label key={r.id}>
            <input
              type="checkbox"
              checked={!fixed && !off.includes(r.id)}
              disabled={fixed}
              onChange={(e) => setOff(e.target.checked ? off.filter((id) => id !== r.id) : [...off, r.id])}
            />
            <span>
              {r.title}
              {r.have && " (you have this)"}
              {r.kept && !r.id.startsWith("theme") && " (yours stays as it is)"}
              <br />
              <span className="fine">{r.text}</span>
            </span>
          </label>
        );
      })}
    </div>
  );
}

/** One file with how MMI is set up, for a friend. Never anything about money. */
export function SharingSettings() {
  const [open, setOpen] = useState<{ from: "mine" | "file"; setup: SetUp } | null>(null);
  const [off, setOff] = useState<string[]>([]);
  const [problem, setProblem] = useState<string | null>(null);
  const [done, setDone] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const picker = useRef<HTMLInputElement>(null);
  const { reload } = useWatchlist();
  const { themes } = useTheme().preferences;
  async function run(work: () => Promise<string | null>) {
    setBusy(true);
    setProblem(null);
    setDone(null);
    try {
      setDone(await work());
    } catch (e) {
      setProblem((e as Error).message);
    }
    setBusy(false);
  }
  const show = (from: "mine" | "file", ask: () => Promise<SetUp>) =>
    run(async () => {
      setOpen(null);
      const asked = await ask();
      const setup = { ...asked, themes: from === "mine" ? themes : lookAtThemes(asked.themes, themes) };
      if (!rowsOf(setup).length)
        return from === "mine"
          ? "There is nothing to share yet. Save a screen, a theme or companies to compare, make a watchlist group, or arrange a company's page first."
          : "There is nothing in that file.";
      setOff([]);
      setOpen({ from, setup });
      return null;
    });
  function save(setup: SetUp) {
    const link = document.createElement("a");
    link.href = URL.createObjectURL(new Blob([`${chosen(setup, off)}\n`], { type: "application/json" }));
    link.download = FILE;
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 1000);
    setOpen(null);
    setDone(`Saved to your downloads as ${FILE}. You can send it to anyone.`);
  }
  const add = (setup: SetUp) =>
    run(async () => {
      const looks = setup.themes.filter((t, i) => !t.have && !t.kept && !off.includes(`theme ${i}`));
      const a = await request<Added>("/setup?save=true", { method: "PUT", body: chosen(setup, off) });
      if (looks.length) update({ themes: [...themes, ...looks.map(({ name, accent, surface, rail }) => ({ name, accent, surface, rail }))] });
      setOpen(null);
      reload();
      const parts = [
        count(a.screens, "saved screen"),
        count(a.groups, "watchlist group"),
        a.rivals && `${a.rivals} ${a.rivals === 1 ? "group" : "groups"} of companies to compare`,
        count(looks.length, "theme"),
        a.rules && "what matters in a new report",
        a.page && "the order of a company's page",
      ].filter((p) => typeof p === "string");
      return [
        parts.length ? `Added: ${new Intl.ListFormat("en-US").format(parts)}.` : "Nothing was added.",
        a.stocks && `Your watchlist has ${count(a.stocks, "new stock")}.`,
        a.missing.length && `Left out, because no price was found: ${a.missing.join(", ")}.`,
        looks.length && "You find a new theme under Appearance.",
        a.rules && "To get messages about new reports, turn them on under Alerts.",
      ]
        .filter(Boolean)
        .join(" ");
    });
  const rows = open ? rowsOf(open.setup) : [];
  const none = rows.every((r) => r.have || r.kept || off.includes(r.id));
  return (
    <section>
      <h2 data-part="Share your set-up">
        Share your set-up <Help id="sharing" />
      </h2>
      <Setting
        title="Save yours as a file"
        hint="Your saved screens, watchlist groups, companies to compare, themes, what matters to you in a new report, and the order of a company's page. Never trades, amounts, goals, notes or keys."
      >
        <button type="button" onClick={() => show("mine", () => request<SetUp>("/setup"))} disabled={busy}>
          Choose what goes in
        </button>
      </Setting>
      <Setting title="Add one from a file" hint="You see what is in it first. It only adds, and replaces nothing of yours.">
        <button type="button" onClick={() => picker.current?.click()} disabled={busy}>
          Choose a file
        </button>
        <input
          ref={picker}
          type="file"
          accept=".json"
          aria-label="Set-up file"
          hidden
          onChange={(e) => {
            const file = e.target.files?.[0];
            if (file) show("file", () => request<SetUp>("/setup", { method: "PUT", body: file }));
            e.target.value = "";
          }}
        />
      </Setting>
      {open && (
        <div className="set-up" role="group" aria-label={open.from === "mine" ? "What goes into the file" : "What is in the file"}>
          <p className="prose">
            {open.from === "mine"
              ? "Untick what you want to keep to yourself. A group can show which stocks you own."
              : "Untick what you do not want."}
          </p>
          <Choose rows={rows} off={off} setOff={setOff} />
          <p className="actions">
            <button type="button" className="primary" disabled={busy || none} onClick={() => (open.from === "mine" ? save(open.setup) : add(open.setup))}>
              {open.from === "mine" ? "Save the file" : "Add these"}
            </button>
            <button type="button" onClick={() => setOpen(null)} disabled={busy}>
              Cancel
            </button>
          </p>
        </div>
      )}
      <p role="status">{done}</p>
      {problem && <Failed message={problem} />}
    </section>
  );
}
