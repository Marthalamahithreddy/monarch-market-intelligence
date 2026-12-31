import { type ReactNode, useEffect, useMemo, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Change, Failed, Loading } from "../components/Bits";
import { Help } from "../components/Help";
import { More } from "../components/More";
import { Search } from "../components/Search";
import { SavedRivals, SaveRivals } from "../components/Rivals";
import { type Measure, Standing } from "../components/Standing";
import { Alike, TogetherPast } from "../components/TogetherPast";
import { TogetherYears } from "../components/TogetherYears";
import { AllYears, YearBars, yearsOf } from "../components/YearBars";
import { YearTable } from "../components/YearTable";
import { type Compared, type ComparedPast, type Line, request, SITE, useApi, type Year } from "../lib/api";
import { compact, day, LINES, lineValue, money, moneyName, number, percent } from "../lib/format";
import { useWatchlist } from "../lib/watch";

const MAX = 5;
/** All of them are also on the website, which has fewer companies. */
const READY: [string, string[]][] = [
  ["Coke or Pepsi", ["KO", "PEP"]],
  ["Five big tech companies", ["NVDA", "MSFT", "AAPL", "AMZN", "META"]],
  ["Chip makers", ["NVDA", "AVGO", "AMD", "TXN"]],
  ["Big banks", ["JPM", "BAC", "GS", "MS"]],
  ["Shops", ["WMT", "COST", "HD", "AMZN"]],
  ["Medicine makers", ["LLY", "JNJ", "ABBV", "MRK", "PFE"]],
  ["Oil companies", ["XOM", "CVX", "COP"]],
  ["Phone companies", ["T", "VZ"]],
];

type Row = {
  name: string;
  value: (c: Compared) => number | null | undefined;
  show: (c: Compared) => ReactNode;
  /** Which end is clearly better. Left out where it depends. */
  best?: "high" | "low";
};
const latest = (c: Compared): Year => c.annual.at(-1)!;

/** Sales growth a year over five years. Null when either end is not above zero. */
function growth5(c: Compared): number | null {
  const years = yearsOf(c, true);
  const [then, now] = [years.at(-6)?.revenue, years.at(-1)?.revenue];
  return then && now && then > 0 && now > 0 ? ((now / then) ** (1 / 5) - 1) * 100 : null;
}

const fromReport = (line: Line, best?: Row["best"]): Row => ({
  name: LINES[line].label,
  value: (c) => latest(c)[line],
  best,
  show: (c) => {
    const { [line]: value, sources } = latest(c);
    const text = lineValue(line, value, c.currency ?? "USD");
    const dollars = c.in_dollars && value != null && LINES[line].kind === "money" ? compact(value * c.in_dollars, "$") : null;
    const about = dollars && <small className="fine"> about {dollars}</small>;
    return sources[line] && value != null ? (
      <a href={sources[line]} target="_blank" rel="noreferrer">
        {text}
        {about}
      </a>
    ) : (
      <>
        {text}
        {about}
      </>
    );
  },
});
const plain = (name: string, value: Row["value"], text: (v: number | null | undefined) => ReactNode, best?: Row["best"]): Row => ({
  name,
  value,
  best,
  show: (c) => text(value(c)),
});

function tableOf(past?: ComparedPast): [string, Row[]][] {
  const now = (c: Compared) => past?.now[c.symbol];
  const business: [string, Row[]] = [
    "The business, in its latest year",
    [
      { name: "Year ending", value: () => null, show: (c) => day(latest(c).period_end, "month") },
      fromReport("revenue"),
      fromReport("revenue_growth", "high"),
      plain("Sales growth a year, over 5 years", growth5, (v) => percent(v, 1), "high"),
      fromReport("gross_margin", "high"),
      fromReport("operating_margin", "high"),
      fromReport("net_margin", "high"),
      fromReport("free_cash_flow"),
      fromReport("return_on_equity"),
      fromReport("debt"),
    ],
  ];
  if (SITE) return [business];
  const gains = (["1y", "5y", "10y"] as const).filter((k) => past?.periods[k]);
  const five = past?.periods["5y"] ?? past?.periods.all;
  return [
    [
      "The price now",
      [
        plain("Price", (c) => c.price, money),
        plain("Today", (c) => c.change_pct, (v) => <Change value={v} />),
        plain("Below its 52-week high", (c) => (c.price && c.high_52w ? Math.max(0, (1 - c.price / c.high_52w) * 100) : null), (v) => percent(v, 0)),
        plain("Company value", (c) => c.market_cap, (v) => compact(v, "$")),
      ],
    ],
    [
      "What you pay for it",
      [
        plain("Price to earnings", (c) => c.pe, (v) => number(v, 1)),
        plain("Its usual one, over 5 years", (c) => now(c)?.usual_pe, (v) => number(v, 1)),
        plain("Dividends a year", (c) => now(c)?.yield, (v) => (v === 0 ? "None" : percent(v, 1))),
      ],
    ],
    business,
    ...(past && five
      ? ([
          [
            "The share, with dividends",
            [
              ...gains.map((k) =>
                plain(k === "1y" ? "Over 1 year" : `Over ${parseInt(k)} years`, (c) => past.periods[k]!.results[c.symbol]?.gain, (v) => <Change value={v} digits={0} />, "high"),
              ),
              plain(
                past.periods["5y"] ? "Worst fall in 5 years" : `Worst fall since ${day(five.since, "month")}`,
                (c) => five.results[c.symbol]?.fall,
                (v) => percent(v, 0),
                "high",
              ),
            ],
          ],
        ] as [string, Row[]][])
      : []),
  ];
}

/** The place of the best value, if there is a single one. */
function bestOf(row: Row, companies: Compared[]): number {
  const known = companies.map(row.value).filter((v): v is number => v != null);
  if (!row.best || known.length < 2) return -1;
  const top = row.best === "high" ? Math.max(...known) : Math.min(...known);
  return known.filter((v) => v === top).length === 1 ? companies.findIndex((c) => row.value(c) === top) : -1;
}

/** 2.3%, and 18% */
const short = (v: number) => percent(v, Math.abs(v) < 10 ? 1 : 0);

function measuresOf(companies: Compared[], colors: Record<string, string>, past?: ComparedPast): Measure[] {
  const five = past?.periods["5y"];
  const all: [string, Row["value"], (v: number) => string, (best: string, worst: string) => string, "high" | "low"][] = [
    ["Growth", (c) => latest(c).revenue_growth, short, (a) => `${a} grew its sales the most in its latest year.`, "high"],
    ["Steady growth", growth5, short, (a) => `${a} grew its sales the most a year, over five years.`, "high"],
    ["Profit", (c) => latest(c).net_margin, short, (a) => `${a} keeps the most profit of each $100 of sales.`, "high"],
  ];
  if (!SITE) {
    all.push(
      ["Price", (c) => c.pe, (v) => number(v, 0), (a, z) => `${a} costs the least for each $1 of yearly profit, and ${z} the most.`, "low"],
      ["For its owners", (c) => five?.results[c.symbol]?.gain, short, (a) => `${a} gained the most in five years, with dividends.`, "high"],
      ["Falls", (c) => five?.results[c.symbol]?.fall, short, (a) => `${a} had the smallest worst fall in five years.`, "high"],
    );
  }
  return all.flatMap(([title, value, format, says, best]) => {
    const values = companies.flatMap((c) => {
      const v = value(c);
      return v == null ? [] : [{ symbol: c.symbol, color: colors[c.symbol], value: v }];
    });
    if (values.length < 2) return [];
    const ranked = [...values].sort((a, b) => (best === "high" ? b.value - a.value : a.value - b.value));
    const without = companies.filter((c) => value(c) == null).map((c) => c.symbol);
    const missing = without.length ? ` There is no figure for ${without.join(" and ")}${title === "Price" ? ", which can mean a loss" : ""}.` : "";
    return [{ title, format, values, says: says(ranked[0].symbol, ranked.at(-1)!.symbol) + missing }];
  });
}

function SideBySide({ companies, colors, past }: { companies: Compared[]; colors: Record<string, string>; past?: ComparedPast }) {
  const foreign = companies.filter((c) => c.currency && c.currency !== "USD");
  return (
    <section>
      <h2>Side by side</h2>
      <div className="scroll" tabIndex={0} role="region" aria-label="Comparison">
        <table className="ledger versus">
          <thead>
            <tr>
              <th scope="col">
                <span className="hidden">Figure</span>
              </th>
              {companies.map((c) => (
                <th key={c.symbol} scope="col">
                  <Link to={`/company/${c.symbol}`}>
                    <i style={{ background: `var(${colors[c.symbol]})` }} />
                    {c.symbol}
                  </Link>
                </th>
              ))}
            </tr>
          </thead>
          {tableOf(past).map(([group, rows]) => (
            <tbody key={group}>
              <tr className="group-row">
                <th scope="rowgroup" colSpan={companies.length + 1}>
                  {group}
                </th>
              </tr>
              {rows.map((row) => {
                const best = bestOf(row, companies);
                return (
                  <tr key={row.name}>
                    <th scope="row">{row.name}</th>
                    {companies.map((c, i) => (
                      <td key={c.symbol} className={i === best ? "best" : undefined}>
                        {i === best ? <span title="The best of these">{row.show(c)}</span> : row.show(c)}
                      </td>
                    ))}
                  </tr>
                );
              })}
            </tbody>
          ))}
        </table>
      </div>
      <p className="fine">
        {companies.length > 1 && "A shaded figure is the best in its row. Rows without one, such as debt, have no simple better or worse. "}
        {foreign.map((c) => `${c.name} reports in ${moneyName(c.currency!)}.${c.in_dollars ? " Next to each amount is what it is about in US dollars, at the latest rate." : ""} `)}
      </p>
    </section>
  );
}

/** What to compare, for someone who has nothing in mind yet. */
function Ideas({ show }: { show: (list: string[]) => void }) {
  const { data } = useWatchlist();
  const [note, setNote] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const watched = data?.stocks.filter((s) => !s.fund).map((s) => s.symbol) ?? [];
  const own: [string, string[]][] = [
    ["Your watchlist", watched],
    ...(data?.groups ?? []).map((g): [string, string[]] => [g.name, g.symbols.filter((s) => watched.includes(s))]),
  ];
  async function useMine() {
    setNote(null);
    setBusy(true);
    try {
      const mine = await request<string[]>("/compare/mine");
      if (mine.length) show(mine);
      else setNote("You have no companies in your portfolio yet.");
    } catch (e) {
      setNote((e as Error).message);
    }
    setBusy(false);
  }
  const idea = ([name, symbols]: [string, string[]]) => (
    <li key={name}>
      <button type="button" onClick={() => show(symbols.slice(0, MAX))}>
        <strong>{name}</strong>
        {symbols.slice(0, MAX).join(", ")}
      </button>
    </li>
  );
  return (
    <>
      {!SITE && (
        <section>
          <h2>Yours</h2>
          <ul className="ideas">
            <li>
              <button type="button" disabled={busy} onClick={useMine}>
                <strong>What you own</strong>
                {busy ? "Looking at your portfolio" : "Your largest companies"}
              </button>
            </li>
            {own.filter(([, symbols]) => symbols.length > 1).map(idea)}
            <SavedRivals show={show} />
          </ul>
          {note && (
            <p className="fine" role="status">
              {note}
            </p>
          )}
        </section>
      )}
      <section>
        <h2>Ready to compare</h2>
        <ul className="ideas">{READY.map(idea)}</ul>
      </section>
    </>
  );
}

function Similar({ to, taken, add }: { to: string; taken: string[]; add: (symbol: string) => void }) {
  const { data } = useApi<{ symbol: string; name: string }[]>(`/compare/similar/${encodeURIComponent(to)}`);
  const left = data?.filter((c) => !taken.includes(c.symbol)) ?? [];
  if (!left.length) return null;
  return (
    <p className="similar">
      {SITE ? `In the same sector as ${to}:` : `Similar to ${to}:`}
      {left.map((c) => (
        <button key={c.symbol} type="button" title={c.name} aria-label={`Add ${c.name}`} onClick={() => add(c.symbol)}>
          + {c.symbol}
        </button>
      ))}
    </p>
  );
}

export function Compare() {
  const [params, setParams] = useSearchParams();
  const asked = params.get("tickers") ?? "";
  const tickers = useMemo(() => [...new Set(asked.split(",").filter(Boolean))].slice(0, MAX), [asked]);
  const query = tickers.map((t) => `tickers=${encodeURIComponent(t)}`).join("&");
  const { data, error, loading, reload } = useApi<Compared[]>(tickers.length ? `/compare?${query}` : null);
  const past = useApi<ComparedPast>(tickers.length && !SITE ? `/compare/past?${query}` : null);
  const show = (list: string[]) => setParams(list.length ? { tickers: list.join(",") } : {});
  const add = (s: string) => !tickers.includes(s) && show([...tickers, s]);
  useEffect(() => {
    document.title = "Compare companies | MMI";
  }, []);
  const [all, setAll] = useState(true);
  const good = useMemo(() => data?.filter((c) => !c.error && c.annual.length) ?? [], [data]);

  // A company keeps its colour when another one is taken away.
  const slots = useRef<(string | null)[]>(Array(MAX).fill(null));
  const colors = useMemo(() => {
    slots.current = slots.current.map((s) => (s && tickers.includes(s) ? s : null));
    for (const t of tickers) if (!slots.current.includes(t)) slots.current[slots.current.indexOf(null)] = t;
    return Object.fromEntries(tickers.map((t) => [t, `--co${slots.current.indexOf(t) + 1}`]));
  }, [tickers]);
  const measures = useMemo(() => measuresOf(good, colors, past.data), [good, colors, past.data]);
  const named = (t: string) => data?.find((c) => c.symbol === t && !c.error)?.name;
  const hasPast = past.data && Object.keys(past.data.periods).length > 0;

  return (
    <>
      <header className="page-head">
        <h1>
          Compare companies <Help id="compare" />
        </h1>
        <p>{SITE ? "See who grows and who keeps the most profit." : "See who grows, who earns, what each one costs and what it did for its owners."} Up to five at a time.</p>
      </header>
      <div className="picker rivals">
        {tickers.map((t) => (
          <button key={t} type="button" aria-label={`Remove ${t}`} onClick={() => show(tickers.filter((x) => x !== t))}>
            <i style={{ background: `var(${colors[t]})` }} />
            <strong>{t}</strong>
            <span className="full-name">{named(t)}</span> <span aria-hidden="true">×</span>
          </button>
        ))}
        {tickers.length < MAX && <Search label="Add a company" placeholder="Add a company" onPick={add} />}
      </div>
      {tickers.length > 0 && tickers.length < MAX && <Similar to={tickers[0]} taken={tickers} add={add} />}
      {tickers.length > 1 && !SITE && <SaveRivals tickers={tickers} />}
      {!tickers.length && <Ideas show={show} />}
      {error && <Failed message={error} retry={reload} />}
      {data
        ?.filter((c) => c.error)
        .map((c) => (
          <Failed key={c.symbol} message={c.error!} />
        ))}
      {hasPast && <TogetherPast data={past.data!} colors={colors} />}
      {past.loading && <Loading>Reading past prices.</Loading>}
      {past.error && <Failed message={past.error} retry={past.reload} />}
      {past.data && past.data.missing.length > 0 && past.data.missing.length < tickers.length && (
        <p className="fine">No past prices could be loaded for {past.data.missing.join(" and ")}.</p>
      )}
      {loading && <Loading>Reading annual reports for {tickers.join(", ")}.</Loading>}
      {good.length > 0 && (
        <>
          {measures.length > 0 && (
            <section>
              <h2>Where each one stands</h2>
              <Standing measures={measures} />
            </section>
          )}
          <SideBySide companies={good} colors={colors} past={past.data} />
          <TogetherYears companies={good} colors={colors} />
        </>
      )}
      {past.data?.alike && <Alike data={past.data.alike} />}
      {good.length > 0 && (
        <More>
          {hasPast && (
            <section>
              <h2>Year by year</h2>
              <YearTable
                years={past.data!.years}
                names={{ ...Object.fromEntries(good.filter((c) => !past.data!.missing.includes(c.symbol)).map((c) => [c.symbol, c.symbol])), [past.data!.fund]: "S&P 500 fund" }}
              />
            </section>
          )}
          <AllYears
            all={all}
            most={Math.max(...good.map((c) => yearsOf(c, true).length))}
            shown={Math.max(...good.map((c) => c.annual.length))}
            onChange={setAll}
          />
          {(["revenue", "operating_margin"] as Line[]).map((line) => (
            <section key={line}>
              <h2>{LINES[line].label} by year</h2>
              <div className="bar-grid">
                {good.map((c) => (
                  <div key={c.symbol}>
                    <h3>{c.name}</h3>
                    <YearBars line={line} years={yearsOf(c, all)} currency={c.currency ?? "USD"} />
                  </div>
                ))}
              </div>
              <p className="fine">Each chart has its own scale.</p>
            </section>
          ))}
        </More>
      )}
    </>
  );
}
