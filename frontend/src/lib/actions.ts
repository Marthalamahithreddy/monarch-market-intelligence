import { useMemo } from "react";
import { type NavigateFunction, useLocation, useNavigate } from "react-router-dom";
import { switchMode, useTheme } from "../theme/theme";
import { request, SITE } from "./api";
import { hideAmounts, useHidden } from "./hide";
import { showKeys } from "./keys";
import { useWatchlist } from "./watch";

/** Something the search box can do. `run` gives back a sentence to show, if there is anything to say. */
export type Action = { id: string; full: string; words: string; kind: string; run: () => unknown };
const DO = "Do this";

const TICKER = /^([A-Z][A-Z0-9.-]{0,9}|GC=F)$/;
const SETTINGS: [part: string, words: string, site: boolean][] = [
  ["Appearance", "theme colour color font size corners", true],
  ["Personalisation", "start page help marks", true],
  ["Clock", "time zone", true],
  ["Accessibility", "contrast motion keyboard shortcuts", true],
  ["Starting and stopping", "stop quit exit close icon sign in login window", false],
  ["Reminders", "monthly message results", false],
  ["SEC filings", "name email contact", false],
  ["Backups", "restore copy", false],
  ["Share your set-up", "export import friend file lists groups send", false],
  ["Disk space", "storage clear cache", false],
  ["Updates", "new version", false],
  ["Terminal", "command line mmi", false],
  ["Privacy", "data sent", false],
];

type Watching = ReturnType<typeof useWatchlist>;

/** What can be done with one stock. */
function about(symbol: string, { data, change }: Watching, go: NavigateFunction): Action[] {
  const watched = data?.stocks.some((s) => s.symbol === symbol);
  const said = watched ? `${symbol} is off your watchlist.` : `${symbol} is on your watchlist.`;
  const app: Action[] = [
    {
      id: "watch",
      full: watched ? `Remove ${symbol} from your watchlist` : `Add ${symbol} to your watchlist`,
      words: "watch follow unfollow",
      kind: DO,
      run: async () => (await change(`/watchlist/${symbol}`, watched ? "DELETE" : "PUT")) ?? said,
    },
    { id: "alert", full: `Set a price alert for ${symbol}`, words: "bell notify", kind: DO, run: () => go(`/alerts?symbol=${symbol}`) },
  ];
  return [
    ...(SITE || !data ? [] : app),
    { id: "compare", full: `Compare ${symbol} with others`, words: "versus vs", kind: DO, run: () => go(`/compare?tickers=${symbol}`) },
    { id: "changed", full: `What changed at ${symbol}`, words: "report filing", kind: DO, run: () => go(`/changes/${symbol}`) },
  ];
}

/** "watch KO", "alert KO", "compare KO PEP" and "KO vs PEP", typed as a whole. */
function asked(typed: string, watching: Watching, go: NavigateFunction): Action[] {
  const words = typed.toUpperCase().split(/[\s,]+/).filter(Boolean);
  const versus = words.length > 2 && words.every((w, i) => (i % 2 ? /^VS\.?$/.test(w) : true));
  const symbols = [...new Set(versus ? words.filter((_, i) => i % 2 === 0) : words.slice(1))];
  if (!symbols.length || !symbols.every((s) => TICKER.test(s))) return [];
  if (versus || words[0] === "COMPARE") {
    if (symbols.length < 2 || symbols.length > 5) return [];
    const names = new Intl.ListFormat("en-US").format(symbols);
    return [{ id: "typed", full: `Compare ${names}`, words: "", kind: DO, run: () => go(`/compare?tickers=${symbols.join(",")}`) }];
  }
  const wanted = { WATCH: "watch", ALERT: "alert" }[words[0]];
  return symbols.length === 1 && wanted ? about(symbols[0], watching, go).filter((a) => a.id === wanted) : [];
}

/** Everything that fits what was typed, the best first. */
export function useActions(): (typed: string) => Action[] {
  const go = useNavigate();
  const { pathname } = useLocation();
  const watching = useWatchlist();
  const hidden = useHidden();
  const { mode } = useTheme();
  return useMemo(() => {
    const symbol = decodeURIComponent(pathname.match(/^\/company\/([^/]+)$/)?.[1] ?? "").toUpperCase();
    const other = mode === "dark" ? "Light" : "Dark";
    const amounts = hidden ? "Show" : "Hide";
    const app: Action[] = [
      {
        id: "hide",
        full: `${amounts} your amounts`,
        words: "privacy dots money dollars",
        kind: DO,
        run: () => {
          hideAmounts(!hidden);
          return hidden ? "Your amounts show again." : "On Portfolio, your amounts are dots now.";
        },
      },
      { id: "trade", full: "Add a trade", words: "buy sell purchase sale import", kind: DO, run: () => go("/portfolio?view=trades") },
      {
        id: "backup",
        full: "Make a backup",
        words: "save copy",
        kind: DO,
        run: async () => {
          try {
            const { name } = await request<{ name: string | null }>("/backups", { method: "POST" });
            return name ? "The backup is made. You find it in Settings, under Backups." : "There is nothing to back up yet.";
          } catch (e) {
            return (e as Error).message;
          }
        },
      },
    ];
    const all: Action[] = [
      ...(TICKER.test(symbol) ? about(symbol, watching, go) : []),
      { id: "mode", full: `${other} mode`, words: "theme night day", kind: DO, run: () => switchMode(document.querySelector<HTMLElement>(".rail .search")!) },
      ...(SITE ? [] : app),
      { id: "keys", full: "Keyboard shortcuts", words: "hotkeys", kind: DO, run: showKeys },
      ...SETTINGS.filter(([, , site]) => site || !SITE).map(([part, words]) => ({
        id: `settings ${part}`,
        full: part,
        words,
        kind: "Settings",
        run: () => go("/settings", { state: { part } }),
      })),
    ];
    return (typed) => {
      const wanted = typed.toLowerCase().split(/\s+/);
      const fits = (a: Action) => {
        const words = `${a.full} ${a.words}`.toLowerCase().split(/\s+/);
        return wanted.every((w) => words.some((x) => x.startsWith(w)));
      };
      return typed.length < 2 ? [] : [...asked(typed, watching, go), ...all.filter(fits)].slice(0, 4);
    };
  }, [go, pathname, watching, hidden, mode]);
}
