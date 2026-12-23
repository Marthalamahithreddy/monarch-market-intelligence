import { useEffect, useRef } from "react";
import { Link } from "react-router-dom";
import { DEMO, type NextResults, type Upcoming, useApi, type Watchlist } from "../lib/api";
import { day, moment, weekday } from "../lib/format";
import { Failed, Loading } from "./Bits";

const HOURS = { before: ", before the market opens", after: ", after the market closes" };

/** The day, and how sure it is, which opens the source. An expected date never shows an hour. */
export function ResultsDate({ of: r, full = false }: { of: NextResults; full?: boolean }) {
  const sure = r.confirmed ? "confirmed" : "expected";
  const look = r.confirmed ? "sure" : "sure not";
  return (
    <>
      <time dateTime={r.date!}>
        {full ? day(r.date!) : weekday(r.date!)}
        {r.confirmed && r.time && HOURS[r.time]}
      </time>{" "}
      {DEMO ? (
        <span className={look}>{sure}</span> // a made-up date has no source
      ) : (
        <a
          className={look}
          href={`https://finance.yahoo.com/quote/${encodeURIComponent(r.symbol)}/`}
          target="_blank"
          rel="noreferrer"
          title={`${r.symbol} on Yahoo Finance`}
        >
          {sure}
          <span className="hidden">, see {r.symbol} on Yahoo Finance</span>
        </a>
      )}
    </>
  );
}

const names = (symbols: string[]) => symbols.join(", ");

/** Results due in the next 30 days. `checked` changes when the watchlist does. */
export function ComingUp({ checked }: { checked: Watchlist }) {
  const { data, error, reload } = useApi<Upcoming>("/watchlist/upcoming");
  const first = useRef(checked);
  useEffect(() => {
    if (first.current !== checked) reload();
    first.current = checked;
  }, [checked]);

  if (error) return <Failed message={`Coming results could not be checked. ${error}`} retry={reload} />;
  if (!data) return checked.stocks.length ? <Loading>Checking when companies report.</Loading> : null;
  const { items, later, unknown, failed } = data;
  if (!items.length && !later && !unknown.length && !failed.length) return null;
  const old = [...items, ...(later ? [later] : [])].filter((r) => r.old);
  return (
    <section className="since coming" aria-label="Coming up">
      <div className="since-head">
        <h2>{DEMO ? "Coming up (sample dates)" : "Coming up"}</h2>
      </div>
      {items.length > 0 ? (
        <ul>
          {items.map((r) => (
            <li key={r.symbol}>
              <Link to={`/company/${r.symbol}`}>
                <strong>{r.symbol}</strong>
              </Link>
              <span>{r.name}</span>
              <span className="when">
                <ResultsDate of={r} />
              </span>
            </li>
          ))}
        </ul>
      ) : (
        <p>
          No results known for the next 30 days.
          {later && (
            <>
              {" "}
              Next is <Link to={`/company/${later.symbol}`}>{later.symbol}</Link> on <ResultsDate of={later} full />
            </>
          )}
        </p>
      )}
      <p className="fine">
        {DEMO
          ? "These dates are made up to show how the list works. The full app shows real ones."
          : "Results dates from Yahoo Finance. Expected dates are estimates and often change."}
        {unknown.length > 0 && ` No date yet for ${names(unknown)}.`}
        {failed.length > 0 && ` Could not check ${names(failed)}.`}
        {old.map((r) => ` ${r.symbol} was last checked ${moment(r.checked)}.`)}
      </p>
    </section>
  );
}
