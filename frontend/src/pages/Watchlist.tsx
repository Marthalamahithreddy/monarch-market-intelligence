import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Change, Failed, Loading } from "../components/Bits";
import { Search } from "../components/Search";
import { DEMO } from "../lib/api";
import { compact, day, money } from "../lib/format";
import { useWatchlist } from "../lib/watch";

const SIZES = [2, 3, 5, 10];

export function Watchlist() {
  const { data, error, busy, notify, canNotify, change, reload, setNotify } = useWatchlist();
  const [problem, setProblem] = useState<string | null>(null);
  useEffect(() => {
    document.title = "Watchlist | MMI";
  }, []);
  if (!data) return error ? <Failed message={error} retry={reload} /> : <Loading>Loading your watchlist.</Loading>;

  const { stocks, moves, threshold } = data;
  const big = stocks.filter((s) => s.big);
  const latest = stocks.reduce((a, s) => (s.day && s.day > a ? s.day : a), "");
  return (
    <>
      <header className="page-head">
        <h1>Watchlist</h1>
        <p>
          {latest && `${DEMO ? "Simulated prices, saved on" : "Last trade"} ${day(latest)}. `}
          {stocks.length > 0 &&
            (big.length
              ? `${big.map((s) => s.symbol).join(", ")} moved ${threshold}% or more that day.`
              : `Nothing moved ${threshold}% or more that day.`)}
        </p>
      </header>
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
          : "Prices update every 5 minutes. Notifications arrive only while this app is open in your browser."}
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
                    <td>{money(s.price)}</td>
                    <td>
                      <Change value={s.change_pct} />
                    </td>
                    <td>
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
          <section>
            <h2>Big moves in the last 30 trading days</h2>
            {moves.length === 0 ? (
              <p className="notice">None of these stocks moved {threshold}% or more in a day. Try a smaller size.</p>
            ) : (
              <div className="scroll" tabIndex={0} role="region" aria-label="Big moves">
                <table className="ledger narrow">
                  <thead>
                    <tr>
                      <th scope="col">Company</th>
                      <th scope="col">Date</th>
                      <th scope="col">Move</th>
                      <th scope="col">Price</th>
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
