import { useMemo } from "react";
import { Link } from "react-router-dom";
import { type Account, type Holding, type Order, type Portfolio as Data, type Trade } from "../lib/api";
import { called, isShare } from "../lib/assets";
import { day, moment, money, number, percent } from "../lib/format";
import { DOTS, isHidden } from "../lib/hide";
import { AlertMark } from "./AlertMark";
import { Change } from "./Bits";
import { LineChart, type Series } from "./LineChart";
import { Help } from "./Help";

/* What the real portfolio and the practice one share, so they look and count the same. */

const FUNDS = "Funds and other";
/** Whole dollars, or cents for small amounts, where they matter. */
const digits = (value: number) => (value && Math.abs(value) < 100 ? 2 : 0);
export const dollars = (value: number) => (isHidden() ? `$${DOTS}` : `$${number(value, digits(value))}`);
/** Always with cents. For an amount of the user's own. A price is `money`, and never hidden. */
export const cents = (value: number) => (isHidden() ? `$${DOTS}` : money(value));
const signedDollars = (value: number) => `${value > 0 ? "+" : value < 0 ? "\u2212" : ""}${dollars(Math.abs(value))}`;
/** Parts of a bitcoin need more digits than parts of a share. */
export const count = (value: number) =>
  isHidden() ? DOTS : value.toLocaleString("en-US", { maximumFractionDigits: Math.abs(value) < 1 ? 8 : 4 });

/** "stop loss $90.00 and target $120.00" */
export const guardWords = (stop: number | null, target: number | null) =>
  [stop && `stop loss ${money(stop)}`, target && `target ${money(target)}`].filter(Boolean).join(" and ");

/** "Buy 3 AAPL at $300.00 or less", or "Sell 3 AAPL if it falls to $90.00 or rises to $120.00" */
export function orderWords(o: Order): string {
  const size = o.dollars ? `${dollars(o.dollars)} of` : count(o.shares!);
  if (o.stop_price)
    return `Sell ${size} ${o.symbol} if it falls to ${money(o.stop_price)}${o.limit_price ? ` or rises to ${money(o.limit_price)}` : ""}`;
  const limit = o.limit_price ? ` at ${money(o.limit_price)} or ${o.side === "buy" ? "less" : "more"}` : "";
  return `${o.side === "buy" ? "Buy" : "Sell"} ${size} ${o.symbol}${limit}`;
}

export function Gain({ value }: { value: number }) {
  const side = Math.abs(value) < 0.005 ? "flat" : value > 0 ? "up" : "down";
  return <span className={`change ${side}`}>{side === "flat" ? "$0" : signedDollars(value)}</span>;
}

export function Curve({
  curve,
  name,
  note,
  mine: label = "Your portfolio",
}: {
  curve: Data["curve"];
  name?: string;
  note?: string;
  mine?: string;
}) {
  const series = useMemo<Series[]>(() => {
    const mine: Series = {
      name: label,
      color: "--main-line",
      points: curve.map((p) => ({ date: p.date, value: p.value })),
    };
    const fund: Series = {
      name: `Same money in ${name}`,
      color: "--second",
      points: curve.map((p) => ({ date: p.date, value: p.market })),
    };
    return curve.some((p) => p.market != null) ? [fund, mine] : [mine];
  }, [curve, name, label]);
  if (curve.length < 2) return null;
  return (
    <section>
      <LineChart label="Value" series={series} format={dollars} height={300} />
      <p className="fine">{note ?? "Adding or taking out money moves both lines."}</p>
    </section>
  );
}

const STOCK = 20; // percent of the money in one company
const SECTOR = 50;
const FEW = 5;
/** Not a kind of business */
const APART = [FUNDS, "Cash", "Crypto", "Gold", "Unknown"];

/** What a careful friend would point out. Nothing is shown when there is nothing to say. */
function Worth({ data, warnings }: { data: Pick<Data, "holdings" | "sectors">; warnings?: string[] }) {
  const shares = data.holdings.filter((h) => h.kind === "share");
  const alone = shares.filter((h) => h.sector !== FUNDS);
  const large = alone.filter((h) => (h.weight ?? 0) >= STOCK);
  const sector = data.sectors.find((s) => s.weight >= SECTOR && !APART.includes(s.name));
  const out = [...(warnings ?? [])];
  if (!warnings && large.length)
    out.push(
      `${large.map((h) => h.symbol).join(" and ")} ${large.length === 1 ? "is" : "are each"} more than a fifth of your money. Trouble at one company would hurt the whole portfolio.`,
    );
  if (sector) out.push(`${percent(sector.weight, 0)} is in ${sector.name}. Companies in the same business tend to fall together.`);
  if (alone.length && alone.length === shares.length && alone.length < FEW)
    out.push(`You own ${alone.length === 1 ? "one company" : `${alone.length} companies`} and no fund. A fund of the whole market is the simplest way to spread money.`);
  if (!out.length) return null;
  return (
    <ul className="marks worth">
      {out.map((o) => (
        <li key={o}>{o}</li>
      ))}
    </ul>
  );
}

/** `warnings` about large holdings replace its own, when more than the shares is known. */
export function Spread({ data, warnings }: { data: Pick<Data, "holdings" | "sectors">; warnings?: string[] }) {
  const top = data.holdings[0];
  if (top?.weight == null) return null;
  return (
    <section>
      <h2>How spread out it is <Help id="spread" /></h2>
      <p className="prose">
        {data.sectors.length === 1 && data.holdings.length === 1
          ? `Everything is in ${called(top.symbol)}.`
          : `${called(top.symbol)} is your largest holding, at ${percent(top.weight, 0)}. If it fell by half, the whole portfolio would lose ${percent(top.weight / 2, 0)}.`}
      </p>
      <Worth data={data} warnings={warnings} />
      <ul className="shares">
        {data.sectors.map((s) => (
          <li key={s.name}>
            <span>{s.name}</span>
            <i style={{ width: `${s.weight}%` }} />
            <span>{percent(s.weight, 0)}</span>
          </li>
        ))}
      </ul>
      {data.sectors.some((s) => s.name === FUNDS) && (
        <p className="fine">A fund counts under "Funds and other", although it already holds many companies.</p>
      )}
    </section>
  );
}

export function Holdings({
  rows,
  sold,
  real,
  trade,
  leave,
}: {
  rows: Holding[];
  sold?: boolean;
  /** Gains and dividends are after inflation. */
  real?: boolean;
  /** Adds buttons to trade each one, in place of its dividends, so the table still fits. */
  trade?: (symbol: string, side: Trade["side"]) => void;
  /** Adds a button to sell or remove each one. */
  leave?: (of: Holding) => void;
}) {
  if (!rows.length) return null;
  return (
    <section>
      <h2>{sold ? "Sold completely" : "What you own"}</h2>
      {real && <p className="fine">Gains and dividends are after inflation.</p>}
      <div className="scroll" tabIndex={0} role="region" aria-label={sold ? "Sold stocks" : "Stocks you own"}>
        <table className={sold ? "ledger narrow" : leave ? "ledger full-row" : "ledger"}>
          <thead>
            <tr>
              <th scope="col">Name</th>
              {(trade || leave) && (
                <th scope="col">
                  <span className="hidden">{trade ? "Trade" : sold ? "Remove" : "Sell or remove"}</span>
                </th>
              )}
              {!sold && (
                <>
                  <th scope="col">Value</th>
                  <th scope="col">Share of total</th>
                  <th scope="col">Shares</th>
                  <th scope="col">Average cost</th>
                  <th scope="col">Price</th>
                  <th scope="col">Day</th>
                </>
              )}
              {!trade && <th scope="col">Dividends</th>}
              <th scope="col">Gain</th>
              <th scope="col">Gain, %</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((h) => (
              <tr key={h.symbol}>
                <th scope="row" className={h.left ? "full-name" : undefined}>
                  {h.left ? (
                    <>
                      <strong>{h.symbol}</strong> No longer trades
                    </>
                  ) : isShare(h.symbol) ? (
                    <Link to={`/company/${h.symbol}`}>
                      <strong>{h.symbol}</strong> {h.name}
                    </Link>
                  ) : (
                    <strong>{h.name}</strong>
                  )}
                  {!sold && !h.left && <AlertMark symbol={h.symbol} />}
                </th>
                {trade && (
                  <td className="deals">
                    {(["buy", "sell"] as const).map((side) => (
                      <button
                        key={side}
                        type="button"
                        className="link"
                        aria-label={`${side === "buy" ? "Buy more" : "Sell"} ${h.symbol}`}
                        onClick={() => trade(h.symbol, side)}
                      >
                        {side === "buy" ? "Buy" : "Sell"}
                      </button>
                    ))}
                  </td>
                )}
                {leave && (
                  <td className="deals">
                    <button
                      type="button"
                      className="link quiet"
                      aria-label={`${sold ? "Remove" : "Sell or remove"} ${called(h.symbol)}`}
                      onClick={() => leave(h)}
                    >
                      {sold ? "Remove" : "Sell or remove"}
                    </button>
                  </td>
                )}
                {!sold && (
                  <>
                    <td>{dollars(h.value)}</td>
                    <td>{percent(h.weight, 0)}</td>
                    <td>{count(h.shares)}</td>
                    <td>{money(h.average_cost)}</td>
                    <td title={h.price_source ? `${moment(h.price_time)}, ${h.price_source}` : moment(h.price_time)}>
                      {money(h.price)}
                      {h.old && <strong className="error"> old</strong>}
                    </td>
                    <td>
                      <Change value={h.change_pct} />
                    </td>
                  </>
                )}
                {!trade && <td>{dollars(h.dividends)}</td>}
                <td>
                  <Gain value={h.gain} />
                </td>
                <td>
                  <Change value={h.gain_pct} digits={1} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

export function Trades({
  trades,
  remove,
  fees = true,
  accounts = [],
}: {
  trades: (Omit<Trade, "id"> & { id?: number })[];
  remove?: (t: Trade) => void;
  fees?: boolean;
  /** Names each trade's account, if there is more than one. */
  accounts?: Account[];
}) {
  return (
    <div className="scroll" tabIndex={0} role="region" aria-label="Trades">
      <table className="ledger narrow">
        <thead>
          <tr>
            <th scope="col">Date</th>
            <th scope="col">Trade</th>
            <th scope="col">Shares</th>
            <th scope="col">Price</th>
            {fees && <th scope="col">Fee</th>}
            {accounts.length > 1 && <th scope="col">Account</th>}
            {remove && (
              <th scope="col">
                <span className="hidden">Delete</span>
              </th>
            )}
          </tr>
        </thead>
        <tbody>
          {trades.map((t, i) => (
            <tr key={t.id ?? i}>
              <th scope="row">{day(t.day)}</th>
              <td>
                {t.source ? "Received" : t.side === "buy" ? "Bought" : "Sold"} <strong>{called(t.symbol)}</strong>
                {t.source && ` from ${t.source}`}
              </td>
              <td>{count(t.shares)}</td>
              <td>{money(t.price)}</td>
              {fees && <td>{cents(t.fee)}</td>}
              {accounts.length > 1 && <td>{accounts.find((a) => a.id === t.account)?.name}</td>}
              {remove && (
                <td>
                  <button
                    type="button"
                    className="link quiet"
                    aria-label={`Delete the ${called(t.symbol)} trade of ${day(t.day)}`}
                    onClick={() => remove(t as Trade)}
                  >
                    Delete
                  </button>
                </td>
              )}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
