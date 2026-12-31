import { createContext, type ReactNode, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { SITE, type Events, request, type Watchlist } from "./api";
import { money, percent } from "./format";
import { offerUndo } from "./undo";

const EVERY = 60 * 1000;
const HIDDEN = 5; // times as rarely while nobody looks at the page
const NOTIFY = "mmi-notify";
const TOLD = "mmi-notified";

type State = {
  data?: Watchlist;
  /** Loaded after the prices, because filings take longer. */
  events?: Events;
  eventsError?: string;
  error?: string;
  busy: boolean;
  notify: boolean;
  canNotify: boolean;
  /** Runs a change, then reloads. Resolves to a message if it failed. */
  change: (path: string, method: "POST" | "PUT" | "DELETE", body?: object) => Promise<string | null>;
  reload: () => Promise<void>;
  setNotify: (on: boolean) => Promise<string | null>;
  /** Takes a stock off the list, and offers to put it back into the same groups. */
  remove: (symbol: string) => Promise<string | null>;
};
const Context = createContext<State | null>(null);

export function useWatchlist(): State {
  const state = useContext(Context);
  if (!state) throw new Error("useWatchlist needs WatchProvider");
  return state;
}

function read(key: string): string | null {
  try {
    return localStorage.getItem(key);
  } catch {
    return null;
  }
}
function write(key: string, value: string) {
  try {
    localStorage.setItem(key, value);
  } catch {
    // Without storage the choice lasts until the page is closed.
  }
}

/** Shows a message on the screen, once. */
export function tell(id: string, title: string, body: string) {
  const told: string[] = JSON.parse(read(TOLD) ?? "[]");
  if (told.includes(id)) return;
  new Notification(title, { body, tag: id });
  write(TOLD, JSON.stringify([...told, id].slice(-200)));
}

/** One notification per stock, per day, per direction. */
function announce({ stocks }: Watchlist, events?: Events) {
  for (const s of stocks) {
    if (!s.big || s.change_pct == null) continue;
    const up = s.change_pct > 0;
    const id = `${s.symbol} ${s.day} ${up ? "up" : "down"}`;
    const filed = events?.reasons[`${s.symbol} ${s.day}`]?.filings?.flatMap((f) => f.events) ?? [];
    tell(
      id,
      `${s.symbol} is ${up ? "up" : "down"} ${percent(Math.abs(s.change_pct))}`,
      `${s.name}, now ${money(s.price)}${filed.length ? `. SEC filing: ${filed.join("; ")}` : ""}`,
    );
  }
}

export function WatchProvider({ children }: { children: ReactNode }) {
  const canNotify = !SITE && "Notification" in window;
  const [data, setData] = useState<Watchlist>();
  const [events, setEvents] = useState<Events>();
  const [eventsError, setEventsError] = useState<string>();
  const [error, setError] = useState<string>();
  const [busy, setBusy] = useState(false);
  const [notify, setOn] = useState(
    () => canNotify && Notification.permission === "granted" && read(NOTIFY) === "on",
  );

  const reload = useCallback(async () => {
    try {
      setData(await request<Watchlist>("/watchlist"));
      setError(undefined);
    } catch (e) {
      setError((e as Error).message);
    }
  }, []);

  useEffect(() => {
    if (SITE) return; // the website keeps no list
    reload();
    let since = 0;
    const timer = setInterval(() => {
      since += 1;
      if (document.hidden && since < HIDDEN) return;
      since = 0;
      reload();
    }, EVERY);
    return () => clearInterval(timer);
  }, [reload]);

  // The reasons follow the prices. A newer price list replaces a request that is still running.
  useEffect(() => {
    if (!data) return;
    const abort = new AbortController();
    request<Events>("/watchlist/events", { signal: abort.signal })
      .then((found) => {
        setEvents(found);
        setEventsError(undefined);
        if (notify) announce(data, found);
      })
      .catch((e: Error) => {
        if (e.name === "AbortError") return;
        setEventsError(e.message);
        if (notify) announce(data);
      });
    return () => abort.abort();
  }, [notify, data]);

  const change = useCallback<State["change"]>(
    async (path, method, body) => {
      setBusy(true);
      try {
        await request(path, { method, body: body && JSON.stringify(body) });
        await reload();
        return null;
      } catch (e) {
        return (e as Error).message;
      } finally {
        setBusy(false);
      }
    },
    [reload],
  );

  const remove = useCallback<State["remove"]>(
    async (symbol) => {
      const groups = data?.groups.filter((g) => g.symbols.includes(symbol)) ?? [];
      const problem = await change(`/watchlist/${symbol}`, "DELETE");
      if (!problem) {
        offerUndo(`${symbol} is off your watchlist`, async () => {
          await request(`/watchlist/${symbol}`, { method: "PUT" });
          for (const g of groups) await request(`/groups/${g.id}/${symbol}`, { method: "PUT" });
          await reload();
        });
      }
      return problem;
    },
    [data, change, reload],
  );

  const setNotify = useCallback<State["setNotify"]>(async (on) => {
    if (on && (await Notification.requestPermission()) !== "granted") {
      return "Your browser is blocking notifications for this page. Allow them in its site settings, then try again.";
    }
    write(NOTIFY, on ? "on" : "off");
    setOn(on);
    return null;
  }, []);

  const value = useMemo(
    () => ({ data, events, eventsError, error, busy, notify, canNotify, change, reload, setNotify, remove }),
    [data, events, eventsError, error, busy, notify, canNotify, change, reload, setNotify, remove],
  );
  return <Context.Provider value={value}>{children}</Context.Provider>;
}
