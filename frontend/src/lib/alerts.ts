import { useEffect, useState } from "react";
import { request, SITE } from "./api";
import { tell, useWatchlist } from "./watch";

export type Notice = {
  id: string;
  at: string;
  kind: "news" | "price" | "rule" | "month";
  symbol: string | null;
  title: string;
  text: string;
  seen: boolean;
};
export type PriceAlert = { id: number; symbol: string; price: number; made: string; rises: boolean; now: number | null };
export type Alerts = { prices: PriceAlert[]; items: Notice[]; last: number; channels: string[] };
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
          if (notify) for (const n of d.own) tell(n.id, n.title, n.text);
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
