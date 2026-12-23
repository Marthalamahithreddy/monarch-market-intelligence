import { createContext, type ReactNode, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { DEMO, request, type Watchlist } from "./api";
import { money, percent } from "./format";

const EVERY = 5 * 60 * 1000;
const NOTIFY = "mmi-notify";
const TOLD = "mmi-notified";

type State = {
  data?: Watchlist;
  error?: string;
  busy: boolean;
  notify: boolean;
  canNotify: boolean;
  /** Runs a change, then reloads. Resolves to a message if it failed. */
  change: (path: string, method: "PUT" | "DELETE", body?: object) => Promise<string | null>;
  reload: () => Promise<void>;
  setNotify: (on: boolean) => Promise<string | null>;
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

/** One notification per stock, per day, per direction. */
function announce({ stocks }: Watchlist) {
  const told: string[] = JSON.parse(read(TOLD) ?? "[]");
  for (const s of stocks) {
    if (!s.big || s.change_pct == null) continue;
    const up = s.change_pct > 0;
    const id = `${s.symbol} ${s.day} ${up ? "up" : "down"}`;
    if (told.includes(id)) continue;
    new Notification(`${s.symbol} is ${up ? "up" : "down"} ${percent(Math.abs(s.change_pct))}`, {
      body: `${s.name}, now ${money(s.price)}`,
      tag: id,
    });
    told.push(id);
  }
  write(TOLD, JSON.stringify(told.slice(-200)));
}

export function WatchProvider({ children }: { children: ReactNode }) {
  const canNotify = !DEMO && "Notification" in window;
  const [data, setData] = useState<Watchlist>();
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
    reload();
    if (DEMO) return;
    const timer = setInterval(reload, EVERY);
    return () => clearInterval(timer);
  }, [reload]);

  useEffect(() => {
    if (notify && data) announce(data);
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

  const setNotify = useCallback<State["setNotify"]>(async (on) => {
    if (on && (await Notification.requestPermission()) !== "granted") {
      return "Your browser is blocking notifications for this page. Allow them in its site settings, then try again.";
    }
    write(NOTIFY, on ? "on" : "off");
    setOn(on);
    return null;
  }, []);

  const value = useMemo(
    () => ({ data, error, busy, notify, canNotify, change, reload, setNotify }),
    [data, error, busy, notify, canNotify, change, reload, setNotify],
  );
  return <Context.Provider value={value}>{children}</Context.Provider>;
}
