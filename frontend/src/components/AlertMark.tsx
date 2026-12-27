import { Link } from "react-router-dom";
import { useWatchlist } from "../lib/watch";
import { Icon } from "./Icons";

const list = new Intl.ListFormat("en-US");

/** "Alert at $90.00 and $120.00", or null */
export function useAlertWords(symbol: string): string | null {
  const prices = useWatchlist().data?.alerts[symbol];
  return prices ? `Alert at ${list.format(prices)}` : null;
}

/** A bell beside a stock with a waiting price alert. With `always`, an empty bell leads to setting one. */
export function AlertMark({ symbol, always }: { symbol: string; always?: boolean }) {
  const words = useAlertWords(symbol);
  if (!words && !always) return null;
  const said = words ? `${symbol}: ${words}` : `Set a price alert for ${symbol}`;
  return (
    <Link to={`/alerts?symbol=${symbol}`} className={words ? "alert-mark set" : "alert-mark"} title={words ?? "Set a price alert"} aria-label={said}>
      <Icon name="bell" />
    </Link>
  );
}
