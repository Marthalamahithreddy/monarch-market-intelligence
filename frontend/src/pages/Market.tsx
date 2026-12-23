import { useEffect, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Change, Failed, Loading } from "../components/Bits";
import { MarketMap } from "../components/MarketMap";
import { DEMO, type Filters, type Market as MarketData, request, type Row, type Screen, useApi } from "../lib/api";
import { compact, day, moment, money, number, percent } from "../lib/format";

type Choice = { value: string; label: string; min?: number; max?: number };
const CHOICES: { field: keyof Row; label: string; help: string; options: Choice[] }[] = [
  {
    field: "market_cap",
    label: "Company value",
    help: "Share price times the number of shares",
    options: [
      { value: "mega", label: "Over $200B", min: 2e11 },
      { value: "large", label: "$50B to $200B", min: 5e10, max: 2e11 },
      { value: "mid", label: "$10B to $50B", min: 1e10, max: 5e10 },
      { value: "small", label: "Under $10B", max: 1e10 },
    ],
  },
  {
    field: "pe",
    label: "Price to earnings",
    help: "What you pay for $1 of the last year's profit",
    options: [
      { value: "low", label: "Under 15", max: 15 },
      { value: "mid", label: "15 to 30", min: 15, max: 30 },
      { value: "high", label: "Over 30", min: 30 },
    ],
  },
  {
    field: "change_pct",
    label: "Today",
    help: "Change since the previous close",
    options: [
      { value: "up", label: "Up over 2%", min: 2 },
      { value: "down", label: "Down over 2%", max: -2 },
    ],
  },
  {
    field: "vs_sma50",
    label: "50-day average",
    help: "Price against its average of the last 50 trading days",
    options: [
      { value: "above", label: "Above", min: 0 },
      { value: "below", label: "Below", max: 0 },
    ],
  },
  {
    field: "vs_sma200",
    label: "200-day average",
    help: "Price against its average of the last 200 trading days",
    options: [
      { value: "above", label: "Above", min: 0 },
      { value: "below", label: "Below", max: 0 },
    ],
  },
  {
    field: "rsi14",
    label: "Momentum (RSI)",
    help: "0 to 100. Under 30 means it fell unusually fast, over 70 that it rose unusually fast",
    options: [
      { value: "low", label: "Under 30", max: 30 },
      { value: "high", label: "Over 70", min: 70 },
    ],
  },
  {
    field: "rel_volume",
    label: "Trading volume",
    help: "Today's volume against a usual day",
    options: [
      { value: "busy", label: "1.5x usual or more", min: 1.5 },
      { value: "very", label: "2x usual or more", min: 2 },
    ],
  },
  {
    field: "from_high",
    label: "Below 1-year high",
    help: "How far the price is under its highest point of the last year",
    options: [
      { value: "near", label: "Within 5%", min: -5 },
      { value: "off20", label: "20% or more", max: -20 },
      { value: "off40", label: "40% or more", max: -40 },
    ],
  },
];

function toFilters(params: URLSearchParams): Filters {
  const ranges: Filters["ranges"] = {};
  for (const { field, options } of CHOICES) {
    const chosen = options.find((o) => o.value === params.get(field));
    if (chosen) ranges[field] = { min: chosen.min ?? null, max: chosen.max ?? null };
  }
  const sector = params.get("sector");
  return { sectors: sector ? [sector] : [], ranges };
}

function toParams(filters: Filters): URLSearchParams {
  const params = new URLSearchParams();
  if (filters.sectors[0]) params.set("sector", filters.sectors[0]);
  for (const { field, options } of CHOICES) {
    const range = filters.ranges[field];
    const chosen = range && options.find((o) => (o.min ?? null) === range.min && (o.max ?? null) === range.max);
    if (chosen) params.set(field, chosen.value);
  }
  return params;
}

const COLUMNS: { key: keyof Row; label: string; show: (r: Row) => React.ReactNode }[] = [
  { key: "price", label: "Price", show: (r) => money(r.price) },
  { key: "change_pct", label: "Today", show: (r) => <Change value={r.change_pct} /> },
  { key: "market_cap", label: "Value", show: (r) => compact(r.market_cap, "$") },
  { key: "pe", label: "P/E", show: (r) => number(r.pe, 1) },
  { key: "vs_sma50", label: "vs 50-day", show: (r) => percent(r.vs_sma50, 1, true) },
  { key: "vs_sma200", label: "vs 200-day", show: (r) => percent(r.vs_sma200, 1, true) },
  { key: "rsi14", label: "RSI", show: (r) => number(r.rsi14, 0) },
  { key: "rel_volume", label: "Volume", show: (r) => (r.rel_volume == null ? "\u2013" : `${number(r.rel_volume, 1)}x`) },
  { key: "from_high", label: "From high", show: (r) => percent(r.from_high) },
];

function Table({ rows }: { rows: Row[] }) {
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
      <div className="scroll" tabIndex={0} role="region" aria-label="Matching companies">
        <table className="ledger">
          <thead>
            <tr>
              {header("name", "Company")}
              {COLUMNS.map((c) => header(c.key, c.label))}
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
                {COLUMNS.map((c) => (
                  <td key={c.key}>{c.show(r)}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {sorted.length > count && (
        <button type="button" onClick={() => setCount(count + 100)}>
          Show more ({sorted.length - count} left)
        </button>
      )}
    </>
  );
}

function Screens({ filters, filtering }: { filters: Filters; filtering: boolean }) {
  const { data, error, reload } = useApi<Screen[]>("/screens");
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
function Day({ data }: { data: MarketData }) {
  const known = data.rows.filter((r) => r.change_pct != null).sort((a, b) => a.change_pct! - b.change_pct!);
  const rose = known.filter((r) => r.change_pct! >= 0.005).length;
  const fell = known.filter((r) => r.change_pct! <= -0.005).length;
  const level = known.length - rose - fell;
  const [worst, best] = [known[0], known.at(-1)];
  return (
    <header className="page-head day">
      <div>
        <h1>
          {rose} of {known.length} {DEMO ? "large US stocks" : "S&P\u00a0500 stocks"} rose
        </h1>
        <p>
          {data.old && <strong className="error">These prices are out of date. </strong>}
          {DEMO
            ? `Simulated prices, saved on ${day(data.as_of)}`
            : `${data.market_open ? "Market open. Prices may be delayed" : "Market closed"}. Last trade ${moment(data.as_of)}`}
        </p>
      </div>
      {known.length > 0 && (
        <div>
          <div className="breadth" aria-hidden="true">
            <i className="rose" style={{ flexGrow: rose }} />
            {level > 0 && <i className="level" style={{ flexGrow: level }} />}
            <i className="fell" style={{ flexGrow: fell }} />
          </div>
          <div className="breadth-key">
            <span>
              {rose} rose{level > 0 && `, ${level} level`}
            </span>
            <span>{fell} fell</span>
          </div>
          <p>
            Biggest moves: <Link to={`/company/${best!.symbol}`}>{best!.symbol}</Link> <Change value={best!.change_pct} digits={1} />,{" "}
            <Link to={`/company/${worst.symbol}`}>{worst.symbol}</Link> <Change value={worst.change_pct} digits={1} />
          </p>
        </div>
      )}
    </header>
  );
}

export function Market() {
  const { data, error, reload } = useApi<MarketData>("/market");
  const [params, setParams] = useSearchParams();
  const [found, setFound] = useState<{ key: string; symbols: Set<string> } | null>(null);
  const [failed, setFailed] = useState<string | null>(null);
  const key = params.toString();
  const filters = useMemo(() => toFilters(new URLSearchParams(key)), [key]);
  const filtering = filters.sectors.length > 0 || Object.keys(filters.ranges).length > 0;

  useEffect(() => {
    document.title = "Market map and screener | MMI";
  }, []);

  useEffect(() => {
    setFailed(null);
    if (!filtering || !data) return;
    const abort = new AbortController();
    request<{ symbols: string[] }>("/screen", {
      method: "POST",
      body: JSON.stringify(filters),
      signal: abort.signal,
    })
      .then((r) => setFound({ key, symbols: new Set(r.symbols) }))
      .catch((e: Error) => e.name !== "AbortError" && setFailed(e.message));
    return () => abort.abort();
  }, [filters, filtering, key, data]);

  if (error) return <Failed message={error} retry={reload} />;
  if (!data) {
    return (
      <div className="wing wait">
        <Loading>
          {DEMO ? "Loading companies." : "Loading 500 companies. The first load of the day takes about 30 seconds."}
        </Loading>
      </div>
    );
  }

  // While a new filter is loading, keep showing the previous matches.
  const matches = filtering ? (found?.symbols ?? null) : null;
  const checking = filtering && !failed && found?.key !== key;
  const rows = matches ? data.rows.filter((r) => matches.has(r.symbol)) : data.rows;
  const sectors = [...new Set(data.rows.map((r) => r.sector))].sort();
  const set = (field: string, value: string) => {
    const next = new URLSearchParams(params);
    if (value) next.set(field, value);
    else next.delete(field);
    setParams(next, { replace: true });
  };

  return (
    <>
      <Day data={data} />
      <MarketMap
        rows={data.rows}
        matches={matches}
        sector={sectors.find((s) => s === params.get("sector")) ?? null}
        onSector={(s) => set("sector", s ?? "")}
      />
      <form className="chips" aria-label="Filters" onSubmit={(e) => e.preventDefault()}>
        <label className={params.get("sector") ? "on" : undefined}>
          <span>Sector</span>
          <select value={params.get("sector") ?? ""} onChange={(e) => set("sector", e.target.value)}>
            <option value="">Any</option>
            {sectors.map((s) => (
              <option key={s}>{s}</option>
            ))}
          </select>
        </label>
        {CHOICES.map((c) => (
          <label key={c.field} title={c.help} className={params.get(c.field) ? "on" : undefined}>
            <span>{c.label}</span>
            <select value={params.get(c.field) ?? ""} onChange={(e) => set(c.field, e.target.value)}>
              <option value="">Any</option>
              {c.options.map((o) => (
                <option key={o.value} value={o.value}>
                  {o.label}
                </option>
              ))}
            </select>
          </label>
        ))}
      </form>
      <div className="results">
        <p role="status">
          {checking ? (
            "Checking the filters."
          ) : (
            <>
              <strong>{rows.length}</strong> {rows.length === 1 ? "company" : "companies"}
              {filtering && (rows.length === 1 ? " matches" : " match")}
            </>
          )}
        </p>
        {filtering && (
          <button type="button" className="link" onClick={() => setParams({}, { replace: true })}>
            Clear filters
          </button>
        )}
      </div>
      {failed && <Failed message={failed} />}
      <Screens filters={filters} filtering={filtering} />
      {rows.length ? (
        <Table rows={rows} />
      ) : (
        <p className="notice">No company passes every filter. Set one of them back to Any.</p>
      )}
    </>
  );
}
