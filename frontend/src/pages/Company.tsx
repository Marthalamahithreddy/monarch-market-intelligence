import { useEffect, useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { Change, Failed, Loading, PriceAge } from "../components/Bits";
import { LineChart, type Series } from "../components/LineChart";
import { WatchButton } from "../components/WatchButton";
import { YearBars } from "../components/YearBars";
import { DEMO, type Financials, type Line, type Price, type Profile, useApi, type Year } from "../lib/api";
import { compact, day, LINES, lineValue, money, number, percent } from "../lib/format";

const RANGES = { "6 months": 126, "1 year": 252, "5 years": Infinity };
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
  "assets",
  "liabilities",
  "equity",
  "return_on_equity",
  "cash",
  "debt",
  "shares",
];
const times = (v: number) => `${number(v, 1)}x`;
const drop = (v: number) => percent(v, 0);

function Prices({ symbol }: { symbol: string }) {
  const { data, error, reload } = useApi<Price[]>(`/company/${symbol}/prices`);
  const [range, setRange] = useState<keyof typeof RANGES>("1 year");
  const [price, drawdown] = useMemo(() => {
    const points = (data ?? []).slice(-Math.min(RANGES[range], data?.length ?? 0));
    const line = (name: string, color: string, key: "close" | "drawdown"): Series[] => [
      { name, color, area: true, points: points.map((p) => ({ date: p.date, value: p[key] })) },
    ];
    return [line("Close", "--up", "close"), line("Below peak", "--down", "drawdown")];
  }, [data, range]);
  if (error) return <Failed message={error} retry={reload} />;
  if (!data) return <Loading>Loading prices.</Loading>;
  return (
    <section>
      <div className="ranges" role="group" aria-label="Time range">
        {(Object.keys(RANGES) as (keyof typeof RANGES)[]).map((r) => (
          <button key={r} type="button" aria-pressed={r === range} onClick={() => setRange(r)}>
            {r}
          </button>
        ))}
      </div>
      <LineChart label={DEMO ? "Simulated share price" : "Share price"} series={price} format={money} height={280} />
      <LineChart label="Drop from its highest close in 5 years" series={drawdown} format={drop} height={130} />
    </section>
  );
}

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

function Numbers({ symbol, currency }: { symbol: string; currency: string | null }) {
  const { data, error, reload } = useApi<Financials>(`/company/${symbol}/financials`);
  const [pe, sales] = useMemo(() => {
    const line = (name: string, key: "pe" | "ev_sales"): Series[] => [
      { name, color: "--up", points: (data?.valuation ?? []).map((v) => ({ date: v.date, value: v[key] })) },
    ];
    return [line("P/E", "pe"), line("EV/sales", "ev_sales")];
  }, [data]);
  if (error) return <Failed message={error} retry={reload} />;
  if (!data) return <Loading>Reading annual reports.</Loading>;
  const has = (s: Series[]) => s[0].points.some((p) => p.value != null);
  return (
    <>
      <section>
        <h2>{data.annual.length} years of financials</h2>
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
          <h2>What investors paid for it</h2>
          <div className="pair">
            {has(pe) && <LineChart label="Price to earnings" series={pe} format={times} height={200} />}
            {has(sales) && <LineChart label="Company value to sales" series={sales} format={times} height={200} />}
          </div>
          <p className="fine">
            {DEMO
              ? "Based on simulated prices and real earnings. Each point uses the last annual report already published on that date."
              : "Each point uses the last annual report already published on that date, so it can differ from the P/E at the top, which uses the last four quarters."}{" "}
            Company value here means shares plus debt minus cash.
          </p>
        </section>
      )}
      {data.quarter && (
        <section>
          <h2>Latest quarterly report</h2>
          <ul className="plain">
            {data.quarter.lines.map((l) => (
              <li key={l.line}>
                {LINES[l.line].label} was {lineValue(l.line, l.now)}
                {l.year_ago != null && `, against ${lineValue(l.line, l.year_ago)} a year earlier`}
                {l.year_ago != null && l.year_ago > 0 && (
                  <>
                    {" "}
                    (<Change value={(l.now / l.year_ago - 1) * 100} digits={0} />)
                  </>
                )}
              </li>
            ))}
          </ul>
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
          <h2>Recent filings</h2>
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

export function Company() {
  const symbol = (useParams().symbol ?? "").toUpperCase();
  const { data, error, reload } = useApi<Profile>(`/company/${encodeURIComponent(symbol)}`);
  const { data: tests } = useApi<string[]>(DEMO ? "/tests" : null);
  useEffect(() => {
    document.title = `${data?.name ?? symbol} | MMI`;
  }, [data, symbol]);
  if (error) return <Failed message={error} retry={reload} />;
  if (!data) return <Loading>Loading {symbol}.</Loading>;
  return (
    <>
      <header className="page-head company-head">
        <h1>{data.name}</h1>
        <p>
          {symbol}
          {data.industry && `, ${data.industry}`}
        </p>
        <p className="price">
          {money(data.price)} <Change value={data.change_pct} />
          {DEMO && <small> simulated</small>}
        </p>
        {!DEMO && <PriceAge time={data.price_time} source={data.price_source} old={data.old} />}
        <dl className="facts">
          <div>
            <dt>Company value</dt>
            <dd>{compact(data.market_cap, "$")}</dd>
          </div>
          <div>
            <dt>Price to earnings</dt>
            <dd>{number(data.pe, 1)}</dd>
          </div>
          <div>
            <dt>1-year range</dt>
            <dd>
              {money(data.low_52w)} to {money(data.high_52w)}
            </dd>
          </div>
        </dl>
        <p className="actions">
          <WatchButton symbol={symbol} />
          <Link to={`/changes/${symbol}`}>See what changed in its reports</Link>
          <Link to={`/compare?tickers=${symbol}`}>Compare with others</Link>
          {(!DEMO || tests?.includes(symbol)) && <Link to={`/test?symbol=${symbol}`}>Test a strategy on it</Link>}
        </p>
      </header>
      <Prices symbol={symbol} />
      <Numbers symbol={symbol} currency={data.currency} />
      {data.news.length > 0 && (
        <section>
          <h2>Headlines</h2>
          <ul className="plain">
            {data.news.map((n) => (
              <li key={n.url}>
                <a href={n.url} target="_blank" rel="noreferrer">
                  {n.title}
                </a>{" "}
                <span className="fine">
                  {n.publisher}
                  {n.published && `, ${day(n.published)}`}
                </span>
              </li>
            ))}
          </ul>
        </section>
      )}
      {data.summary && (
        <section>
          <h2>What the company does</h2>
          <p className="prose">{data.summary}</p>
        </section>
      )}
    </>
  );
}
