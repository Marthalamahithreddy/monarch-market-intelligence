/** Answers the app's requests from saved files, so the public demo needs no server. */
import type { Backtest, Changes, Compared, Dividends, Financials, Insiders, Market, News, NewsItem, NextResults, Normal, Note, Price, Profile, Row, Screen, Signs, Upcoming, Watchlist } from "./api";
import { matching } from "./filters";

type Saved = { profile: Profile; prices: Price[]; financials: Financials; normal: Normal; dividends: Dividends };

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
const WATCHED = "mmi-demo-watchlist";
type Watched = { symbols: string[]; threshold: number };
function watched(): Watched {
  try {
    return JSON.parse(localStorage.getItem(WATCHED) ?? "null") ?? { symbols: ["AMD", "NVDA", "TSLA", "DIS"], threshold: 2 };
  } catch {
    return { symbols: [], threshold: 2 };
  }
}
function watch(next: Watched) {
  try {
    localStorage.setItem(WATCHED, JSON.stringify(next));
  } catch {
    throw new Error("Your browser is blocking storage, so the watchlist cannot be changed.");
  }
}
/** The same result as view() in the Python backend, worked out from the saved prices. */
async function watchlist(): Promise<Watchlist> {
  const { symbols, threshold } = watched();
  const moves: Watchlist["moves"] = [];
  const stocks = await Promise.all(
    [...symbols].sort().map(async (symbol) => {
      const { profile, prices } = await company(symbol);
      const last = prices.length - 1;
      const change = (i: number) => (prices[i].close / prices[i - 1].close - 1) * 100;
      for (let i = last; i > last - 30; i--) {
        if (Math.abs(change(i)) >= threshold)
          moves.push({ symbol, name: profile.name, date: prices[i].date, change_pct: change(i), close: prices[i].close });
      }
      return {
        symbol,
        name: profile.name,
        price: profile.price,
        change_pct: profile.change_pct,
        month_pct: (profile.price / prices[last - 21].close - 1) * 100,
        month: prices.slice(-22).map((p) => p.close),
        market_cap: profile.market_cap,
        day: prices[last].date,
        big: Math.abs(change(last)) >= threshold,
      };
    }),
  );
  moves.sort((a, b) => b.date.localeCompare(a.date) || Math.abs(b.change_pct) - Math.abs(a.change_pct));
  return { threshold, stocks, moves };
}

/** The same list as news.py makes, up to the day the demo's data was saved. */
async function news(): Promise<News> {
  const { stocks, moves } = await watchlist();
  const until = stocks.reduce((a, s) => (s.day && s.day > a ? s.day : a), "");
  const since = new Date(Date.parse(until || "2026-01-01") - 14 * 864e5).toISOString().slice(0, 10);
  const items: NewsItem[] = moves.map((m) => {
    const up = m.change_pct > 0;
    const text = `${up ? "Rose" : "Fell"} ${Math.abs(m.change_pct).toFixed(1)}% to $${m.close.toFixed(2)}`;
    return { id: `${m.symbol} ${m.date} ${up ? "up" : "down"}`, kind: "move", symbol: m.symbol, text, at: m.date, url: null };
  });
  for (const { symbol } of stocks) {
    const [changes, insiders, signs] = await Promise.all([
      file<Changes>(`changes/${symbol}`).catch(() => null),
      file<Insiders>(`insiders/${symbol}`).catch(() => null),
      file<Signs>(`signs/${symbol}`).catch(() => null),
    ]);
    for (const { now } of changes?.reports ?? []) {
      const text = now.form === "10-K" ? "Published an annual report" : "Published a quarterly report";
      items.push({ id: now.url, kind: "report", symbol, text, at: now.filed, url: now.url });
    }
    for (const s of signs?.signs ?? []) {
      items.push({ id: s.id, kind: "sign", symbol, text: s.title, at: s.filed, url: s.url });
    }
    for (const b of insiders?.buys ?? []) {
      if (b.value < 100_000 || b.planned) continue;
      const text = `${b.name} (${b.role}) bought $${(b.value / 1e6).toFixed(1)} million of its shares`;
      items.push({ id: `insider ${b.id}`, kind: "insider", symbol, text, at: b.filed, url: b.url });
    }
  }
  const recent = items.filter((i) => i.at >= since).sort((a, b) => Number(b.kind === "sign") - Number(a.kind === "sign") || b.at.localeCompare(a.at));
  return { until, items: recent, complete: true };
}

/** Made-up dates, counted from today, because real ones would soon be out of date. The page says so. */
async function upcoming(): Promise<Upcoming> {
  const today = Date.now();
  const items = (await watchlist()).stocks.slice(0, 4).map(({ symbol, name }, i): NextResults => {
    const at = new Date(today + (5 + 7 * i) * 864e5);
    while ([0, 6].includes(at.getUTCDay())) at.setUTCDate(at.getUTCDate() + 1);
    const confirmed = i === 0;
    const checked = new Date(today).toISOString();
    return { symbol, name, fund: false, date: at.toISOString().slice(0, 10), confirmed, time: confirmed ? "after" : null, checked, old: false };
  });
  return { items, later: null, unknown: [], failed: [] };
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
    if (part === "changes") {
      return file(`changes/${id}`, `The demo has no saved comparison for ${id}. The full app covers US-listed companies.`);
    }
    if (part === "signs") return file(`signs/${id}`, `The demo has no saved warning signs for ${id}.`);
    if (part === "insiders") return file(`insiders/${id}`, `The demo has no insider filings for ${id}.`);
    const data = await company(id);
    return part ? data[part as keyof Saved] : data.profile;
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
  if (area === "watchlist") {
    if (id === "news") return news();
    if (id === "upcoming") return upcoming();
    const now = watched();
    if (options.method === "DELETE") return watch({ ...now, symbols: now.symbols.filter((s) => s !== id) });
    if (options.method === "PUT" && !id) return watch({ ...now, threshold: body.threshold });
    if (options.method === "PUT") {
      await company(id); // refuses a stock the demo does not have
      return watch({ ...now, symbols: [...new Set([...now.symbols, id])] });
    }
    return watchlist();
  }
  if (area === "screens") {
    if (options.method === "DELETE") return store(saved().filter((s) => s.id !== Number(id)));
    if (options.method === "POST") {
      const screen: Screen = {
        id: Date.now(),
        name: body.name.trim(),
        filters: body.filters,
        matches: matching(await rows(), body.filters).map((r) => r.symbol),
        entered: [],
        departed: [],
        changed_at: null,
      };
      return store([...saved().filter((s) => s.name !== screen.name), screen]);
    }
    return saved();
  }
  if (area === "journal" && id) return (await file<Note[]>("journal")).find((n) => n.symbol === id) ?? null;
  if (area === "portfolio" && id) return null; // the demo portfolio holds no funds to look inside
  return file(area);
}
