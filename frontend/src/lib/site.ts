/** Answers the app's requests from saved SEC data, so the public website needs no server. */
import type { Compared, Dividends, Financials } from "./api";

export type Listed = { symbol: string; name: string; exchange: "Nasdaq" | "NYSE"; sector: string };
type Saved = { profile: Listed; financials: Financials; dividends: Dividends };

const files = new Map<string, Promise<unknown>>();
function file<T>(name: string, missing = "This part did not load. Reload the page."): Promise<T> {
  let found = files.get(name);
  if (!found) {
    found = fetch(`${import.meta.env.BASE_URL}site/${name}.json`).then((r) => {
      if (!r.ok) throw new Error(missing);
      return r.json();
    });
    found.catch(() => files.delete(name));
    files.set(name, found);
  }
  return found as Promise<T>;
}
const missing = (symbol: string) => `${symbol} is not among this website's companies. The live app covers every US-listed company.`;
const company = (symbol: string) => file<Saved>(`company/${symbol}`, missing(symbol));

/** An address may come from TradingView's map, such as NYSE:BRK.B, or from the app, such as BRK-B. */
export function readSymbol(address: string): { symbol: string; chart: string } {
  const asked = address.toUpperCase();
  return { symbol: asked.replace(/^.*:/, "").replace(".", "-"), chart: asked.replace("-", ".") };
}

export async function siteRequest(path: string): Promise<unknown> {
  const url = new URL(path, "http://site");
  const [area, id, part] = url.pathname.split("/").filter(Boolean).map(decodeURIComponent);

  if (area === "companies") return file<Listed[]>("companies");
  if (area === "company") {
    if (part === "changes" || part === "signs" || part === "insiders") return file(`${part}/${id}`, missing(id));
    return (await company(id))[part as keyof Saved];
  }
  if (area === "compare") {
    return Promise.all(
      url.searchParams.getAll("tickers").map(async (symbol): Promise<Compared> => {
        try {
          const { profile, financials } = await company(symbol);
          return { symbol, name: profile.name, annual: financials.annual, source: financials.source, error: null };
        } catch (e) {
          return { symbol, name: symbol, annual: [], error: (e as Error).message };
        }
      }),
    );
  }
  if (area === "search") {
    const text = (url.searchParams.get("q") ?? "").toLowerCase();
    const starts = (c: Listed) => c.symbol.toLowerCase().startsWith(text);
    return (await file<Listed[]>("companies"))
      .filter((c) => starts(c) || c.name.toLowerCase().includes(text))
      .sort((a, b) => Number(starts(b)) - Number(starts(a)))
      .slice(0, 8);
  }
  throw new Error("This part is in the live app, not on this website.");
}
