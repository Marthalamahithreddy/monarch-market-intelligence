import { useEffect, useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { Change, Failed, Loading, PriceAge } from "../components/Bits";
import { LineChart, type Series } from "../components/LineChart";
import { SectionBar } from "../components/SectionBar";
import { Segments } from "../components/Segments";
import { WatchButton } from "../components/WatchButton";
import { YearBars } from "../components/YearBars";
import { AfterEarnings } from "../components/AfterEarnings";
import { InsiderBuying } from "../components/InsiderBuying";
import { Reason } from "../components/Reason";
import { DEMO, type Financials, type Insiders, type Line, type Price, type Profile, useApi, type Year } from "../lib/api";
import { remember } from "../lib/recent";
import { useTheme } from "../theme/theme";
import { compact, day, LINES, lineValue, money, number, percent } from "../lib/format";

const RANGES = { "6 months": 126, "1 year": 252, "5 years": Infinity };
const RANGE_NAMES = { "6 months": "6 months", "1 year": "1 year", "5 years": "5 years" };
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

/** Purchases as marks on trading days. One made on a day without trading goes to the next one. */
function marks(buys: Insiders["buys"], points: Price[]): Series["markers"] {
  const days = buys.flatMap((b) => b.days).filter((d) => d >= points[0]?.date);
  const at = days.map((d) => points.find((p) => p.date >= d)?.date).filter((d) => d != null);
  return [...new Set(at)].sort().map((date) => ({ date, side: "insider" }));
}

function Prices({ symbol, buys }: { symbol: string; buys?: Insiders["buys"] }) {
  const { data, error, reload } = useApi<Price[]>(`/company/${symbol}/prices`);
  const [range, setRange] = useState<keyof typeof RANGES>(useTheme().preferences.range);
  const [price, drawdown, change, since] = useMemo(() => {
    const points = (data ?? []).slice(-Math.min(RANGES[range], data?.length ?? 0));
    const [first, last] = [points[0], points.at(-1)];
    const change = first && last ? (last.close / first.close - 1) * 100 : null;
    const line = (name: string, color: string, key: "close" | "drawdown"): Series[] => [
      { name, color, area: true, points: points.map((p) => ({ date: p.date, value: p[key] })) },
    ];
    const color = change != null && change < 0 ? "--down" : "--up";
    const close = line("Close", color, "close");
    // The demo's prices are simulated, so real purchases do not belong on them.
    if (buys && !DEMO) close[0].markers = marks(buys, points);
    return [close, line("Below peak", "--down", "drawdown"), change, first?.date] as const;
  }, [data, range, buys]);
  if (error) return <Failed message={error} retry={reload} />;
  if (!data) return <Loading>Loading prices.</Loading>;
  return (
    <section>
      <div className="chart-head">
        {since && (
          <p data-part="Price">
            <Change value={change} digits={1} /> since {day(since)}, without dividends
          </p>
        )}
        <Segments label="Time range" options={RANGE_NAMES} value={range} onChange={setRange} />
      </div>
      <LineChart label={DEMO ? "Simulated share price" : "Share price"} series={price} format={money} height={320} />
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
        <h2 data-part="Financials">{data.annual.length} years of financials</h2>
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
          <h2 data-part="Valuation">What investors paid for it</h2>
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
          <h2 data-part="Latest quarter">Latest quarterly report</h2>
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
          <h2 data-part="Filings">Recent filings</h2>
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

/** Where today's price sits between the lowest and highest of the last year. */
function YearRange({ price, low, high }: { price: number; low: number | null; high: number | null }) {
  if (low == null || high == null || high <= low) return null;
  const place = Math.min(100, Math.max(0, ((price - low) / (high - low)) * 100));
  return (
    <div className="span">
      <span className="fine">1-year range</span>
      <div className="span-track" aria-hidden="true">
        <i style={{ left: `${place}%` }} />
      </div>
      <div className="span-ends">
        <span>{money(low)} low</span>
        <span>{money(high)} high</span>
      </div>
    </div>
  );
}

export function Company() {
  const symbol = (useParams().symbol ?? "").toUpperCase();
  const { data, error, reload } = useApi<Profile>(`/company/${encodeURIComponent(symbol)}`);
  const insiders = useApi<Insiders>(data ? `/company/${symbol}/insiders` : null);
  const { data: tests } = useApi<string[]>(DEMO ? "/tests" : null);
  useEffect(() => {
    document.title = `${data?.name ?? symbol} | MMI`;
    if (data) remember({ symbol, name: data.name });
  }, [data, symbol]);
  if (error) return <Failed message={error} retry={reload} />;
  if (!data) return <Loading>Loading {symbol}.</Loading>;
  return (
    <>
      <header className="page-head company-head">
        <div>
          <h1>{data.name}</h1>
          <p>
            {symbol}
            {data.industry && `, ${data.industry}`}
          </p>
          <p className="price flare">
            {money(data.price)} <Change value={data.change_pct} />
            {DEMO && <small> simulated</small>}
          </p>
          {!DEMO && <PriceAge time={data.price_time} source={data.price_source} old={data.old} />}
        </div>
        <div>
          <YearRange price={data.price} low={data.low_52w} high={data.high_52w} />
          <dl className="facts">
            <div>
              <dt>Company value</dt>
              <dd>{compact(data.market_cap, "$")}</dd>
            </div>
            <div>
              <dt>Price to earnings</dt>
              <dd>{number(data.pe, 1)}</dd>
            </div>
          </dl>
        </div>
      </header>
      <p className="actions">
        <WatchButton symbol={symbol} />
        <Link to={`/changes/${symbol}`}>See what changed in its reports</Link>
        <Link to={`/compare?tickers=${symbol}`}>Compare with others</Link>
        {(!DEMO || tests?.includes(symbol)) && <Link to={`/test?symbol=${symbol}`}>Test a strategy on it</Link>}
      </p>
      <SectionBar />
      <Prices symbol={symbol} buys={insiders.data?.buys} />
      {/* A made-up price cannot react to a real report. */}
      {!DEMO && <AfterEarnings symbol={symbol} />}
      <InsiderBuying {...insiders} />
      <Numbers symbol={symbol} currency={data.currency} />
      <Reason symbol={symbol} heading={<h2 data-part="Your reason">Your reason to own it</h2>} />
      {data.news.length > 0 && (
        <section>
          <h2 data-part="Headlines">Headlines</h2>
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
          <h2 data-part="About">What the company does</h2>
          <p className="prose">{data.summary}</p>
        </section>
      )}
    </>
  );
}
