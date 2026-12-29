import { lazy, Suspense, useLayoutEffect, useRef, useState } from "react";
import { type Financials, type Line, useApi, type Year } from "../lib/api";
import { day, LINES, lineValue } from "../lib/format";
import { Change, Failed, Loading } from "./Bits";
import { DebtDue } from "./DebtDue";
import { Help } from "./Help";
import { SalesParts } from "./SalesParts";
import { AllYears, YearBars, yearsOf } from "./YearBars";

const BARS: Line[] = ["revenue", "free_cash_flow", "gross_margin", "operating_margin", "return_on_equity", "shares"];
const TABLE: Line[] = [
  "revenue",
  "revenue_growth",
  "gross_profit",
  "gross_margin",
  "operating_income",
  "operating_margin",
  "net_income",
  "net_margin",
  "eps",
  "operating_cash_flow",
  "capex",
  "free_cash_flow",
  "dividends_paid",
  "assets",
  "liabilities",
  "equity",
  "return_on_equity",
  "cash",
  "debt",
  "shares",
];
/** The website holds no prices, so it has no valuation, and is built without this and its chart code. */
const Valuation =
  import.meta.env.MODE === "site" ? () => null : lazy(() => import("./Valuation").then((m) => ({ default: m.Valuation })));

function YearTable({ years, linked, currency }: { years: Year[]; linked: boolean; currency: string | null }) {
  const box = useRef<HTMLDivElement>(null);
  // The latest year is on the right, and matters most.
  useLayoutEffect(() => {
    box.current!.scrollLeft = box.current!.scrollWidth;
  }, [years.length]);
  return (
    <>
      <div ref={box} className="scroll" tabIndex={0} role="region" aria-label="Financials by year">
        <table className="ledger">
          <thead>
            <tr>
              <th scope="col">Year ending</th>
              {years.map((y) => (
                <th key={y.period_end} scope="col">
                  {day(y.period_end, "month")}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {TABLE.map((line) => (
              <tr key={line}>
                <th scope="row">{LINES[line].label}</th>
                {years.map((y) => {
                  const text = lineValue(line, y[line]);
                  const url = y.sources[line];
                  return (
                    <td key={y.period_end}>
                      {url && y[line] != null ? (
                        <a href={url} target="_blank" rel="noreferrer">
                          {text}
                        </a>
                      ) : (
                        text
                      )}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="fine">
        {currency && `Amounts are in ${currency}. `}
        {linked
          ? "Underlined numbers open the SEC filing they come from. Percentages are calculated from those numbers. Debt leaves out most leases. Share counts and earnings per share are adjusted for later stock splits."
          : "Source: Yahoo Finance. Percentages are calculated from these numbers."}
      </p>
    </>
  );
}

/** What the company reported: all the years there are or the last ten, the latest quarter and recent filings. */
export function Numbers({ symbol, currency }: { symbol: string; currency: string | null }) {
  const { data, error, reload } = useApi<Financials>(`/company/${symbol}/financials`);
  const [all, setAll] = useState(true);
  if (error) return <Failed message={error} retry={reload} />;
  if (!data) return <Loading>Reading annual reports.</Loading>;
  const years = yearsOf(data, all);
  return (
    <>
      <section>
        <h2 data-part="Financials">{years.length} years of financials <Help id="financials" /></h2>
        {data.note && <p className="notice">{data.note}</p>}
        <AllYears all={all} most={yearsOf(data, true).length} shown={data.annual.length} onChange={setAll} />
        <div className="bar-grid">
          {BARS.map((line) => (
            <YearBars key={line} line={line} years={years} />
          ))}
        </div>
        <YearTable years={years} linked={data.source === "sec"} currency={currency} />
      </section>
      {data.source === "sec" && <SalesParts symbol={symbol} currency={currency} />}
      {data.debt_due && <DebtDue of={data.debt_due} />}
      {data.valuation.length > 0 && (
        <Suspense fallback={null}>
          <Valuation points={data.valuation} />
        </Suspense>
      )}
      {data.quarter && (
        <section>
          <h2 data-part="Latest quarter">Latest quarterly report <Help id="financials" /></h2>
          <div className="scroll" tabIndex={0} role="region" aria-label="Latest quarter">
            <table className="ledger narrow">
              <thead>
                <tr>
                  <th scope="col">Three months</th>
                  <th scope="col">A year earlier</th>
                  <th scope="col">Now</th>
                  <th scope="col">Change</th>
                </tr>
              </thead>
              <tbody>
                {data.quarter.lines.map((l) => (
                  <tr key={l.line}>
                    <th scope="row">{LINES[l.line].label}</th>
                    <td>{lineValue(l.line, l.year_ago)}</td>
                    <td>
                      <strong>{lineValue(l.line, l.now)}</strong>
                    </td>
                    {/* A percentage means nothing when the earlier figure was a loss. */}
                    <td>
                      <Change value={l.year_ago != null && l.year_ago > 0 ? (l.now / l.year_ago - 1) * 100 : null} digits={0} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="fine">
            Three months to {day(data.quarter.period_end)}.{" "}
            {data.quarter.url && (
              <a href={data.quarter.url} target="_blank" rel="noreferrer">
                Open the filing
              </a>
            )}
          </p>
        </section>
      )}
      {data.filings.length > 0 && (
        <section>
          <h2 data-part="Filings">Recent filings <Help id="filings" /></h2>
          <ul className="plain">
            {data.filings.map((f) => (
              <li key={f.url}>
                <a href={f.url} target="_blank" rel="noreferrer">
                  {f.events.join("; ")}
                </a>{" "}
                <span className="fine">
                  {day(f.filed)}, form {f.form}
                </span>
              </li>
            ))}
          </ul>
        </section>
      )}
    </>
  );
}
