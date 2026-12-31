import { useEffect, useRef } from "react";
import { Link } from "react-router-dom";
import { type Fed, type NextResults, type Upcoming, useApi, type Watchlist } from "../lib/api";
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
    </>
  );
}

const DID = { raised: "raised its rate to", cut: "cut its rate to", kept: "kept its rate at" };

/** The next interest rate decision, and what the last one was. */
function FedLine({ of: f }: { of: Fed }) {
  const { last, missing } = f;
  const [when, url] = missing ? [missing, f.calendar] : [last?.date, last?.url];
  return (
    <li>
      <strong>Fed</strong>
      <span>
        Interest rate decision
        {when && (
          <small className="last-time">
            {!missing && last?.action
              ? `On ${day(when)} the Fed ${DID[last.action]} ${last.low}-${last.high}%. `
              : `The decision of ${day(when)} could not be read yet. `}
            <a href={url} target="_blank" rel="noreferrer">
              {!missing ? "Read the statement" : "See the Fed's website"}
            </a>
          </small>
        )}
      </span>
      <span className="when">
        {f.date ? (
          <>
            <time dateTime={f.date}>{weekday(f.date)}</time>{" "}
            <a className={f.confirmed ? "sure" : "sure not"} href={f.calendar} target="_blank" rel="noreferrer" title="The Fed's calendar">
              {f.confirmed ? "confirmed" : "expected"}
              <span className="hidden">, see the Fed's calendar</span>
            </a>
          </>
        ) : (
          "No date yet"
        )}
      </span>
    </li>
  );
}

const names = (symbols: string[]) => symbols.join(", ");

/** The next Fed decision, and results due in the next 30 days. `checked` changes when the watchlist does. */
export function ComingUp({ checked }: { checked: Watchlist }) {
  const { data, error, reload } = useApi<Upcoming>("/watchlist/upcoming", true);
  const first = useRef(checked);
  useEffect(() => {
    if (first.current !== checked) reload();
    first.current = checked;
  }, [checked]);

  if (error) return <Failed message={`Coming results could not be checked. ${error}`} retry={reload} />;
  if (!data) return checked.stocks.length ? <Loading>Checking when companies report.</Loading> : null;
  const { items, later, unknown, failed, fed } = data;
  const results = items.length > 0 || later || unknown.length > 0 || failed.length > 0;
  if (!results && !fed) return null;
  const old = [...items, ...(later ? [later] : [])].filter((r) => r.old);
  return (
    <section className="since coming" aria-label="Coming up">
      <div className="since-head">
        <h2>Coming up</h2>
      </div>
      {(fed || items.length > 0) && (
        <ul>
          {fed && <FedLine of={fed} />}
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
      )}
      {results && !items.length && (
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
        {results && "Results dates from Yahoo Finance. Expected dates are estimates and often change."}
        {fed?.old && ` The Fed's website was last checked ${moment(fed.checked)}.`}
        {!fed && " The Fed's next decision could not be loaded."}
        {unknown.length > 0 && ` No date yet for ${names(unknown)}.`}
        {failed.length > 0 && ` Could not check ${names(failed)}.`}
        {old.map((r) => ` ${r.symbol} was last checked ${moment(r.checked)}.`)}
      </p>
    </section>
  );
}
