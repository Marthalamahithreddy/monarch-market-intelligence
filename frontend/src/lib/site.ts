/** Answers the app's requests from saved SEC data, so the public website needs no server. */
import type { Compared, Dividends, Financials, SalesParts } from "./api";
import { readPlain } from "./plain";

type Profile = { symbol: string; name: string; exchange: "Nasdaq" | "NYSE"; sector: string };
/** A company, with the figures of its latest annual report. Growth is null when the year before was a loss. */
export type Listed = Profile & {
  year: string;
  sales: number;
  sales_growth: number | null;
  profit: number;
  profit_growth: number | null;
};
type Saved = { profile: Profile; financials: Financials; dividends: Dividends; parts?: SalesParts };

const files = new Map<string, Promise<unknown>>();
function file<T>(name: string, missing = "This part did not load. Reload the page."): Promise<T> {
  let found = files.get(name);
  if (!found) {
    found = fetch(`${import.meta.env.BASE_URL}site/${name}.json`).then((r) => {
      if (!r.ok) throw new Error(missing);
      return r.text().then(readPlain);
    });
    found.catch(() => files.delete(name));
    files.set(name, found);
  }
  return found as Promise<T>;
}
const missing = (symbol: string) => `${symbol} is not among this website's companies. The live app covers every US-listed company.`;
const company = (symbol: string) => file<Saved>(`company/${symbol}`, missing(symbol));

export async function siteRequest(path: string): Promise<unknown> {
  const url = new URL(path, "http://site");
  const [area, id, part] = url.pathname.split("/").filter(Boolean).map(decodeURIComponent);

  if (area === "companies") return file<Listed[]>("companies");
  if (area === "company") {
    if (part === "changes" || part === "signs" || part === "insiders") return file(`${part}/${id}`, missing(id));
    return (await company(id))[part as keyof Saved];
  }
  if (area === "compare" && id === "similar") {
    const all = await file<Listed[]>("companies");
    const me = all.find((c) => c.symbol === part);
    const apart = (c: Listed) => Math.abs(Math.log(c.sales / me!.sales));
    return me ? all.filter((c) => c.sector === me.sector && c !== me).sort((a, b) => apart(a) - apart(b)).slice(0, 4) : [];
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
