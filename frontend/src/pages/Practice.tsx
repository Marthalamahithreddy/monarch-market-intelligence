import { type FormEvent, useCallback, useEffect, useId, useMemo, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Change, Failed, Loading } from "../components/Bits";
import { count, Curve, dollars, Gain, Holdings, Kinds, Spread, Trades } from "../components/Owned";
import { ReallyOwned } from "../components/ReallyOwned";
import { Search } from "../components/Search";
import { Segments } from "../components/Segments";
import { GhostRows } from "../components/Skeleton";
import { type Order, type Practice as Data, request, type Ticket, useApi } from "../lib/api";
import { day, hour, moment, money, percent } from "../lib/format";
import { useWhileOpen } from "../lib/open";
import { Help } from "../components/Help";

type Account = Extract<Data, { started: string }>;
type Side = Order["side"];
const WEEK = 7 * 864e5;

const RULES = [
  "An order gets the next real price after you place it. While the market is closed, that is the next opening price.",
  "You pay slightly more than the last price and get slightly less when you sell, as in real trading. There is no commission.",
  "Dividends are paid in cash on the day the price drops for them, before tax. Cash earns no interest.",
  "You cannot borrow money, or sell shares you do not own.",
];

function Rules() {
  return (
    <ul className="points">
      {RULES.map((r) => (
        <li key={r}>{r}</li>
      ))}
    </ul>
  );
}

function Start({ done }: { done: () => void }) {
  const [choice, setChoice] = useState<"1000" | "10000" | "100000" | "own">("10000");
  const [own, setOwn] = useState("");
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const cash = Number(choice === "own" ? own : choice);

  async function start(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    try {
      await request("/practice", { method: "POST", body: JSON.stringify({ cash }) });
      done();
    } catch (error) {
      setProblem((error as Error).message);
      setBusy(false);
    }
  }
  return (
    <section>
      <h2>How much pretend money?</h2>
      <form className="start" onSubmit={start}>
        <Segments
          label="Pretend money to start with"
          options={{ "1000": "$1,000", "10000": "$10,000", "100000": "$100,000", own: "Other" }}
          value={choice}
          onChange={setChoice}
        />
        {choice === "own" && (
          <label className="unit">
            <span aria-hidden="true">$</span>
            <input
              type="number"
              aria-label="Amount in dollars"
              min="100"
              max="1000000"
              step="any"
              required
              autoFocus
              value={own}
              onChange={(e) => setOwn(e.target.value)}
            />
          </label>
        )}
        <button className="primary" disabled={busy}>
          {cash > 0 ? `Start with ${dollars(cash)}` : "Start"}
        </button>
      </form>
      <p className="fine">Pick what you might really invest. It makes the ups and downs feel true.</p>
      {problem && <Failed message={problem} />}
      <Rules />
    </section>
  );
}

function Standing({ data }: { data: Account }) {
  const { total, market } = data;
  if (!total) return null;
  const ahead = market?.value != null ? total.value - market.value : null;
  const held = data.free != null && data.cash - data.free >= 0.01 ? data.cash - data.free : 0;
  return (
    <>
      <section>
        <span className="fine">Value, in pretend money</span>
        <p className="price flare">{money(total.value)}</p>
        <p>
          <Gain value={total.day_change} /> on the last day
        </p>
      </section>
      <dl className="facts">
        <div>
          <dt>Total gain</dt>
          <dd>
            <Gain value={total.gain} />
            {Math.abs(total.gain) >= 0.005 && (
              <>
                {" "}
                <Change value={(100 * total.gain) / data.start} digits={2} />
              </>
            )}
          </dd>
        </div>
        <div>
          <dt>Cash</dt>
          <dd>{money(data.cash)}</dd>
          {held > 0 && <dd className="aside">{money(held)} kept for orders</dd>}
        </div>
        {total.dividends > 0 && (
          <div>
            <dt>Dividends, included</dt>
            <dd>{dollars(total.dividends)}</dd>
          </div>
        )}
        {total.yearly != null && (
          <div>
            <dt>Yearly return</dt>
            <dd>{percent(total.yearly, 1, true)}</dd>
          </div>
        )}
      </dl>
      {ahead != null && market && data.trades.length > 0 && (
        <p className="prose">
          <strong>
            {Math.abs(ahead) < 0.01
              ? `You are level with ${market.name}.`
              : `You are ${dollars(Math.abs(ahead))} ${ahead > 0 ? "ahead of" : "behind"} ${market.name}.`}
          </strong>{" "}
          All {dollars(data.start)} in it since {day(data.started)} would be {money(market.value)} now.
        </p>
      )}
    </>
  );
}

/** "Buy 3 AAPL at $300.00 or less" */
function words(o: Order): string {
  const size = o.dollars ? `${dollars(o.dollars)} of` : count(o.shares!);
  const limit = o.limit_price ? ` at ${money(o.limit_price)} or ${o.side === "buy" ? "less" : "more"}` : "";
  return `${o.side === "buy" ? "Buy" : "Sell"} ${size} ${o.symbol}${limit}`;
}

function outcome(o: Order, hours: Ticket): { text: string; good: boolean } {
  if (o.status === "filled") {
    const done = o.side === "buy" ? "Bought" : "Sold";
    return { text: `${done} ${count(o.filled!)} ${o.symbol} at ${money(o.price)} a share.`, good: true };
  }
  if (o.status !== "waiting") return { text: `Not done. ${o.reason ?? ""}`, good: false };
  if (o.limit_price) return { text: `Order placed: ${words(o)}. It waits up to 90 days.`, good: true };
  const when = hours.open ? "at the next price" : `at the opening price, ${moment(hours.opens)}`;
  return { text: `Order placed: ${words(o)}. It trades ${when}.`, good: true };
}

function OrderTicket({
  symbol,
  side,
  choose,
  placed,
}: {
  symbol: string | null;
  side: Side;
  choose: (symbol: string | null, side?: Side) => void;
  placed: () => void;
}) {
  const { data: fresh, error, reload } = useApi<Ticket>(symbol ? `/practice/ticket/${symbol}` : null);
  const [last, setLast] = useState<Ticket>();
  const [kind, setKind] = useState<"market" | "limit">("market");
  const [unit, setUnit] = useState<"dollars" | "shares">("dollars");
  const [amount, setAmount] = useState("");
  const [limit, setLimit] = useState("");
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<{ text: string; good: boolean } | null>(null);
  const id = useId();
  useEffect(() => {
    if (fresh) setLast(fresh);
  }, [fresh]);
  // What was typed for one stock must never be sent for another.
  useEffect(() => {
    setAmount("");
    setLimit("");
    setKind("market");
    setResult(null);
  }, [symbol]);
  useEffect(() => setAmount(""), [side]);
  const now = last?.symbol === symbol?.replace(".", "-") ? last : undefined;
  useWhileOpen(now, 15_000, reload);

  const buying = side === "buy";
  const inDollars = buying && kind === "market" && unit === "dollars";
  const size = Number(amount);
  const at = kind === "limit" ? Number(limit) : now ? (buying ? now.buy : now.sell) : 0;
  const ready = size > 0 && at > 0;
  const cost = inDollars ? size : size * at;
  const problem =
    !ready || !now
      ? null
      : buying && cost > now.free + 0.005
        ? `You have ${money(now.free)} to spend.`
        : !buying && size > now.owned + 1e-6
          ? `You have ${count(now.owned)} to sell.`
          : null;

  function all() {
    if (!now) return;
    if (!buying) return setAmount(String(now.owned));
    if (kind === "market") {
      setUnit("dollars");
      setAmount(String(Math.floor(now.free * 100) / 100));
    } else if (at > 0) setAmount(String(Math.floor((now.free / at) * 1e4) / 1e4));
  }

  async function send(e: FormEvent) {
    e.preventDefault();
    if (!now || !ready || problem || busy) return;
    setBusy(true);
    setResult(null);
    const order = {
      symbol: now.symbol,
      side,
      [inDollars ? "dollars" : "shares"]: size,
      ...(kind === "limit" && { limit: at }),
    };
    try {
      const made = await request<Order>("/practice/orders", { method: "POST", body: JSON.stringify(order) });
      setResult(outcome(made, now));
      setAmount("");
    } catch (error) {
      setResult({ text: (error as Error).message, good: false });
    } finally {
      setBusy(false);
      reload();
      placed();
    }
  }

  if (!symbol) {
    return (
      <>
        <h2>Trade</h2>
        <Search label="Company or fund to trade" placeholder="Company or fund" onPick={(s) => choose(s)} />
      </>
    );
  }
  return (
    <>
      <div className="ticket-head">
        <h2>
          <Link to={`/company/${symbol}`}>{symbol}</Link>
        </h2>
        <button type="button" className="link" onClick={() => choose(null)}>
          Choose another
        </button>
      </div>
      {!now ? (
        error ? (
          <Failed message={error} retry={reload} />
        ) : (
          <Loading>Getting the price.</Loading>
        )
      ) : (
        <form onSubmit={send}>
          <div>
            <p>{now.name}</p>
            <p className="quote">
              <strong>{money(now.price)}</strong> <Change value={now.change_pct} />{" "}
              <span className="fine">
                {now.open && Date.now() / 1000 - now.price_time < 43200 ? hour(now.price_time) : moment(now.price_time)}
              </span>
            </p>
          </div>
          <Segments
            label="Buy or sell"
            options={{ buy: "Buy", sell: "Sell" }}
            value={side}
            onChange={(s) => {
              setResult(null);
              choose(symbol, s);
            }}
          />
          <Segments
            label="Price"
            options={{ market: "Market price", limit: "Your limit" }}
            value={kind}
            onChange={(k) => {
              if (inDollars || (buying && unit === "dollars")) setAmount("");
              setKind(k);
              if (k === "limit" && !limit) setLimit(now.price.toFixed(2));
            }}
          />
          {kind === "limit" && (
            <label htmlFor={`${id}-limit`}>
              {buying ? "Pay at most, a share" : "Get at least, a share"}
              <span className="unit">
                <span aria-hidden="true">$</span>
                <input
                  id={`${id}-limit`}
                  type="number"
                  min="0"
                  step="any"
                  required
                  value={limit}
                  onChange={(e) => setLimit(e.target.value)}
                />
              </span>
            </label>
          )}
          <div className="amount">
            <label htmlFor={`${id}-amount`}>{inDollars ? "Amount" : "Shares"}</label>
            {buying && kind === "market" && (
              <button
                type="button"
                className="link"
                onClick={() => {
                  setUnit(inDollars ? "shares" : "dollars");
                  setAmount("");
                }}
              >
                Use {inDollars ? "shares" : "dollars"}
              </button>
            )}
            <span className="unit">
              {inDollars && <span aria-hidden="true">$</span>}
              <input
                id={`${id}-amount`}
                type="number"
                min="0"
                step="any"
                required
                placeholder="0"
                value={amount}
                onChange={(e) => setAmount(e.target.value)}
              />
            </span>
            <span className="fine">
              {buying ? `${money(now.free)} to spend` : `${count(now.owned)} to sell`}
            </span>
            {(buying ? now.free >= 1 : now.owned > 0) && (
              <button type="button" className="link" onClick={all}>
                {buying ? "Use it all" : "Sell all"}
              </button>
            )}
          </div>
          <p className="estimate" aria-live="polite">
            {problem ? (
              <strong className="error">{problem}</strong>
            ) : !ready ? (
              ""
            ) : inDollars ? (
              `About ${count(size / at)} shares at ${money(at)}`
            ) : (
              `${kind === "limit" ? (buying ? "At most" : "At least") : "About"} ${money(cost)}${kind === "market" ? ` at ${money(at)} a share` : ""}`
            )}
          </p>
          <button className="primary" disabled={busy || !ready || !!problem}>
            {busy ? "Placing the order" : `${buying ? "Buy" : "Sell"} ${now.symbol}`}
          </button>
          <p className="fine">
            {!now.open && `The market is closed until ${moment(now.opens)}. `}
            {kind === "limit"
              ? "The order waits up to 90 days for your price."
              : !now.open && "You get the opening price, which can differ from this one."}
          </p>
        </form>
      )}
      <div role="status">{result && <p className={result.good ? "result" : "result error"}>{result.text}</p>}</div>
    </>
  );
}

function Orders({ data, cancel }: { data: Account; cancel: (o: Order) => void }) {
  const failed = data.failed.filter((o) => Date.now() - Date.parse(o.at ?? o.placed) < WEEK);
  if (!data.waiting.length && !failed.length) return null;
  return (
    <section>
      <h2>Orders</h2>
      <ul className="plain orders">
        {data.waiting.map((o) => (
          <li key={o.id}>
            <strong>{words(o)}</strong>
            <span className="fine">
              {o.limit_price
                ? `Waits until ${day(new Date(Date.parse(o.placed) + 90 * 864e5).toISOString())}`
                : data.open
                  ? "Waits for the next price"
                  : "Waits for the opening price"}
            </span>
            <button type="button" className="link" aria-label={`Cancel: ${words(o)}`} onClick={() => cancel(o)}>
              Cancel
            </button>
          </li>
        ))}
        {failed.map((o) => (
          <li key={o.id}>
            <strong>{words(o)}</strong>
            <span className="fine">
              <strong className="error">Not done.</strong> {o.reason}
            </span>
          </li>
        ))}
      </ul>
    </section>
  );
}

export function Practice() {
  const { data: fresh, error, reload } = useApi<Data>("/practice");
  // Keep showing the last result while a new one is worked out.
  const [data, setData] = useState<Data>();
  const [problem, setProblem] = useState<string | null>(null);
  const [params, setParams] = useSearchParams();
  const box = useRef<HTMLDivElement>(null);
  const symbol = params.get("symbol")?.toUpperCase() || null;
  const side: Side = params.get("side") === "sell" ? "sell" : "buy";
  useEffect(() => {
    if (fresh) setData(fresh);
  }, [fresh]);
  useEffect(() => {
    document.title = "Practice portfolio | MMI";
  }, []);
  const account = data?.started ? data : undefined;
  useWhileOpen(account, 60_000, reload);
  // The chart is drawn again only when a value in it has changed.
  const points = JSON.stringify(account?.curve ?? []);
  const curve = useMemo<Account["curve"]>(() => JSON.parse(points), [points]);

  const choose = useCallback(
    (next: string | null, way: Side = "buy") =>
      setParams(next ? { symbol: next, ...(way === "sell" && { side: way }) } : {}, { replace: true }),
    [setParams],
  );

  async function remove(path: string) {
    try {
      await request(path, { method: "DELETE" });
      setProblem(null);
    } catch (e) {
      setProblem((e as Error).message);
    }
    reload();
  }

  return (
    <>
      <header className="page-head">
        <div className="chart-head">
          <h1>Practice portfolio <span className="sure not">pretend money</span> <Help id="practice" /></h1>
          <Kinds />
        </div>
        <p>
          Pretend money, real prices. Nothing here reaches a broker.
          {account && (account.open ? " The market is open." : ` The market is closed until ${moment(account.opens)}.`)}
        </p>
      </header>
      {error && <Failed message={error} retry={reload} />}
      {!data && !error && <GhostRows />}
      {data && !account && <Start done={reload} />}
      {account && (
        <>
          {account.notes.length > 0 && (
            <ul className="notice points">
              {account.notes.map((n) => (
                <li key={n}>{n}</li>
              ))}
            </ul>
          )}
          <div className="desk">
            <div>
              <Standing data={account} />
              <Curve
                curve={curve}
                name={account.market?.name}
                note={`Both lines start with ${dollars(account.start)} on ${day(account.started)}.`}
              />
              <Orders data={account} cancel={(o) => remove(`/practice/orders/${o.id}`)} />
              {account.trades.length === 0 && <Rules />}
            </div>
            <div className="ticket" ref={box}>
              <OrderTicket symbol={symbol} side={side} choose={choose} placed={reload} />
            </div>
          </div>
          {problem && <Failed message={problem} />}
          <Holdings
            rows={account.holdings}
            trade={(s, way) => {
              choose(s, way);
              box.current?.scrollIntoView({ block: "nearest" });
            }}
          />
          <ReallyOwned path="/practice/inside" holdings={account.holdings} />
          <Spread data={account} />
          <Holdings rows={account.sold} sold />
          {account.trades.length > 0 && (
            <>
              <section>
                <h2>Trades</h2>
                <details>
                  <summary>
                    All {account.trades.length} {account.trades.length === 1 ? "trade" : "trades"}
                  </summary>
                  <Trades trades={account.trades} fees={false} />
                </details>
              </section>
              <details>
                <summary>How practice trades work</summary>
                <Rules />
              </details>
            </>
          )}
          <p className="actions">
            <button
              type="button"
              onClick={() => {
                if (confirm("Close this practice portfolio? Its trades are deleted. A backup is made first, which you can restore in Settings."))
                  remove("/practice");
              }}
            >
              Close and start again
            </button>
          </p>
        </>
      )}
    </>
  );
}
