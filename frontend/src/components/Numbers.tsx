import { useMemo } from "react";
import { type Financials, type Line, useApi, type Year } from "../lib/api";
import { day, LINES, lineValue, number } from "../lib/format";
import { Change, Failed, Loading } from "./Bits";
import { Help } from "./Help";
import { LineChart, type Series } from "./LineChart";
import { YearBars } from "./YearBars";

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
const times = (v: number) => `${number(v, 1)}x`;

function YearTable({ years, linked, currency }: { years: Year[]; linked: boolean; currency: string | null }) {
  return (
    <>
      <div className="scroll" tabIndex={0} role="region" aria-label="Financials by year">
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

/** What the company reported: ten years, the latest quarter and recent filings. */
export function Numbers({ symbol, currency }: { symbol: string; currency: string | null }) {
  const { data, error, reload } = useApi<Financials>(`/company/${symbol}/financials`);
  const [pe, sales] = useMemo(() => {
    const line = (name: string, key: "pe" | "ev_sales"): Series[] => [
      { name, color: "--main-line", points: (data?.valuation ?? []).map((v) => ({ date: v.date, value: v[key] })) },
    ];
    return [line("P/E", "pe"), line("EV/sales", "ev_sales")];
  }, [data]);
  if (error) return <Failed message={error} retry={reload} />;
  if (!data) return <Loading>Reading annual reports.</Loading>;
  const has = (s: Series[]) => s[0].points.some((p) => p.value != null);
  return (
    <>
      <section>
        <h2 data-part="Financials">{data.annual.length} years of financials <Help id="financials" /></h2>
        {data.note && <p className="notice">{data.note}</p>}
        <div className="bar-grid">
          {BARS.map((line) => (
            <YearBars key={line} line={line} years={data.annual} />
          ))}
        </div>
        <YearTable years={data.annual} linked={data.source === "sec"} currency={currency} />
      </section>
      {(has(pe) || has(sales)) && (
        <section>
          <h2 data-part="Valuation">What investors paid for it <Help id="valuation" /></h2>
          <div className="pair">
            {has(pe) && <LineChart label="Price to earnings" series={pe} format={times} height={200} />}
            {has(sales) && <LineChart label="Company value to sales" series={sales} format={times} height={200} />}
          </div>
          <p className="fine">
            Each point uses only reports already published on that date: the last four quarters for price to earnings, and the last full
            year for sales. Company value here means shares plus debt minus cash.
          </p>
        </section>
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
