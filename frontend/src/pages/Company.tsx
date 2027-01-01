import { type ReactNode, useEffect, useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useAlertWords } from "../components/AlertMark";
import { Arranged, ArrangeButton } from "../components/Arrange";
import { Change, Failed, PriceAge } from "../components/Bits";
import { CopyMoved } from "../components/CopyMoved";
import { type Bars, LineChart, type Series } from "../components/LineChart";
import { SectionBar } from "../components/SectionBar";
import { Segments } from "../components/Segments";
import { WatchButton } from "../components/WatchButton";
import { AgainstMarket } from "../components/AgainstMarket";
import { AfterEarnings } from "../components/AfterEarnings";
import { Dividends } from "../components/Dividends";
import { Drivers } from "../components/Drivers";
import { Holders } from "../components/Holders";
import { InsiderBuying } from "../components/InsiderBuying";
import { NoCompany } from "../components/NoCompany";
import { useNumbers, whileRead } from "../components/Numbers";
import { WarningSigns } from "../components/WarningSigns";
import { Dip, Rank, UsualMove, UsualPrice } from "../components/Normal";
import { Outlook } from "../components/Outlook";
import { TryIt } from "../components/TryIt";
import { WhatItDoes } from "../components/WhatItDoes";
import { Reason } from "../components/Reason";
import { Ghost, GhostRows, Waiting } from "../components/Skeleton";
import { type Financials, type Insiders, type Intraday, type Normal, type Price, type Profile, useApi } from "../lib/api";
import { type Section, useOrder, useOrderReady } from "../lib/arrange";
import { remember } from "../lib/recent";
import { useTheme } from "../theme/theme";
import { called, isShare, isThing } from "../lib/assets";
import { compact, day, money, number, percent, sign } from "../lib/format";
import { lender } from "../lib/moved";
import { Help } from "../components/Help";

/** How far each range goes back: trading days for the first two, which come in minutes, then months. */
const RANGES = {
  "1 day": 1,
  "5 days": 5,
  "1 month": 1,
  "6 months": 6,
  "This year": 0,
  "1 year": 12,
  "5 years": 60,
  "10 years": 120,
  "All years": Infinity,
};
type RangeName = keyof typeof RANGES;
const SHORT: Record<RangeName, string> = {
  "1 day": "1D",
  "5 days": "5D",
  "1 month": "1M",
  "6 months": "6M",
  "This year": "YTD",
  "1 year": "1Y",
  "5 years": "5Y",
  "10 years": "10Y",
  "All years": "All",
};
const FULL = Object.fromEntries(Object.keys(RANGES).map((k) => [k, k])) as Record<RangeName, string>;

/** Ranges with prices of their own, which are only asked for when someone picks one. */
const LONG: Partial<Record<RangeName, string>> = { "10 years": "10", "All years": "all" };

/** The daily prices a range shows. It starts from the close before the first day, as the change does. */
function daysOf(all: Price[], range: RangeName): Price[] {
  const last = all.at(-1)?.date;
  if (!last || RANGES[range] >= 60) return all;
  const since = range === "This year" ? `${Number(last.slice(0, 4)) - 1}-12-31` : monthsBefore(last, RANGES[range]);
  return all.slice(Math.max(0, all.findLastIndex((p) => p.date <= since)));
}

/** The same day some months earlier, or that month's last day when it is shorter. */
function monthsBefore(date: string, months: number): string {
  const [y, m, d] = date.split("-").map(Number);
  const end = new Date(Date.UTC(y, m - months, 0)).getUTCDate();
  return new Date(Date.UTC(y, m - 1 - months, Math.min(d, end))).toISOString().slice(0, 10);
}
const drop = (v: number) => percent(v, 0);

/** Purchases as marks on trading days. One made on a day without trading goes to the next one. */
function marks(buys: Insiders["buys"], points: Price[]): Series["markers"] {
  const days = buys.flatMap((b) => b.days).filter((d) => d >= points[0]?.date);
  const at = days.map((d) => points.find((p) => p.date >= d)?.date).filter((d) => d != null);
  return [...new Set(at)].sort().map((date) => ({ date, side: "insider" }));
}

/** Shorter in a low window, so that the whole chart shows without scrolling. */
const PRICE_HEIGHT = "clamp(14rem, calc(100dvh - 24.5rem), 20rem)";

/** The same with the strip for the shares traded. */
const BOTH_HEIGHT = "clamp(15rem, calc(100dvh - 22rem), 23rem)";
const shares = (v: number) => compact(v);
const USUAL_DAYS = 250; // about a year

/** What a day's trading says next to a usual day. The median, so that a few wild days do not count for much. */
function Traded({ all }: { all: Price[] }) {
  const at = all.findLastIndex((p) => p.volume);
  const before = all.slice(Math.max(0, at - USUAL_DAYS), at).flatMap((p) => p.volume ?? []).sort((a, b) => a - b);
  if (at < 0 || before.length < 60) return null;
  const ratio = all[at].volume! / before[Math.floor(before.length / 2)];
  const than =
    ratio >= 1.95 ? `${number(ratio, 1)} times as many as on a usual day` : ratio > 1.1 ? `${percent((ratio - 1) * 100, 0)} more than on a usual day` : ratio >= 0.9 ? "about as many as on a usual day" : `${percent((1 - ratio) * 100, 0)} fewer than on a usual day`;
  return (
    <p className="dip">
      On {day(all[at].date)}, {compact(all[at].volume!)} shares were traded, {than}. <Help id="volume" />
    </p>
  );
}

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

type PricesProps = { symbol: string; range: RangeName; onRange: (range: RangeName) => void; buys?: Insiders["buys"]; normal?: Normal };

function Prices({ symbol, range, onRange, buys, normal }: PricesProps) {
  const { data, error, reload } = useApi<Price[]>(`/company/${symbol}/prices`);
  const long = useApi<Price[]>(LONG[range] ? `/company/${symbol}/prices?years=${LONG[range]}` : null);
  const longDip = useApi<Pick<Normal, "dip">>(LONG[range] ? `/company/${symbol}/dip?years=${LONG[range]}` : null);
  const shown = LONG[range] ? long.data : data;
  const within = range === "1 day" || range === "5 days";
  const minutes = useApi<Intraday>(within ? `/company/${symbol}/intraday?days=${RANGES[range]}` : null);
  const [hours, moved] = useMemo(() => {
    const points = (minutes.data?.points ?? []).map((p) => ({ date: p.at, value: p.price }));
    const base = minutes.data?.start ?? points[0]?.value;
    const moved = points.length ? (points.at(-1)!.value / base - 1) * 100 : null;
    return [[{ name: "Price", color: moved != null && moved < 0 ? "--down" : "--up", base, points }] as Series[], moved] as const;
  }, [minutes.data]);
  const [price, drawdown, change, since, bars] = useMemo(() => {
    const points = daysOf(shown ?? [], range);
    const [first, last] = [points[0], points.at(-1)];
    const change = first && last ? (last.close / first.close - 1) * 100 : null;
    const values = (key: "close" | "drawdown") => points.map((p) => ({ date: p.date, value: p[key] }));
    const close: Series[] = [
      { name: "Close", color: change != null && change < 0 ? "--down" : "--up", base: first?.close, points: values("close") },
    ];
    if (buys) close[0].markers = marks(buys, points);
    const below: Series[] = [{ name: "Below peak", color: "--down", area: true, points: values("drawdown") }];
    const apart = first && last ? (Date.parse(last.date) - Date.parse(first.date)) / 864e5 / points.length : 0; // days
    const weekly = apart > 3;
    const traded: Bars | undefined = points.some((p) => p.volume)
      ? { name: weekly ? "Shares traded a day" : "Shares traded", format: shares, points: points.map((p) => ({ date: p.date, value: p.volume ?? null })) }
      : undefined;
    return [close, below, change, first?.date, traded] as const;
  }, [shown, range, buys]);
  if (error) return <Failed message={error} retry={reload} />;
  if (!data) return <PricesWaiting />;
  const over = range === "All years" ? "ever" : range === "10 years" ? "in 10 years" : "in 5 years";
  return (
    <section>
      <div className="chart-head">
        <p data-part="Price">
          {within ? (
            <>
              {moved != null && <Change value={moved} />} {range === "1 day" ? "on the last trading day" : "over the last 5 trading days"}
            </>
          ) : !shown && !long.error ? (
            "Loading older prices."
          ) : (
            since && (
              <>
                <Change value={change} digits={(change ?? 0) >= 1000 ? 0 : 1} /> since {day(since)}{!isThing(symbol) && ", without dividends"}
              </>
            )
          )}
        </p>
        <Segments label="Time range" options={SHORT} names={FULL} value={range} onChange={onRange} numbers />
      </div>
      {within ? (
        minutes.error ? (
          <Failed message={minutes.error} retry={minutes.reload} />
        ) : minutes.data ? (
          <LineChart label={isThing(symbol) ? "Price" : "Share price"} series={hours} format={money} height={PRICE_HEIGHT} />
        ) : (
          <div className="ghost-chart one" aria-hidden="true" />
        )
      ) : long.error ? (
        <Failed message={long.error} retry={long.reload} />
      ) : !shown ? (
        <div className="ghost-chart" aria-hidden="true" />
      ) : (
        <>
          <LineChart label={isThing(symbol) ? "Price" : "Share price"} series={price} format={money} height={bars ? BOTH_HEIGHT : PRICE_HEIGHT} bars={bars} />
          <Traded all={data} />
          <LineChart label={`Drop from its highest close ${range === "All years" ? "until then" : over}`} series={drawdown} format={drop} height={130} />
          <Dip of={LONG[range] ? longDip.data : normal} over={over} />
        </>
      )}
    </section>
  );
}

const SPANS: Record<RangeName, string> = {
  "1 day": "1-day range",
  "5 days": "5-day range",
  "1 month": "1-month range",
  "6 months": "6-month range",
  "This year": "This year's range",
  "1 year": "1-year range",
  "5 years": "5-year range",
  "10 years": "10-year range",
  "All years": "All-time range",
};
type Span = { low: number | null; high: number | null };

/** Where the price sits between the lowest and highest of the time that the chart shows. */
function PriceRange({ symbol, range, profile }: { symbol: string; range: RangeName; profile: Profile }) {
  const { data, error } = useApi<Span>(`/company/${symbol}/range/${SHORT[range].toLowerCase()}`);
  /** The last one that arrived. It stays, with its own name, until the next one is here. */
  const [before, setBefore] = useState<{ of: RangeName; span: Span } | null>(null);
  useEffect(() => {
    if (data) setBefore({ of: range, span: data });
  }, [data, range]);
  const year = { of: "1 year" as RangeName, span: { low: profile.low_52w, high: profile.high_52w } };
  const { of, span } = data ? { of: range, span: data } : error ? year : (before ?? year);
  const waiting = !data && !error && !before;
  const { price } = profile;
  const { low, high } = span;
  if (low == null || high == null || high <= low) return null;
  const place = Math.min(100, Math.max(0, ((price - low) / (high - low)) * 100));
  return (
    <div className="span" style={waiting ? { visibility: "hidden" } : undefined}>
      <span className="fine">{SPANS[of]}</span>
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

/** What must be paid back soon, beside the price, and the way to everything else about the debt. */
function DebtFact({ of }: { of: ReturnType<typeof useApi<Financials>> }) {
  const debt = of.data?.debt_due;
  const now = debt?.now;
  const known = of.data?.debt_known;
  const all = known && compact(known.debt ?? known.owed!, sign(known.currency));
  const instead = known && (known.lender && known.own_pct != null ? `Its own money: ${percent(known.own_pct, 1)} of all it has` : known.debt ? `${known.kind === "later" ? "Long-term debt" : "Debt in all"}: ${all}` : `Owes ${all} in all`);
  const lends = debt && lender(debt);
  const paid = { cash: "Its cash covers it", year: "Cash flow covers it", neither: "Not covered by cash" };
  return (
    <div>
      <dt>Debt due in a year <Help id="debt-due" /></dt>
      <dd>{now ? <Link to="#debt">{now.due ? compact(now.due, sign(debt!.currency)) : "None"}</Link> : of.loading ? <Ghost>$10.0B</Ghost> : of.data?.source === "sec" ? <Link to="#debt">Not given</Link> : "-"}</dd>
      <dd className="aside">{now ? (now.perhaps ? `Perhaps ${compact(now.perhaps, sign(debt!.currency))} more` : lends ? `${lends.name} owes ${compact(lends.due, sign(debt!.currency))} of it` : now.due > 0 && now.covered && paid[now.covered]) : instead}</dd>
    </div>
  );
}

function Headlines({ news }: { news: Profile["news"] }) {
  return (
    <section>
      <h2 data-part="Headlines">Headlines</h2>
      <ul className="plain">
        {news.map((n) => (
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
  );
}

export function Company() {
  const symbol = (useParams().symbol ?? "").toUpperCase();
  const { data, error, reload } = useApi<Profile>(`/company/${encodeURIComponent(symbol)}`, true);
  const alertWords = useAlertWords(symbol);
  /** What the chart shows, and the strip beside the price. Each company starts with the range from Settings. */
  const { range: usual } = useTheme().preferences;
  const [picked, setPicked] = useState<{ symbol: string; range: RangeName } | null>(null);
  const range = picked?.symbol === symbol ? picked.range : usual;
  const { data: normal } = useApi<Normal>(data ? `/company/${symbol}/normal` : null);
  /** The company whose insiders were asked for over a longer time. */
  const [longerFor, setLongerFor] = useState<string | null>(null);
  const longer = longerFor === symbol;
  /** A fund or a coin files no accounts, and has no insiders who buy its shares. */
  const thing = isThing(symbol);
  const name = isShare(symbol) ? data?.name : called(symbol);
  const reports = !!data && !data.fund && !thing;
  const insiders = useApi<Insiders>(reports ? `/company/${symbol}/insiders${longer ? "?longer=true" : ""}` : null);
  const financials = useApi<Financials>(reports ? `/company/${symbol}/financials` : null, true);
  const numbers = useNumbers({ symbol, currency: data?.currency ?? null, of: financials });
  const ready = useOrderReady();
  const { order } = useOrder();
  useEffect(() => {
    document.title = `${name ?? symbol} | MMI`;
    if (data) remember({ symbol, name: data.name });
  }, [data, symbol]);
  if (error?.startsWith("No company found")) return <NoCompany symbol={symbol} />;
  if (error) return <Failed message={error} retry={reload} />;
  if (!data || !ready) {
    return (
      <Waiting heading={symbol} note="Loading the company and its price.">
        <PricesWaiting />
        <GhostRows count={4} />
      </Waiting>
    );
  }
  /** Alerts and practice trades work with prices in US dollars, whatever money the company reports in. */
  const inDollars = (data.price_currency ?? data.currency) === "USD";
  const nothing = { financials: null, debt: null, sales: null, valuation: null, quarter: null, words: null, filings: null };
  const sections: Record<Section, ReactNode> = {
    price: <Prices symbol={symbol} range={range} onRange={(range) => setPicked({ symbol, range })} buys={insiders.data?.buys} normal={normal} />,
    signs: reports && <WarningSigns symbol={symbol} />,
    outlook: !thing && <Outlook key={symbol} symbol={symbol} />,
    market: <AgainstMarket symbol={symbol} />,
    ...(reports ? whileRead(numbers, order) : nothing),
    tryit: <TryIt key={symbol} symbol={symbol} fund={!!data.fund || thing} currency={data.currency} />,
    drivers: <Drivers symbol={symbol} />,
    results: !thing && <AfterEarnings symbol={symbol} />,
    dividends: !thing && <Dividends symbol={symbol} profile={data} />,
    insiders: reports && <InsiderBuying {...insiders} longer={longer} onLonger={() => setLongerFor(longer ? null : symbol)} />,
    holders: reports && <Holders symbol={symbol} />,
    reason: <Reason symbol={symbol} heading={<h2 data-part="Your reason">Your reason to own it <Help id="your-reason" /></h2>} />,
    headlines: data.news.length > 0 && <Headlines news={data.news} />,
    about: data.about && <WhatItDoes about={data.about} profile={data} />,
  };
  return (
    <>
      <header className="page-head company-head">
        <div>
          <div className="company-name">
            <h1>{name}</h1>
            <p className="ticker">
              {symbol}
              {data.industry && `, ${data.industry}`}
              {data.exchange && !thing && " "}
              {data.exchange && !thing && <span className="exchange">{data.exchange}</span>}
            </p>
          </div>
          <div>
            <p className="price flare">
              {money(data.price)} <Change value={data.change_pct} />
              <UsualMove of={normal} />
            </p>
            <PriceAge time={data.price_time} source={data.price_source} old={data.old} />
          </div>
        </div>
        <div className="company-facts">
          <PriceRange key={symbol} symbol={symbol} range={range} profile={data} />
          <dl className="facts">
            <div>
              <dt>{thing ? "Worth of all there is" : <>Company value <Help id="company-value" /></>}</dt>
              <dd>{compact(data.market_cap, "$")}</dd>
              <dd className="aside">
                <Rank of={normal} />
              </dd>
            </div>
            {!thing && <div>
              <dt>Price to earnings <Help id="pe" /></dt>
              <dd>{number(data.pe, 1)}</dd>
              <dd className="aside">
                <UsualPrice of={normal} profile={data} />
              </dd>
            </div>}
            {reports && <DebtFact of={financials} />}
          </dl>
        </div>
      </header>
      <p className="actions">
        <WatchButton symbol={symbol} />
        {inDollars && <Link to={`/alerts?symbol=${symbol}`}>{alertWords ?? "Set a price alert"}</Link>}
        {reports && <Link to={`/changes/${symbol}`}>See what changed in its reports</Link>}
        {reports && financials.data?.source === "sec" && <CopyMoved key={symbol} symbol={symbol} name={data.name} />}
        {reports && <Link to={`/compare?tickers=${symbol}`}>Compare with others</Link>}
        <Link to={`/practice/test?symbol=${symbol}`}>Test a strategy on it</Link>
        {inDollars && <Link to={`/practice?symbol=${symbol}`}>Practice buying it</Link>}
        <ArrangeButton />
      </p>
      <SectionBar />
      <Arranged sections={sections} />
    </>
  );
}
