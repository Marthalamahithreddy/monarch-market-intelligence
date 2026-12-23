import { useEffect, useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { Change, Failed, Loading, PriceAge } from "../components/Bits";
import { LineChart, type Series } from "../components/LineChart";
import { SectionBar } from "../components/SectionBar";
import { Segments } from "../components/Segments";
import { WatchButton } from "../components/WatchButton";
import { YearBars } from "../components/YearBars";
import { AgainstMarket } from "../components/AgainstMarket";
import { AfterEarnings } from "../components/AfterEarnings";
import { Dividends } from "../components/Dividends";
import { InsiderBuying } from "../components/InsiderBuying";
import { WarningSigns } from "../components/WarningSigns";
import { Rank, UsualMove, UsualPrice } from "../components/Normal";
import { WhatItDoes } from "../components/WhatItDoes";
import { Reason } from "../components/Reason";
import { Ghost, GhostRows, Waiting } from "../components/Skeleton";
import { DEMO, type Financials, type Insiders, type Intraday, type Line, type Normal, type Price, type Profile, useApi, type Year } from "../lib/api";
import { remember } from "../lib/recent";
import { useTheme } from "../theme/theme";
import { compact, day, LINES, lineValue, money, number, percent } from "../lib/format";

/** How far each range goes back: trading days for the first two, which come in minutes, then months. */
const RANGES = { "1 day": 1, "5 days": 5, "1 month": 1, "6 months": 6, "This year": 0, "1 year": 12, "5 years": 60 };
type RangeName = keyof typeof RANGES;
const SHORT: Partial<Record<RangeName, string>> = {
  // The demo's made-up prices have no hours.
  ...(!DEMO && { "1 day": "1D", "5 days": "5D" }),
  "1 month": "1M",
  "6 months": "6M",
  "This year": "YTD",
  "1 year": "1Y",
  "5 years": "5Y",
};
const FULL = Object.fromEntries(Object.keys(RANGES).map((k) => [k, k])) as Record<RangeName, string>;

/** The daily prices a range shows. It starts from the close before the first day, as the change does. */
function daysOf(all: Price[], range: RangeName): Price[] {
  const last = all.at(-1)?.date;
  if (!last || range === "5 years") return all;
  const since = range === "This year" ? `${Number(last.slice(0, 4)) - 1}-12-31` : monthsBefore(last, RANGES[range]);
  return all.slice(Math.max(0, all.findLastIndex((p) => p.date <= since)));
}

/** The same day some months earlier, or that month's last day when it is shorter. */
function monthsBefore(date: string, months: number): string {
  const [y, m, d] = date.split("-").map(Number);
  const end = new Date(Date.UTC(y, m - months, 0)).getUTCDate();
  return new Date(Date.UTC(y, m - 1 - months, Math.min(d, end))).toISOString().slice(0, 10);
}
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
const drop = (v: number) => percent(v, 0);

/** Purchases as marks on trading days. One made on a day without trading goes to the next one. */
function marks(buys: Insiders["buys"], points: Price[]): Series["markers"] {
  const days = buys.flatMap((b) => b.days).filter((d) => d >= points[0]?.date);
  const at = days.map((d) => points.find((p) => p.date >= d)?.date).filter((d) => d != null);
  return [...new Set(at)].sort().map((date) => ({ date, side: "insider" }));
}

/** Shorter in a low window, so that the whole chart shows without scrolling. */
const PRICE_HEIGHT = "clamp(14rem, calc(100dvh - 24.5rem), 20rem)";

/** As tall as the two charts, so nothing below jumps when they arrive. */
function PricesWaiting() {
  return (
    <section>
      <div className="chart-head">
        <p role="status" className="hidden">
          Loading prices.
        </p>
        <p>
          <Ghost>+10.0% since Jan 1, 2026, without dividends</Ghost>
        </p>
      </div>
      <div className="ghost-chart" aria-hidden="true" />
    </section>
  );
}

function Prices({ symbol, buys }: { symbol: string; buys?: Insiders["buys"] }) {
  const { data, error, reload } = useApi<Price[]>(`/company/${symbol}/prices`);
  const [range, setRange] = useState<RangeName>(useTheme().preferences.range);
  const within = range === "1 day" || range === "5 days";
  const minutes = useApi<Intraday>(within ? `/company/${symbol}/intraday?days=${RANGES[range]}` : null);
  const [hours, moved] = useMemo(() => {
    const points = (minutes.data?.points ?? []).map((p) => ({ date: p.at, value: p.price }));
    const base = minutes.data?.start ?? points[0]?.value;
    const moved = points.length ? (points.at(-1)!.value / base - 1) * 100 : null;
    return [[{ name: "Price", color: moved != null && moved < 0 ? "--down" : "--up", base, points }] as Series[], moved] as const;
  }, [minutes.data]);
  const [price, drawdown, change, since] = useMemo(() => {
    const points = daysOf(data ?? [], range);
    const [first, last] = [points[0], points.at(-1)];
    const change = first && last ? (last.close / first.close - 1) * 100 : null;
    const values = (key: "close" | "drawdown") => points.map((p) => ({ date: p.date, value: p[key] }));
    const close: Series[] = [
      { name: "Close", color: change != null && change < 0 ? "--down" : "--up", base: first?.close, points: values("close") },
    ];
    // The demo's prices are simulated, so real purchases do not belong on them.
    if (buys && !DEMO) close[0].markers = marks(buys, points);
    const below: Series[] = [{ name: "Below peak", color: "--down", area: true, points: values("drawdown") }];
    return [close, below, change, first?.date] as const;
  }, [data, range, buys]);
  if (error) return <Failed message={error} retry={reload} />;
  if (!data) return <PricesWaiting />;
  return (
    <section>
      <div className="chart-head">
        <p data-part="Price">
          {within ? (
            <>
              {moved != null && <Change value={moved} />} {range === "1 day" ? "on the last trading day" : "over the last 5 trading days"}
            </>
          ) : (
            since && (
              <>
                <Change value={change} digits={1} /> since {day(since)}, without dividends
              </>
            )
          )}
        </p>
        <Segments label="Time range" options={SHORT as Record<RangeName, string>} names={FULL} value={range} onChange={setRange} />
      </div>
      {within ? (
        minutes.error ? (
          <Failed message={minutes.error} retry={minutes.reload} />
        ) : minutes.data ? (
          <LineChart label="Share price" series={hours} format={money} height={PRICE_HEIGHT} />
        ) : (
          <div className="ghost-chart one" aria-hidden="true" />
        )
      ) : (
        <>
          <LineChart label={DEMO ? "Simulated share price" : "Share price"} series={price} format={money} height={PRICE_HEIGHT} />
          <LineChart label="Drop from its highest close in 5 years" series={drawdown} format={drop} height={130} />
        </>
      )}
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
              : "Each point uses only reports already published on that date: the last four quarters for price to earnings, and the last full year for sales."}{" "}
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
  const { data: normal } = useApi<Normal>(data ? `/company/${symbol}/normal` : null);
  const insiders = useApi<Insiders>(data ? `/company/${symbol}/insiders` : null);
  const { data: tests } = useApi<string[]>(DEMO ? "/tests" : null);
  useEffect(() => {
    document.title = `${data?.name ?? symbol} | MMI`;
    if (data) remember({ symbol, name: data.name });
  }, [data, symbol]);
  if (error) return <Failed message={error} retry={reload} />;
  if (!data) {
    return (
      <Waiting heading={symbol} note="Loading the company and its price.">
        <PricesWaiting />
        <GhostRows count={4} />
      </Waiting>
    );
  }
  return (
    <>
      <header className="page-head company-head">
        <div>
          <h1>{data.name}</h1>
          <p className="ticker">
            {symbol}
            {data.industry && `, ${data.industry}`}
            {data.exchange && " "}
            {data.exchange && <span className="exchange">{data.exchange}</span>}
          </p>
          <p className="price flare">
            {money(data.price)} <Change value={data.change_pct} />
            {DEMO && <small> simulated</small>}
            <UsualMove of={normal} />
          </p>
          {!DEMO && <PriceAge time={data.price_time} source={data.price_source} old={data.old} />}
        </div>
        <div className="company-facts">
          <YearRange price={data.price} low={data.low_52w} high={data.high_52w} />
          <dl className="facts">
            <div>
              <dt>Company value</dt>
              <dd>{compact(data.market_cap, "$")}</dd>
              <dd className="aside">
                <Rank of={normal} />
              </dd>
            </div>
            <div>
              <dt>Price to earnings</dt>
              <dd>{number(data.pe, 1)}</dd>
              <dd className="aside">
                <UsualPrice of={normal} profile={data} />
              </dd>
            </div>
          </dl>
        </div>
      </header>
      <p className="actions">
        <WatchButton symbol={symbol} />
        <Link to={`/changes/${symbol}`}>See what changed in its reports</Link>
        <Link to={`/compare?tickers=${symbol}`}>Compare with others</Link>
        {(!DEMO || tests?.includes(symbol)) && <Link to={`/test?symbol=${symbol}`}>Test a strategy on it</Link>}
        {!DEMO && data.currency === "USD" && <Link to={`/portfolio/practice?symbol=${symbol}`}>Practice buying it</Link>}
      </p>
      <SectionBar />
      <Prices symbol={symbol} buys={insiders.data?.buys} />
      <WarningSigns symbol={symbol} />
      {!DEMO && <AgainstMarket symbol={symbol} />}
      {/* A made-up price cannot react to a real report. */}
      {!DEMO && <AfterEarnings symbol={symbol} />}
      <Dividends symbol={symbol} profile={data} />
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
      {data.about && <WhatItDoes about={data.about} profile={data} />}
    </>
  );
}
