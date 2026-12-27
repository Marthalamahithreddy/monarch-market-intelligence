import { useState } from "react";
import { Link } from "react-router-dom";
import type { LastDay as Day } from "../lib/api";
import { called, isShare } from "../lib/assets";
import { percent, weekday } from "../lib/format";
import { Change } from "./Bits";
import { Help } from "./Help";
import { dollars, Gain } from "./Owned";

const FEW = 6;
const list = new Intl.ListFormat("en-US");

/** "an S&P 500 fund rose 0.5%", as a judgement of the day */
function next({ pct, market }: Day): string | null {
  if (!market) return null;
  const gap = pct - market.pct;
  const moved = Math.abs(market.pct) < 0.005 ? "did not move" : `${market.pct > 0 ? "rose" : "fell"} ${percent(Math.abs(market.pct), 2)}`;
  if (Math.abs(gap) < 0.05) return `That is about the same as ${market.name}, which ${moved}.`;
  return `That is ${gap > 0 ? "better" : "worse"} than ${market.name}, which ${moved}.`;
}

/** What each holding gained or lost on the last trading day. */
export function LastDay({ of }: { of: Day }) {
  const [all, setAll] = useState(false);
  const most = Math.max(...of.rows.map((r) => Math.abs(r.change))) || 1;
  const other = of.rows.filter((r) => r.day !== of.day);
  return (
    <section>
      <h2>
        {of.now ? "Today" : weekday(of.day)} <Help id="today" />
      </h2>
      <p className="prose">
        Your investments {of.change < 0 ? "lost" : "gained"} <strong>{dollars(Math.abs(of.change))}</strong>, or {percent(Math.abs(of.pct), 2)}. {next(of)}
      </p>
      {of.rows.length > 1 && (
        <ul className="shares moves">
          {of.rows.slice(0, all ? undefined : FEW).map((r) => (
            <li key={r.symbol}>
              <span title={r.name}>{isShare(r.symbol) ? <Link to={`/company/${r.symbol}`}>{r.symbol}</Link> : called(r.symbol)}</span>
              <span className="both-ways" aria-hidden="true">
                <i className={r.change < 0 ? "down" : "up"} style={{ width: `${(50 * Math.abs(r.change)) / most}%` }} />
              </span>
              <Gain value={r.change} />
              <Change value={r.pct} />
            </li>
          ))}
        </ul>
      )}
      {of.rows.length > FEW && (
        <p className="actions more-moves">
          <button type="button" className="link" onClick={() => setAll(!all)}>
            {all ? "Show fewer" : `Show all ${of.rows.length}`}
          </button>
        </p>
      )}
      {(other.length > 0 || of.late.length > 0) && (
        <p className="fine">
          {other.length > 0 && `${list.format(other.map((r) => called(r.symbol)))} also ${other.length === 1 ? "trades" : "trade"} at other times, so that change is from ${weekday(other[0].day)}. `}
          {of.late.length > 0 && `Not counted, because the day's price has not arrived yet: ${list.format(of.late)}. A mutual fund gets its price in the evening.`}
        </p>
      )}
    </section>
  );
}
