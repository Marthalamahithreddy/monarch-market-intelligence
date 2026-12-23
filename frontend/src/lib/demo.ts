/** Answers the app's requests from saved files, so the public demo needs no server. */
import type { Backtest, Compared, Filters, Financials, Market, Price, Profile, Row, Screen } from "./api";

type Saved = { profile: Profile; prices: Price[]; financials: Financials };

const files = new Map<string, Promise<unknown>>();
function file<T>(name: string, missing = "The demo's data did not load. Reload the page."): Promise<T> {
  let found = files.get(name);
  if (!found) {
    found = fetch(`${import.meta.env.BASE_URL}demo/${name}.json`).then((r) => {
      if (!r.ok) throw new Error(missing);
      return r.json();
    });
    found.catch(() => files.delete(name));
    files.set(name, found);
  }
  return found as Promise<T>;
}
const company = (symbol: string) =>
  file<Saved>(`company/${symbol}`, `${symbol} is not in this demo. The full app covers every US-listed company.`);

/** The same rules as apply_filters() in the Python backend. */
function matching(rows: Row[], filters: Filters): string[] {
  return rows
    .filter((row) => !filters.sectors.length || filters.sectors.includes(row.sector))
    .filter((row) =>
      Object.entries(filters.ranges).every(([field, { min, max }]) => {
        if (min == null && max == null) return true;
        const value = row[field as keyof Row] as number | null;
        return value != null && (min == null || value >= min) && (max == null || value <= max);
      }),
    )
    .map((row) => row.symbol);
}

const KEY = "mmi-demo-screens";
function saved(): Screen[] {
  try {
    return JSON.parse(localStorage.getItem(KEY) ?? "[]");
  } catch {
    return [];
  }
}
function store(screens: Screen[]) {
  try {
    localStorage.setItem(KEY, JSON.stringify(screens));
  } catch {
    throw new Error("Your browser is blocking storage, so this screen cannot be saved.");
  }
}

export async function demoRequest(path: string, options: RequestInit): Promise<unknown> {
  const url = new URL(path, "http://demo");
  const [area, id, part] = url.pathname.split("/").filter(Boolean).map(decodeURIComponent);
  const body = options.body ? JSON.parse(String(options.body)) : null;
  const rows = async () => (await file<Market>("market")).rows;

  if (area === "company") {
    const data = await company(id);
    return part === "prices" ? data.prices : part === "financials" ? data.financials : data.profile;
  }
  if (area === "compare") {
    return Promise.all(
      url.searchParams.getAll("tickers").map(async (symbol): Promise<Compared> => {
        try {
          const { profile, financials } = await company(symbol);
          return { ...profile, annual: financials.annual, source: financials.source, error: null };
        } catch (e) {
          return { symbol, name: symbol, annual: [], error: (e as Error).message };
        }
      }),
    );
  }
  if (area === "search") {
    const text = (url.searchParams.get("q") ?? "").toLowerCase();
    const starts = (r: Row) => r.symbol.toLowerCase().startsWith(text);
    return (await rows())
      .filter((r) => starts(r) || r.name.toLowerCase().includes(text))
      .sort((a, b) => Number(starts(b)) - Number(starts(a)))
      .slice(0, 8);
  }
  if (area === "backtest") {
    const { symbol, strategy } = body;
    return file<Backtest>(`backtest/${symbol}-${strategy}`, `The demo has no saved test for ${symbol}.`);
  }
  if (area === "screen") return { symbols: matching(await rows(), body) };
  if (area === "screens") {
    if (options.method === "DELETE") return store(saved().filter((s) => s.id !== Number(id)));
    if (options.method === "POST") {
      const screen: Screen = {
        id: Date.now(),
        name: body.name.trim(),
        filters: body.filters,
        matches: matching(await rows(), body.filters),
        entered: [],
        departed: [],
        changed_at: null,
      };
      return store([...saved().filter((s) => s.name !== screen.name), screen]);
    }
    return saved();
  }
  return file(area);
}
