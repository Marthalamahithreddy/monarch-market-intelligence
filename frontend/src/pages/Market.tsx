import { Fragment, useEffect, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { BigInvestors } from "../components/BigInvestors";
import { Change, Failed } from "../components/Bits";
import { FilterBar } from "../components/FilterBar";
import { JustListed } from "../components/JustListed";
import { ListedSoon } from "../components/ListedSoon";
import { MarketMap, type Plan } from "../components/MarketMap";
import { NoMatch } from "../components/NoMatch";
import { Ghost, GhostRows } from "../components/Skeleton";
import { type Filters, type Market as MarketData, request, type Row, type Screen, useApi } from "../lib/api";
import { aboutBusiness, active, inScope, matching, toFilters, toParams } from "../lib/filters";
import { compact, moment, money, number, percent } from "../lib/format";
import { Help } from "../components/Help";
import { Segments } from "../components/Segments";

/** The app's map. A price sits further from its average than it moves in a day, so those colours start later. */
const PRICES: Plan<Row> = {
  bigger: "Bigger cells are bigger companies.",
  size: (r) => (r.on_map ? r.market_cap : null),
  views: {
    change_pct: {
      label: "Today",
      means: "Colour is the change since the previous close.",
      starts: [1, 2, 3],
      middle: "Little change",
      value: (r) => r.change_pct,
    },
    vs_sma50: {
      label: "vs 50-day",
      means: "Colour is the price against its average of the last 50 trading days.",
      starts: [3, 6, 12],
      middle: "Close to it",
      value: (r) => r.vs_sma50,
    },
    vs_sma200: {
      label: "vs 200-day",
      means: "Colour is the price against its average of the last 200 trading days.",
      starts: [5, 10, 20],
      middle: "Close to it",
      value: (r) => r.vs_sma200,
    },
  },
  tip: (r) => (
    <>
      <span>{r.industry}</span>
      <b>
        {money(r.price)} {percent(r.change_pct, 2, true)}
      </b>
      <span>Worth {compact(r.market_cap, "$")}</span>
    </>
  ),
};

/** More than this and the smallest cells could not be read or pressed, and the page would be slow. */
const CELLS = 500;
const largest = (rows: Row[]) =>
  rows
    .filter((r) => r.on_map && r.market_cap)
    .sort((a, b) => b.market_cap! - a.market_cap!)
    .slice(0, CELLS);
const count = (n: number) => n.toLocaleString("en-US");

type Column = { key: keyof Row; label: string; show: (r: Row) => React.ReactNode };
const COLUMNS: Column[] = [
  { key: "price", label: "Price", show: (r) => money(r.price) },
  { key: "change_pct", label: "Today", show: (r) => <Change value={r.change_pct} /> },
  { key: "market_cap", label: "Value", show: (r) => compact(r.market_cap, "$") },
  { key: "pe", label: "P/E", show: (r) => number(r.pe, 1) },
  { key: "vs_sma50", label: "vs 50-day", show: (r) => percent(r.vs_sma50, 1, true) },
  { key: "vs_sma200", label: "vs 200-day", show: (r) => percent(r.vs_sma200, 1, true) },
  { key: "rsi14", label: "RSI", show: (r) => number(r.rsi14, 0) },
  { key: "rel_volume", label: "Volume", show: (r) => (r.rel_volume == null ? "-" : `${number(r.rel_volume, 1)}x`) },
  { key: "from_high", label: "From high", show: (r) => percent(r.from_high) },
];
const dollars = (n: number | null) => (n === null ? "-" : `${n < 0 ? "\u2212" : ""}$${Math.abs(n).toFixed(1)}`);
const BUSINESS: Column[] = [
  ...COLUMNS.filter((c) => c.key === "market_cap" || c.key === "pe"),
  { key: "sales_growth", label: "Sales growth", show: (r) => percent(r.sales_growth, 1, true) },
  { key: "sales_growth_3y", label: "Over 3 years", show: (r) => percent(r.sales_growth_3y, 1, true) },
  { key: "margin", label: "Profit / $100", show: (r) => dollars(r.margin) },
  { key: "profit_run", label: "Years of profit", show: (r) => (r.profit_run === 10 ? "10+" : (r.profit_run ?? "-")) },
  { key: "cash_margin", label: "Spare / $100", show: (r) => dollars(r.cash_margin) },
  {
    key: "debt_years",
    label: "Debt, years",
    show: (r) => (r.debt_years === 0 ? "None" : number(r.debt_years, 1)),
  },
];
const ABOUT = { price: "Price", business: "Business" };


function Table({ rows, business }: { rows: Row[]; business: boolean | null }) {
  const [chosen, setChosen] = useState<keyof typeof ABOUT | null>(null);
  // Until someone chooses, the columns follow the filters. `business` is null while there are no such figures.
  const about = business === null ? "price" : (chosen ?? (business ? "business" : "price"));
  const columns = about === "business" ? BUSINESS : COLUMNS;
  const [sort, setSort] = useState<{ key: keyof Row; down: boolean }>({ key: "market_cap", down: true });
  const [count, setCount] = useState(50);
  const sorted = useMemo(
    () =>
      [...rows].sort((a, b) => {
        const [x, y] = [a[sort.key], b[sort.key]];
        if (x == null || y == null) return x == null ? (y == null ? 0 : 1) : -1; // blanks always last
        const order = typeof x === "string" ? x.localeCompare(String(y)) : Number(x) - Number(y);
        return sort.down ? -order : order;
      }),
    [rows, sort],
  );
  const header = (key: keyof Row, label: string) => (
    <th key={key} scope="col" aria-sort={sort.key === key ? (sort.down ? "descending" : "ascending") : "none"}>
      <button type="button" onClick={() => setSort({ key, down: sort.key === key ? !sort.down : key !== "name" })}>
        {label}
      </button>
    </th>
  );
  return (
    <>
      {business !== null && (
        <div className="columns">
          <Segments label="Columns" options={ABOUT} value={about} onChange={setChosen} />
        </div>
      )}
      <div className="scroll" tabIndex={0} role="region" aria-label="Matching companies">
        <table className="ledger">
          <thead>
            <tr>
              {header("name", "Company")}
              {columns.map((c) => header(c.key, c.label))}
            </tr>
          </thead>
          <tbody>
            {sorted.slice(0, count).map((r) => (
              <tr key={r.symbol}>
                <th scope="row">
                  <Link to={`/company/${r.symbol}`}>
                    <strong>{r.symbol}</strong> {r.name}
                  </Link>
                </th>
                {columns.map((c) => (
                  <td key={c.key}>{c.show(r)}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {sorted.length > count && (
        <button type="button" onClick={() => setCount(count + 100)}>
          Show more ({(sorted.length - count).toLocaleString("en-US")} left)
        </button>
      )}
    </>
  );
}

function Screens({ filters, filtering, renewing }: { filters: Filters; filtering: boolean; renewing: boolean }) {
  const { data: fresh, error, reload } = useApi<Screen[]>(renewing ? "/screens" : "/screens?wait=true");
  // The list stays while the companies in it are counted again.
  const [data, setData] = useState<Screen[]>();
  useEffect(() => {
    if (fresh) setData(fresh);
  }, [fresh]);
  const [, setParams] = useSearchParams();
  const [name, setName] = useState("");
  const [problem, setProblem] = useState<string | null>(null);

  async function run(action: Promise<unknown>) {
    setProblem(null);
    try {
      await action;
      reload();
      return true;
    } catch (e) {
      setProblem((e as Error).message);
      return false;
    }
  }

  return (
    <section className="screens" aria-label="Saved screens">
      {data?.map((s) => (
        <div key={s.id} className="screen">
          <button type="button" className="link" onClick={() => setParams(toParams(s.filters))}>
            {s.name}
          </button>
          <span>{s.matches.length} companies</span>
          {s.changed_at && (
            <span>
              {s.entered.length > 0 && `Joined: ${s.entered.join(", ")}. `}
              {s.departed.length > 0 && `Left: ${s.departed.join(", ")}. `}
              Changed {new Date(s.changed_at).toLocaleString("en-US", { dateStyle: "medium", timeStyle: "short" })}
            </span>
          )}
          <button
            type="button"
            className="link quiet"
            aria-label={`Delete ${s.name}`}
            onClick={() => run(request(`/screens/${s.id}`, { method: "DELETE" }))}
          >
            Delete
          </button>
        </div>
      ))}
      {filtering && (
        <form
          onSubmit={async (e) => {
            e.preventDefault();
            if (await run(request("/screens", { method: "POST", body: JSON.stringify({ name, filters }) }))) setName("");
          }}
        >
          <label>
            Save these filters as{" "}
            <input value={name} onChange={(e) => setName(e.target.value)} maxLength={60} required placeholder="Cheap and rising" />
          </label>
          <button type="submit">Save screen</button>
        </form>
      )}
      {(problem ?? error) && <Failed message={(problem ?? error)!} />}
    </section>
  );
}

/** The day in one line: how many stocks rose, and which moved most. */
function Day({ data, rows, wide, failed }: { data: MarketData; rows: Row[]; wide: boolean; failed: boolean }) {
  const known = rows.filter((r) => r.change_pct != null).sort((a, b) => a.change_pct! - b.change_pct!);
  const rose = known.filter((r) => r.change_pct! >= 0.005).length;
  const fell = known.filter((r) => r.change_pct! <= -0.005).length;
  const level = known.length - rose - fell;
  // Tiny companies can double on a rumour, which says little about the day.
  const sized = wide ? known.filter((r) => r.market_cap! >= 1e9) : known;
  const [worst, best] = [sized[0], sized.at(-1)];
  return (
    <header className="page-head day">
      <div>
        <h1>
          {count(rose)} of {count(known.length)} {wide ? "US" : <>S&amp;P&nbsp;500</>} stocks rose <Help id="market-map" />
        </h1>
        <p>
          {data.renewing ? (
            <span role="status">
              {failed ? "New prices did not arrive" : "Getting new prices"}. These are from {moment(data.as_of)}
            </span>
          ) : (
            <>
              {data.old && <strong className="error">These prices are out of date. </strong>}
              {data.market_open ? "Market open. Prices may be delayed" : "Market closed"}. Last trade {moment(data.as_of)}
            </>
          )}
        </p>
      </div>
      {sized.length > 0 && (
        <div>
          <div className="breadth" aria-hidden="true">
            <i className="rose" style={{ flexGrow: rose }} />
            {level > 0 && <i className="level" style={{ flexGrow: level }} />}
            <i className="fell" style={{ flexGrow: fell }} />
          </div>
          <div className="breadth-key">
            <span>
              {count(rose)} rose{level > 0 && `, ${count(level)} level`}
            </span>
            <span>{count(fell)} fell</span>
          </div>
          <p>
            Biggest moves{wide && " over $1B"}: <Link to={`/company/${best!.symbol}`}>{best!.symbol}</Link> <Change value={best!.change_pct} digits={1} />,{" "}
            <Link to={`/company/${worst.symbol}`}>{worst.symbol}</Link> <Change value={worst.change_pct} digits={1} />
          </p>
        </div>
      )}
    </header>
  );
}

/** The same heading while prices load. The last line says why it can take a while. */
function DayWaiting() {
  return (
    <header className="page-head day">
      <div>
        <h1>
          {"2,000 of 4,000 US stocks rose".split(" ").map((word, i) => (
            <Fragment key={i}>
              <Ghost>{word}</Ghost>{" "}
            </Fragment>
          ))}
        </h1>
        <p role="status">
          Loading the market. The first load of the day takes about 30 seconds.
        </p>
      </div>
      <div aria-hidden="true">
        <div className="breadth">
          <i className="ghost" style={{ flexGrow: 1 }} />
        </div>
        <div className="breadth-key">
          <Ghost>2,000 rose, 90 level</Ghost>
          <Ghost>2,000 fell</Ghost>
        </div>
        <p>
          <Ghost>Biggest moves: ABCD +10.0%, ABCD +10.0%</Ghost>
        </p>
      </div>
    </header>
  );
}

export function Market() {
  const { data: first, error, reload } = useApi<MarketData>("/market", true);
  // The prices from before are there at once. Newer ones for every company take some seconds.
  const newer = useApi<MarketData>(first?.renewing ? "/market?wait=true" : null);
  const data = newer.data ?? first;
  const [params, setParams] = useSearchParams();
  const key = params.toString();
  const filters = useMemo(() => toFilters(new URLSearchParams(key)), [key]);
  const filtering = active(filters).length > 0;
  const wide = filters.scope !== "sp500";
  const all = useMemo(() => (data ? inScope(data, filters.scope) : null), [data, filters.scope]);
  const rows = useMemo(() => (all ? matching(all, filters) : []), [all, filters]);
  // In the S&P 500, filters dim the other cells. In the whole market, the map is drawn from what matches.
  const redrawn = wide && rows.length > 0;
  const matches = useMemo(() => (filtering && !redrawn ? new Set(rows.map((r) => r.symbol)) : null), [filtering, redrawn, rows]);
  const cells = useMemo(() => all && (wide ? largest(redrawn ? rows : all) : all), [all, wide, redrawn, rows]);
  const change = (next: Filters) => setParams(toParams(next), { replace: true });

  useEffect(() => {
    document.title = "Market map and screener | MMI";
  }, []);

  const ready = data?.strength.state === "ready";
  const coming = data?.strength.state === "coming";
  useEffect(() => {
    if (!coming) return;
    const timer = setInterval(reload, 15_000);
    return () => clearInterval(timer);
  }, [coming]);

  if (error) return <Failed message={error} retry={reload} />;
  return (
    <>
      {data && all ? <Day data={data} rows={all} wide={wide} failed={!!newer.error} /> : <DayWaiting />}
      <FilterBar rows={all} strength={data?.strength.state ?? null} filters={filters} onChange={change} />
      <MarketMap
        plan={PRICES}
        rows={cells}
        note={wide && (redrawn ? rows : (all ?? [])).length > CELLS ? `The ${CELLS} largest are drawn. All are in the table.` : undefined}
        matches={matches}
        sector={filters.sectors.length === 1 ? filters.sectors[0] : null}
        onSector={(s) => change({ ...filters, sectors: s ? [s] : [] })}
      />
      {data && <Screens filters={filters} filtering={filtering} renewing={!!data.renewing} />}
      {/* Someone who filters wants the table, so nothing stands before it. */}
      {data && !filtering && <BigInvestors />}
      {data && !filtering && <JustListed />}
      {data && !filtering && <ListedSoon />}
      {!data ? (
        <GhostRows count={12} />
      ) : rows.length ? (
        <Table rows={rows} business={ready ? aboutBusiness(filters) : null} />
      ) : (
        <>
          <p className="notice">No company matches every filter.</p>
          <NoMatch rows={all ?? []} filters={filters} onChange={change} />
        </>
      )}
    </>
  );
}
