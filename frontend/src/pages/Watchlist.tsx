import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { AlertMark } from "../components/AlertMark";
import { Change, Failed } from "../components/Bits";
import { ComingUp } from "../components/ComingUp";
import { GroupBar, InGroups } from "../components/Groups";
import { NotifyButton } from "../components/NotifyButton";
import { ReportChanges } from "../components/ReportChanges";
import { SinceLastLook } from "../components/SinceLastLook";
import { Search } from "../components/Search";
import { Waiting } from "../components/Skeleton";
import { Spark } from "../components/Spark";
import type { Reason } from "../lib/api";
import { compact, day, moment, money, percent } from "../lib/format";
import { useWatchlist } from "../lib/watch";
import { Help } from "../components/Help";

const SIZES = [2, 3, 5, 10];

/** Facts from the same day. The wording must not claim that they caused the move. */
function SameDay({ reason }: { reason: Reason }) {
  return (
    <ul className="same-day">
      {reason.filings === null ? (
        <li>SEC filings could not be checked.</li>
      ) : reason.filings.length === 0 ? (
        <li>No SEC filing.</li>
      ) : (
        reason.filings.map((f) => (
          <li key={f.id}>
            Filed:{" "}
            <a href={f.url} target="_blank" rel="noreferrer">
              {f.events.join("; ")}
            </a>
          </li>
        ))
      )}
      {reason.news.slice(0, 2).map((n) => (
        <li key={n.url}>
          Headline:{" "}
          <a href={n.url} target="_blank" rel="noreferrer">
            {n.title}
          </a>
        </li>
      ))}
      {reason.market_pct != null && (
        <li>
          Typical S&amp;P 500 stock: {percent(reason.market_pct, 1, true)}
          {reason.sector_pct != null && `. ${reason.sector}: ${percent(reason.sector_pct, 1, true)}`}
        </li>
      )}
    </ul>
  );
}

export function Watchlist() {
  const { data, events, eventsError, error, busy, change, reload, remove } = useWatchlist();
  const [problem, setProblem] = useState<string | null>(null);
  const [search, setSearch] = useSearchParams();
  useEffect(() => {
    document.title = "Watchlist | MMI";
  }, []);
  if (!data) {
    return error ? (
      <Failed message={error} retry={reload} />
    ) : (
      <Waiting heading="Watchlist" note="Loading prices for your stocks." />
    );
  }

  const { stocks, threshold, groups } = data;
  // Up to the empty notice, everything is about the whole list. Below it, only the chosen group counts.
  const group = groups.find((g) => String(g.id) === search.get("group"));
  const inside = (symbol: string) => !group || group.symbols.includes(symbol);
  const shown = stocks.filter((s) => inside(s.symbol));
  const moves = data.moves.filter((m) => inside(m.symbol));
  const filings = events?.filings.filter((f) => inside(f.symbol)) ?? [];
  const big = stocks.filter((s) => s.big);
  const old = stocks.filter((s) => s.old);
  const latest = stocks.reduce((a, s) => (s.day && s.day > a ? s.day : a), "");
  return (
    <>
      <header className="page-head">
        <h1>Watchlist <Help id="watchlist" /></h1>
        <p>
          {old.length > 0 && (
            <strong className="error">Out of date: {old.map((s) => s.symbol).join(", ")}. </strong>
          )}
          {latest && `Last trade ${day(latest)}. `}
          {stocks.length > 0 &&
            (big.length
              ? `${big.map((s) => s.symbol).join(", ")} moved ${threshold}% or more that day.`
              : `Nothing moved ${threshold}% or more that day.`)}
        </p>
      </header>
      <SinceLastLook checked={data} />
      <ComingUp checked={data} />
      <div className="picker">
        <Search
          label={group ? `Add a stock to ${group.name}` : "Add a stock to the watchlist"}
          placeholder={group ? `Add to ${group.name}` : "Add a stock"}
          onPick={async (s) => setProblem(await change(group ? `/groups/${group.id}/${s}` : `/watchlist/${s}`, "PUT"))}
        />
        <label>
          Alert me at{" "}
          <select
            value={threshold}
            disabled={busy}
            onChange={async (e) => setProblem(await change("/watchlist", "PUT", { threshold: Number(e.target.value) }))}
          >
            {[...new Set([...SIZES, threshold])]
              .sort((a, b) => a - b)
              .map((n) => (
                <option key={n} value={n}>
                  {n}% moves
                </option>
              ))}
          </select>
        </label>
        <NotifyButton failed={setProblem} />
        <Link to="/alerts">Set a price alert</Link>
      </div>
      <p className="fine">
        Prices update every 5 minutes. Notifications here arrive only while this page is open. For Telegram or email alerts, see the
        README.
      </p>
      {problem && <Failed message={problem} />}
      {error && <Failed message={`These prices may be old. ${error}`} retry={reload} />}
      {(stocks.length > 0 || groups.length > 0) && (
        <GroupBar groups={groups} all={stocks.length} chosen={group} choose={(id) => setSearch(id == null ? {} : { group: String(id) }, { replace: true })} />
      )}
      {shown.length === 0 ? (
        <p className="notice">
          {group
            ? "This group is empty. Add a stock above, or choose All and press Add beside a stock you already follow."
            : "Your watchlist is empty. Add a stock above to see when it makes a big move."}
        </p>
      ) : (
        <>
          <div className="scroll" tabIndex={0} role="region" aria-label="Watched stocks">
            <table className="ledger">
              <thead>
                <tr>
                  <th scope="col">Company</th>
                  <th scope="col">Price</th>
                  <th scope="col">Day</th>
                  <th scope="col">Alert</th>
                  <th scope="col">Past month</th>
                  <th scope="col">Value</th>
                  {groups.length > 0 && <th scope="col">Groups</th>}
                  <th scope="col">
                    <span className="hidden">Remove</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {shown.map((s) => (
                  <tr key={s.symbol}>
                    <th scope="row">
                      <Link to={`/company/${s.symbol}`}>
                        <strong>{s.symbol}</strong> {s.name}
                      </Link>
                    </th>
                    <td title={s.price_time ? `${moment(s.price_time)}, ${s.price_source}` : undefined}>{money(s.price)}</td>
                    <td>
                      <Change value={s.change_pct} />
                    </td>
                    <td>
                      {s.price == null ? (s.gone ? "No longer trades" : "No quote") : s.big && <strong className="big">Big move</strong>} <AlertMark symbol={s.symbol} always />
                    </td>
                    <td className="with-spark">
                      <Spark prices={s.month} />
                      <Change value={s.month_pct} digits={1} />
                    </td>
                    <td>{compact(s.market_cap, "$")}</td>
                    {groups.length > 0 && (
                      <td>
                        <InGroups symbol={s.symbol} groups={groups} />
                      </td>
                    )}
                    <td>
                      <button
                        type="button"
                        className="link quiet"
                        disabled={busy}
                        aria-label={`Remove ${s.symbol}`}
                        onClick={async () => setProblem(await remove(s.symbol))}
                      >
                        Remove
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <ReportChanges symbols={shown.filter((s) => !s.fund).map((s) => s.symbol)} />
          {filings.length > 0 && (
            <section>
              <h2>Important filings in the last two weeks</h2>
              <ul className="plain">
                {filings.map((f) => (
                  <li key={f.id}>
                    <strong>{f.symbol}</strong>{" "}
                    <a href={f.url} target="_blank" rel="noreferrer">
                      {f.events.join("; ")}
                    </a>{" "}
                    <span className="fine">{moment(f.accepted)}</span>
                    {f.form !== "8-K" && (
                      <>
                        {" "}
                        <Link to={`/changes/${f.symbol}`}>See what changed</Link>
                      </>
                    )}
                  </li>
                ))}
              </ul>
            </section>
          )}
          <section>
            <h2>Big moves in the last 30 trading days</h2>
            <p className="fine">
              The last column shows what else happened between the previous close and that one. It does not mean one caused the other.
            </p>
            {moves.length === 0 ? (
              <p className="notice">None of these stocks moved {threshold}% or more in a day. Try a smaller size.</p>
            ) : (
              <div className="scroll" tabIndex={0} role="region" aria-label="Big moves">
                <table className="ledger tall">
                  <thead>
                    <tr>
                      <th scope="col">Company</th>
                      <th scope="col">Date</th>
                      <th scope="col">Move</th>
                      <th scope="col">Price</th>
                      <th scope="col" className="wide">
                        Also that day
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {moves.map((m) => (
                      <tr key={m.symbol + m.date}>
                        <th scope="row">
                          <Link to={`/company/${m.symbol}`}>
                            <strong>{m.symbol}</strong> {m.name}
                          </Link>
                        </th>
                        <td>{day(m.date)}</td>
                        <td>
                          <Change value={m.change_pct} />
                        </td>
                        <td>{money(m.close)}</td>
                        <td className="wide">
                          {events?.reasons[`${m.symbol} ${m.date}`] ? (
                            <SameDay reason={events.reasons[`${m.symbol} ${m.date}`]} />
                          ) : eventsError ? (
                            "Could not be checked."
                          ) : (
                            "Checking filings."
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        </>
      )}
    </>
  );
}
