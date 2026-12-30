import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Failed } from "../components/Bits";
import { Help } from "../components/Help";
import { NotifyButton } from "../components/NotifyButton";
import { PickTicker } from "../components/PickTicker";
import { ReportAlerts } from "../components/ReportAlerts";
import { GhostRows } from "../components/Skeleton";
import { type AlertAt, type Alerts as Data, alertsChanged, type Notice, type PastAlert, type PriceAlert } from "../lib/alerts";
import { type Profile, request, useApi } from "../lib/api";
import { moment, money, percent } from "../lib/format";
import { hideIn, useHidden } from "../lib/hide";
import { useWatchlist } from "../lib/watch";

const TICKER = /^[A-Z][A-Z0-9.-]{0,9}$/;

/** 5.6% below the price now */
function distance(price: number, now: number): string {
  const off = 100 * (price / now - 1);
  return `${percent(Math.abs(off), 1)} ${off > 0 ? "above" : "below"} the price now`;
}

type Way = "price" | "now" | "cost";
const WAYS: Record<Way, string> = { price: "A price", now: "% from now", cost: "% from my cost" };

/** What a request about an alert holds. */
const body = ({ symbol, price, percent, start }: Pick<PriceAlert, "symbol" | "price" | "percent" | "start">) =>
  JSON.stringify(percent == null ? { symbol, price } : { symbol, percent, start });

/** Sets a new alert, or changes one that waits. */
function AlertForm({ first = "", editing, done, cancel }: { first?: string; editing?: PriceAlert; done: () => void; cancel?: () => void }) {
  const [symbol, setSymbol] = useState(editing?.symbol ?? first);
  const [way, setWay] = useState<Way>(editing?.start ?? "price");
  const [price, setPrice] = useState(editing && editing.percent == null ? String(editing.price) : "");
  const [up, setUp] = useState((editing?.percent ?? -1) > 0);
  const [size, setSize] = useState(editing?.percent != null ? String(Math.abs(editing.percent)) : "");
  const [state, setState] = useState<{ busy?: boolean; problem?: string; done?: string }>({});
  // Asked for once the ticker has stood still, and not for every letter typed.
  const [settled, setSettled] = useState(symbol);
  useEffect(() => {
    const timer = setTimeout(() => setSettled(TICKER.test(symbol) ? symbol : ""), 500);
    return () => clearTimeout(timer);
  }, [symbol]);
  const { data } = useApi<Profile>(settled ? `/company/${settled}` : null);
  const { data: paid } = useApi<{ cost: number | null }>(settled ? `/alerts/cost/${settled}` : null);
  const now = settled === symbol ? data?.price : undefined;
  const cost = settled === symbol ? paid?.cost : undefined;
  // Without shares there is no cost to count from. The choice stays while the next ticker is looked up.
  const chosen = way === "cost" && cost === null ? "price" : way;
  const base = chosen === "now" ? now : chosen === "cost" ? cost : undefined;
  const share = size === "" ? null : (up ? 1 : -1) * Number(size);
  const target = chosen === "price" ? Number(price) : base != null && share != null ? base * (1 + share / 100) : 0;
  const said = [
    cost != null && `You paid ${money(cost)} on average.`,
    target > 0 && now && Math.abs(target / now - 1) > 1e-6 && `${money(target)} is ${distance(target, now)}.`,
  ].filter(Boolean);
  return (
    <>
      <form
        className="filters alert-form"
        onSubmit={async (e) => {
          e.preventDefault();
          setState({ busy: true });
          try {
            const alert = { symbol, price: Number(price), percent: chosen === "price" ? null : share, start: chosen === "price" ? null : chosen };
            await request(editing ? `/alerts/prices/${editing.id}` : "/alerts/prices", { method: editing ? "PUT" : "POST", body: body(alert) });
            setState({ done: `MMI will tell you once ${symbol.toUpperCase()} reaches ${target > 0 ? money(target) : "that price"}.` });
            setPrice("");
            setSize("");
            done();
          } catch (e) {
            setState({ problem: (e as Error).message });
          }
        }}
      >
        {!editing && (
          <PickTicker
            value={symbol}
            onChange={(s) => {
              setSymbol(s);
              setState({});
            }}
          />
        )}
        <label>
          Wait for
          <select value={chosen} onChange={(e) => setWay(e.target.value as Way)}>
            {(Object.keys(WAYS) as Way[])
              .filter((w) => w !== "cost" || cost != null || chosen === "cost")
              .map((w) => (
                <option key={w} value={w}>
                  {WAYS[w]}
                </option>
              ))}
          </select>
        </label>
        {chosen === "price" ? (
          <label>
            Price to wait for, $
            <input type="number" min="0.0001" step="any" required value={price} onChange={(e) => setPrice(e.target.value)} />
          </label>
        ) : (
          <>
            <label>
              Direction
              <select value={up ? "up" : "down"} onChange={(e) => setUp(e.target.value === "up")}>
                <option value="down">{chosen === "now" ? "Falls by" : "Below what I paid"}</option>
                <option value="up">{chosen === "now" ? "Rises by" : "Above what I paid"}</option>
              </select>
            </label>
            <label>
              Percent
              <input type="number" min={chosen === "now" ? "0.01" : "0"} max={up ? "1000" : "99"} step="any" required value={size} onChange={(e) => setSize(e.target.value)} />
            </label>
          </>
        )}
        <button type="submit" className="primary" disabled={state.busy}>
          {editing ? "Save change" : state.busy ? "Setting" : "Set alert"}
        </button>
        {cancel && (
          <button type="button" onClick={cancel}>
            Cancel
          </button>
        )}
      </form>
      <p className="fine" role="status">
        {state.done ?? (now ? `${data!.name}: ${money(now)} now. ${said.join(" ")}` : "")}
      </p>
      {state.problem && <Failed message={state.problem} />}
    </>
  );
}

/** "AAPL falls to $90.00", with a link on the ticker */
function Goal({ of, past }: { of: AlertAt; past?: boolean }) {
  return (
    <strong>
      <Link to={`/company/${of.symbol}`}>{of.symbol}</Link> {of.rises ? (past ? "rose" : "rises") : past ? "fell" : "falls"} to {money(of.price)}
    </strong>
  );
}

function Waiting({ prices, changed, remove }: { prices: PriceAlert[]; changed: () => void; remove: (a: PriceAlert) => void }) {
  const [editing, setEditing] = useState<number | null>(null);
  return (
    <ul className="plain orders">
      {prices.map((a) => {
        const name = `the alert for ${a.symbol} at ${money(a.price)}`;
        return (
          <li key={a.id} className={editing === a.id ? "open" : undefined}>
            <Goal of={a} />
            <span className="fine">
              {a.words && `${a.words[0].toUpperCase()}${a.words.slice(1)}. `}
              {a.idle
                ? "Resting, because you no longer own it."
                : a.now == null
                  ? "No price right now"
                  : `${money(a.now)} now, ${percent(100 * Math.abs(a.price / a.now - 1), 1)} to ${a.rises ? "rise" : "fall"}`}
            </span>
            <button type="button" className="link" aria-label={`Change ${name}`} aria-expanded={editing === a.id} onClick={() => setEditing(editing === a.id ? null : a.id)}>
              Change
            </button>
            <button type="button" className="link quiet" aria-label={`Remove ${name}`} onClick={() => remove(a)}>
              Remove
            </button>
            {editing === a.id && (
              <div>
                <AlertForm
                  editing={a}
                  cancel={() => setEditing(null)}
                  done={() => {
                    setEditing(null);
                    changed();
                  }}
                />
              </div>
            )}
          </li>
        );
      })}
    </ul>
  );
}

const PAST = 5;

/** Alerts that came true. The list of notifications forgets after 90 days, and this one does not. */
function Past({ history, again, remove }: { history: PastAlert[]; again: (a: PastAlert) => void; remove: (a: PastAlert) => void }) {
  const [all, setAll] = useState(false);
  if (!history.length) return null;
  return (
    <section>
      <h2 data-part="Reached before">Reached before</h2>
      <ul className="plain orders">
        {history.slice(0, all ? undefined : PAST).map((a) => (
          <li key={a.id}>
            <Goal of={a} past />
            <span className="fine">
              {moment(a.hit_at)}
              {a.words && `, ${a.words}`}
            </span>
            <button type="button" className="link" aria-label={`Set the alert for ${a.symbol} at ${a.words ?? money(a.price)} again`} onClick={() => again(a)}>
              Set again
            </button>
            <button type="button" className="link quiet" aria-label={`Remove ${a.symbol} at ${money(a.price)} from this list`} onClick={() => remove(a)}>
              Remove
            </button>
          </li>
        ))}
      </ul>
      {history.length > PAST && (
        <p className="actions">
          <button type="button" className="link" onClick={() => setAll(!all)}>
            {all ? "Show fewer" : `Show all ${history.length}`}
          </button>
        </p>
      )}
    </section>
  );
}

const FEW = 10;

function List({ items }: { items: Notice[] }) {
  const [all, setAll] = useState(false);
  const shown = all ? items : items.filter((n, i) => i < FEW || !n.seen);
  return (
    <>
      <ul className="plain notices">
        {shown.map((n) => (
          <li key={n.id} className={n.seen ? undefined : "new"}>
            <strong>{n.title}</strong> {!n.seen && <span className="tag alert">New</span>}{" "}
            <span className="fine">{moment(n.at)}</span>
            <br />
            <span className="lines">{n.kind === "month" ? hideIn(n.text) : n.text}</span>{" "}
            {n.kind === "rule" ? (
              <Link to="/practice/rules">Answer it</Link>
            ) : n.kind === "order" ? (
              <Link to="/practice">Open Practice</Link>
            ) : n.kind === "month" ? (
              <Link to="/portfolio">Open Portfolio</Link>
            ) : n.kind === "report" ? (
              <Link to={`/changes/${n.symbol}`}>See what moved</Link>
            ) : (
              n.symbol && <Link to={`/company/${n.symbol}`}>Open {n.symbol}</Link>
            )}
          </li>
        ))}
      </ul>
      {shown.length < items.length && (
        <p className="actions">
          <button type="button" className="link" onClick={() => setAll(true)}>
            Show {items.length - shown.length} older
          </button>
        </p>
      )}
    </>
  );
}

export function Alerts() {
  const { data: fresh, error, reload } = useApi<Data>("/alerts");
  const [data, setData] = useState<Data>();
  const [problem, setProblem] = useState<string | null>(null);
  const [params] = useSearchParams();
  useHidden();
  const symbol = params.get("symbol")?.toUpperCase() ?? "";
  useEffect(() => {
    document.title = "Alerts | MMI";
  }, []);
  useEffect(() => {
    if (!fresh) return;
    // What was new when the page was opened stays marked until it is left.
    setData((old) => {
      const marked = new Set(old?.items.filter((n) => !n.seen).map((n) => n.id));
      return { ...fresh, items: fresh.items.map((n) => (marked.has(n.id) ? { ...n, seen: false } : n)) };
    });
    if (fresh.items.some((n) => !n.seen)) {
      request("/alerts/seen", { method: "PUT", body: JSON.stringify({ last: fresh.last }) })
        .then(alertsChanged)
        .catch(() => {}); // they stay new, and the next visit tries again
    }
  }, [fresh]);
  const watched = useWatchlist();
  /** The bells beside the stocks follow too. */
  function changed() {
    reload();
    watched.reload();
  }
  async function ask(path: string, options: RequestInit) {
    try {
      await request(path, options);
      setProblem(null);
    } catch (e) {
      setProblem((e as Error).message);
    }
    changed();
  }
  const remove = (a: AlertAt) => ask(`/alerts/prices/${a.id}`, { method: "DELETE" });
  // Whoever comes from a stock sees its alerts first.
  const prices = [...(data?.prices ?? [])].sort((a, b) => Number(b.symbol === symbol) - Number(a.symbol === symbol));
  return (
    <>
      <header className="page-head">
        <h1>
          Alerts <Help id="price-alerts" />
        </h1>
        <p>Pick a price or a percentage, and MMI tells you once when the stock gets there. Below, choose what you want to hear when a company files a report.</p>
      </header>
      <section>
        <AlertForm key={symbol} first={symbol} done={changed} />
        {problem && <Failed message={problem} />}
        {prices.length > 0 && <Waiting prices={prices} changed={changed} remove={remove} />}
      </section>
      <ReportAlerts />
      {error && <Failed message={error} retry={reload} />}
      {!data && !error && <GhostRows />}
      {data && (
        <section>
          <h2 data-part="Notifications">Notifications</h2>
          <p className="actions">
            <NotifyButton failed={setProblem} />
            <span className="fine">
              {data.channels.length
                ? `Also sent by ${data.channels.join(" and ")}, while MMI or its background check runs. Your month is only sent if you choose that in Settings.`
                : "MMI must be running to notice them, and Settings can start it when you sign in. The README shows how to get them by Telegram too."}
            </span>
          </p>
          {data.items.length ? (
            <List items={data.items} />
          ) : (
            <p className="notice">
              Nothing yet. Your price alerts, what moved in new reports, your practice rules, your month in one message and news about companies you follow or own will be listed here.
            </p>
          )}
        </section>
      )}
      {data && <Past history={data.history} again={(a) => ask("/alerts/prices", { method: "POST", body: body(a) })} remove={remove} />}
    </>
  );
}
