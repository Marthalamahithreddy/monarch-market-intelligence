import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Failed } from "../components/Bits";
import { Help } from "../components/Help";
import { NotifyButton } from "../components/NotifyButton";
import { PickTicker } from "../components/PickTicker";
import { GhostRows } from "../components/Skeleton";
import { type Alerts as Data, alertsChanged, type Notice, type PriceAlert } from "../lib/alerts";
import { type Profile, request, useApi } from "../lib/api";
import { moment, money, percent } from "../lib/format";

const TICKER = /^[A-Z][A-Z0-9.-]{0,9}$/;

/** 5.6% below the price now */
function distance(price: number, now: number): string {
  const off = 100 * (price / now - 1);
  return `${percent(Math.abs(off), 1)} ${off > 0 ? "above" : "below"} the price now`;
}

function NewAlert({ first, added }: { first: string; added: () => void }) {
  const [symbol, setSymbol] = useState(first);
  const [price, setPrice] = useState("");
  const [state, setState] = useState<{ busy?: boolean; problem?: string; done?: string }>({});
  // Asked for once the ticker has stood still, and not for every letter typed.
  const [settled, setSettled] = useState(first);
  useEffect(() => {
    const timer = setTimeout(() => setSettled(TICKER.test(symbol) ? symbol : ""), 500);
    return () => clearTimeout(timer);
  }, [symbol]);
  const { data } = useApi<Profile>(settled ? `/company/${settled}` : null);
  const now = settled === symbol ? data?.price : undefined;
  return (
    <>
      <form
        className="filters"
        onSubmit={async (e) => {
          e.preventDefault();
          setState({ busy: true });
          try {
            await request("/alerts/prices", { method: "POST", body: JSON.stringify({ symbol, price: Number(price) }) });
            setState({ done: `MMI will tell you once ${symbol.toUpperCase()} reaches ${money(Number(price))}.` });
            setPrice("");
            added();
          } catch (e) {
            setState({ problem: (e as Error).message });
          }
        }}
      >
        <PickTicker
          value={symbol}
          onChange={(s) => {
            setSymbol(s);
            setState({});
          }}
        />
        <label>
          Price to wait for, $
          <input type="number" min="0.0001" step="any" required value={price} onChange={(e) => setPrice(e.target.value)} />
        </label>
        <button type="submit" className="primary" disabled={state.busy}>
          {state.busy ? "Setting" : "Set alert"}
        </button>
      </form>
      <p className="fine" role="status">
        {state.done ??
          (now
            ? `${data!.name}: ${money(now)} now.${Number(price) > 0 && Number(price) !== now ? ` ${money(Number(price))} is ${distance(Number(price), now)}.` : ""}`
            : "")}
      </p>
      {state.problem && <Failed message={state.problem} />}
    </>
  );
}

function Waiting({ prices, remove }: { prices: PriceAlert[]; remove: (a: PriceAlert) => void }) {
  return (
    <ul className="plain orders">
      {prices.map((a) => (
        <li key={a.id}>
          <strong>
            <Link to={`/company/${a.symbol}`}>{a.symbol}</Link> {a.rises ? "rises" : "falls"} to {money(a.price)}
          </strong>
          <span className="fine">
            {a.now == null
              ? "No price right now"
              : `${money(a.now)} now, ${percent(100 * Math.abs(a.price / a.now - 1), 1)} to ${a.rises ? "rise" : "fall"}`}
          </span>
          <button
            type="button"
            className="link"
            aria-label={`Remove the alert for ${a.symbol} at ${money(a.price)}`}
            onClick={() => remove(a)}
          >
            Remove
          </button>
        </li>
      ))}
    </ul>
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
            <span className="lines">{n.text}</span>{" "}
            {n.kind === "rule" ? (
              <Link to="/practice/rules">Answer it</Link>
            ) : n.kind === "month" ? (
              <Link to="/portfolio">Open Portfolio</Link>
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
  async function remove(a: PriceAlert) {
    try {
      await request(`/alerts/prices/${a.id}`, { method: "DELETE" });
      setProblem(null);
    } catch (e) {
      setProblem((e as Error).message);
    }
    reload();
  }
  return (
    <>
      <header className="page-head">
        <h1>
          Alerts <Help id="price-alerts" />
        </h1>
        <p>Pick a price, and MMI tells you once when the stock gets there.</p>
      </header>
      <section>
        <NewAlert key={symbol} first={symbol} added={reload} />
        {problem && <Failed message={problem} />}
        {data && data.prices.length > 0 && <Waiting prices={data.prices} remove={remove} />}
      </section>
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
                : "MMI must be running to notice them. The README shows how to get them by Telegram too."}
            </span>
          </p>
          {data.items.length ? (
            <List items={data.items} />
          ) : (
            <p className="notice">
              Nothing yet. Your price alerts, your practice rules, your month in one message and news about companies you follow or own will be listed here.
            </p>
          )}
        </section>
      )}
    </>
  );
}
