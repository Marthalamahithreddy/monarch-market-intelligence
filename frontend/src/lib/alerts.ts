import { useEffect, useState } from "react";
import { request, SITE } from "./api";
import { hideIn } from "./hide";
import { tell, useWatchlist } from "./watch";

export type Notice = {
  id: string;
  at: string;
  kind: "news" | "price" | "rule" | "order" | "month" | "report";
  symbol: string | null;
  title: string;
  text: string;
  seen: boolean;
};
/** An alert at a price. With `percent`, it was given as a share of the price then, or of what the user paid. */
export type AlertAt = {
  id: number;
  symbol: string;
  price: number;
  percent: number | null;
  start: "now" | "cost" | null;
  made: string;
  rises: boolean;
  /** "20% below what you paid", if it was given as a percentage */
  words: string | null;
};
/** `idle`: it counts from what the user paid, and they no longer own the stock. */
export type PriceAlert = AlertAt & { now: number | null; idle: boolean };
export type PastAlert = AlertAt & { hit_at: string };
export type Alerts = { prices: PriceAlert[]; history: PastAlert[]; items: Notice[]; last: number; channels: string[] };
type Unseen = { count: number; own: Pick<Notice, "id" | "title" | "text">[] };

const CHANGED = "mmi-alerts";
const EVERY = 60 * 1000; // it only asks this computer

/** Call after the list was looked at. */
export const alertsChanged = () => window.dispatchEvent(new Event(CHANGED));

/** How many notifications are new. While notifications are on, it also shows the user's own alerts on the screen. */
export function useUnseen(): number {
  const [count, setCount] = useState(0);
  const { notify } = useWatchlist();
  useEffect(() => {
    if (SITE) return;
    const check = () =>
      request<Unseen>("/alerts/unseen")
        .then((d) => {
          setCount(d.count);
          if (notify) for (const n of d.own) tell(n.id, n.title, n.id.startsWith("month ") ? hideIn(n.text) : n.text);
        })
        .catch(() => {}); // the page itself says what went wrong
    check();
    const timer = setInterval(check, EVERY);
    window.addEventListener(CHANGED, check);
    return () => {
      clearInterval(timer);
      window.removeEventListener(CHANGED, check);
    };
  }, [notify]);
  return count;
}
