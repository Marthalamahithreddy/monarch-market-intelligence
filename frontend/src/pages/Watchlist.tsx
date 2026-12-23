import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Change, Failed } from "../components/Bits";
import { ComingUp } from "../components/ComingUp";
import { SinceLastLook } from "../components/SinceLastLook";
import { Search } from "../components/Search";
import { Waiting } from "../components/Skeleton";
import { Spark } from "../components/Spark";
import { DEMO, type Reason } from "../lib/api";
import { compact, day, moment, money, percent } from "../lib/format";
import { useWatchlist } from "../lib/watch";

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
  const { data, events, eventsError, error, busy, notify, canNotify, change, reload, setNotify } = useWatchlist();
  const [problem, setProblem] = useState<string | null>(null);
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

  const { stocks, moves, threshold } = data;
  const big = stocks.filter((s) => s.big);
  const old = stocks.filter((s) => s.old);
  const latest = stocks.reduce((a, s) => (s.day && s.day > a ? s.day : a), "");
  return (
    <>
      <header className="page-head">
        <h1>Watchlist</h1>
        <p>
          {old.length > 0 && (
            <strong className="error">Out of date: {old.map((s) => s.symbol).join(", ")}. </strong>
          )}
          {latest && `${DEMO ? "Simulated prices, saved on" : "Last trade"} ${day(latest)}. `}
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
          label="Add a stock to the watchlist"
          placeholder="Add a stock"
          onPick={async (s) => setProblem(await change(`/watchlist/${s}`, "PUT"))}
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
        {canNotify && (
          <button type="button" aria-pressed={notify} onClick={async () => setProblem(await setNotify(!notify))}>
            {notify ? "Turn off notifications" : "Turn on notifications"}
          </button>
        )}
      </div>
      <p className="fine">
        {DEMO
          ? "This demo keeps your list in this browser. The full app updates prices and can send browser notifications."
          : "Prices update every 5 minutes. Notifications here arrive only while this page is open. For Telegram or email alerts, see the README."}
      </p>
      {problem && <Failed message={problem} />}
      {error && <Failed message={`These prices may be old. ${error}`} retry={reload} />}
      {stocks.length === 0 ? (
        <p className="notice">Your watchlist is empty. Add a stock above to see when it makes a big move.</p>
      ) : (
        <>
          <div className="scroll" tabIndex={0} role="region" aria-label="Watched stocks">
            <table className="ledger">
              <thead>
                <tr>
                  <th scope="col">Company</th>
                  <th scope="col">Price</th>
                  <th scope="col">Day</th>
                  <th scope="col">Past month</th>
                  <th scope="col">Value</th>
                  <th scope="col">Alert</th>
                  <th scope="col">
                    <span className="hidden">Remove</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {stocks.map((s) => (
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
                    <td className="with-spark">
                      <Spark prices={s.month} />
                      <Change value={s.month_pct} digits={1} />
                    </td>
                    <td>{compact(s.market_cap, "$")}</td>
                    <td>{s.price == null ? "No quote" : s.big && <strong className="big">Big move</strong>}</td>
                    <td>
                      <button
                        type="button"
                        className="link quiet"
                        disabled={busy}
                        aria-label={`Remove ${s.symbol}`}
                        onClick={async () => setProblem(await change(`/watchlist/${s.symbol}`, "DELETE"))}
                      >
                        Remove
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {events && events.filings.length > 0 && (
            <section>
              <h2>Important filings in the last two weeks</h2>
              <ul className="plain">
                {events.filings.map((f) => (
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
              {DEMO
                ? "These moves are simulated. The full app also shows the SEC filings and headlines from each day."
                : "The last column shows what else happened between the previous close and that one. It does not mean one caused the other."}
            </p>
            {moves.length === 0 ? (
              <p className="notice">None of these stocks moved {threshold}% or more in a day. Try a smaller size.</p>
            ) : (
              <div className="scroll" tabIndex={0} role="region" aria-label="Big moves">
                <table className={DEMO ? "ledger narrow" : "ledger tall"}>
                  <thead>
                    <tr>
                      <th scope="col">Company</th>
                      <th scope="col">Date</th>
                      <th scope="col">Move</th>
                      <th scope="col">Price</th>
                      {!DEMO && (
                        <th scope="col" className="wide">
                          Also that day
                        </th>
                      )}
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
                        {!DEMO && (
                          <td className="wide">
                            {events?.reasons[`${m.symbol} ${m.date}`] ? (
                              <SameDay reason={events.reasons[`${m.symbol} ${m.date}`]} />
                            ) : eventsError ? (
                              "Could not be checked."
                            ) : (
                              "Checking filings."
                            )}
                          </td>
                        )}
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
