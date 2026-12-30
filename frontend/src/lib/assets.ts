/** What has a price but is not a share. The names must match OTHERS in backend/app/portfolio.py. */
export const OTHERS = {
  "BTC-USD": { name: "Bitcoin", unit: "Bitcoin" },
  "ETH-USD": { name: "Ether", unit: "Ether" },
  "GC=F": { name: "Gold", unit: "Ounces" },
} as const;

const other = (symbol: string) => (symbol in OTHERS ? OTHERS[symbol as keyof typeof OTHERS] : null);

/** The ticker, or the plain name of what has none. */
export const called = (symbol: string) => other(symbol)?.name ?? symbol;
export const unit = (symbol: string) => other(symbol)?.unit ?? "Shares";
export const isShare = (symbol: string) => !other(symbol);
/** A coin, a currency, a raw material or an index. It has a price, but files no reports and has no owners' accounts. */
export const isThing = (symbol: string) => /(-USD|=[FX])$|^\^/.test(symbol);
