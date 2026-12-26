import { useState } from "react";
import { type Earnings, type NextResults, useApi } from "../lib/api";
import { day, moment, percent } from "../lib/format";
import { Change, Failed, Loading } from "./Bits";
import { ResultsDate } from "./ComingUp";
import { Forecasts } from "./Forecasts";
import { Help } from "./Help";

function Next({ of: r }: { of: NextResults }) {
  if (!r.date) return <p className="next-results">No date is known yet for the next results.</p>;
  return (
    <p className="next-results">
      Next results: <ResultsDate of={r} full />
      {r.old && <span className="fine">Last checked {moment(r.checked)}.</span>}
    </p>
  );
}

const FIRST = 8; // results shown before someone asks for more

/** What the price did after past results. The wording must not suggest that it will happen again. */
export function AfterEarnings({ symbol }: { symbol: string }) {
  const { data, error, reload } = useApi<Earnings>(`/company/${symbol}/earnings`);
  const next = useApi<NextResults>(`/company/${symbol}/upcoming`);
  const [all, setAll] = useState(false);
  const none = data && !data.reports.length;
  if (none && !next.data?.date) return null; // a fund has no results
  return (
    <section>
      <h2 data-part="After earnings">After earnings <Help id="after-earnings" /></h2>
      {next.data && !next.data.fund && <Next of={next.data} />}
      {next.error && <p className="next-results">{next.error}</p>}
      {error ? (
        <Failed message={error} retry={reload} />
      ) : !data ? (
        <Loading>Matching past results with prices.</Loading>
      ) : none ? (
        <p>No past results to show yet.</p>
      ) : (
        <>
          <p className="prose">
            The stock rose the day after {data.rose} of its last {data.reports.length} results.
            {data.typical != null && ` The typical move that day was ${percent(data.typical)}, up or down.`}
          </p>
          <Forecasts rows={data.forecasts} />
          <div className="scroll" tabIndex={0} role="region" aria-label="Moves after results">
            <table className="ledger narrow">
              <thead>
                <tr>
                  <th scope="col">Results on</th>
                  <th scope="col">Next day</th>
                  <th scope="col">S&amp;P 500</th>
                  <th scope="col">Month after</th>
                  <th scope="col">S&amp;P 500</th>
                </tr>
              </thead>
              <tbody>
                {data.reports.slice(0, all ? undefined : FIRST).map((r) => (
                  <tr key={r.at}>
                    <th scope="row">
                      {r.url ? (
                        <a href={r.url} target="_blank" rel="noreferrer">
                          {day(r.at)}
                        </a>
                      ) : (
                        day(r.at)
                      )}
                    </th>
                    <td>
                      <Change value={r.day} digits={1} />
                    </td>
                    <td>{percent(r.market_day, 1, true)}</td>
                    <td>{r.month == null ? "Not over yet" : <Change value={r.month} digits={1} />}</td>
                    <td>{percent(r.market_month, 1, true)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {data.reports.length > FIRST && (
            <p className="actions">
              <button type="button" aria-expanded={all} onClick={() => setAll(!all)}>
                {all ? `Show the last ${FIRST}` : `Show all ${data.reports.length}, back to ${data.reports.at(-1)!.at.slice(0, 4)}`}
              </button>
            </p>
          )}
          <p className="fine">
            Next day is from the last close before the results to the first close after them. Month after runs 21 trading days
            from the same start. The S&amp;P 500 is measured by {data.market}, over the same days. Dividends are not included.
            Past moves do not predict the next one.
          </p>
        </>
      )}
    </section>
  );
}
