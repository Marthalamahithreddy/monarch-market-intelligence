import { Fragment, lazy, type ReactNode, Suspense, useCallback, useLayoutEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { type Changes, type Financials, type SalesParts as PartsData, type Line, SITE, useApi, type Year } from "../lib/api";
import { day, LINES, lineValue, moneyName } from "../lib/format";
import { Change, Failed, Loading } from "./Bits";
import { DebtDue, DebtNotes } from "./DebtDue";
import { Help } from "./Help";
import { PhraseSearch } from "./PhraseSearch";
import { Boasts, OwnFigures } from "./ReportText";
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
  const foreign = currency === "USD" ? null : currency;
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
                  const text = lineValue(line, y[line], foreign);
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
        {currency && `Amounts are in ${moneyName(currency)}. `}
        {linked
          ? "Underlined numbers open the SEC filing they come from. Percentages are calculated from those numbers. Debt leaves out most leases. Share counts and earnings per share are adjusted for later stock splits."
          : "Source: Yahoo Finance. Percentages are calculated from these numbers."}
      </p>
    </>
  );
}

/** True once a place on this company's page is about to come into view. Comparing reports is work that few visits need. */
function useNear(symbol: string): [boolean, (place: HTMLElement | null) => void] {
  const [near, setNear] = useState<string | null>(null);
  const now = useRef(symbol);
  now.current = symbol;
  const watch = useRef<IntersectionObserver>(null);
  const place = useCallback((element: HTMLElement | null) => {
    if (!element) return;
    watch.current ??= new IntersectionObserver((seen) => seen.some((s) => s.isIntersecting) && setNear(now.current), { rootMargin: "300px" });
    watch.current.observe(element);
  }, []);
  return [near === symbol, place];
}

/** Where the company's own words moved: figures that count something else, and claims it no longer makes. */
function NewWords({ symbol, data, error, reload }: { symbol: string; data?: Changes; error?: string; reload: () => void }) {
  const [draft, setDraft] = useState("");
  const [asked, ask] = useState("");
  const search = useRef<HTMLDivElement>(null);
  const reports = data?.reports ?? [];
  const own = reports.flatMap((r) =>
    (r.measures ?? []).map((m) => ({ ...m, from: `${r.now.form === "10-K" ? "Annual" : "Quarterly"} report of ${day(r.now.filed)}` })),
  );
  const claims = reports.find((r) => r.boasts?.length);
  // The website's comparisons saved before v2.5 lack this part.
  if (data && !reports.some((r) => r.measures)) return null;
  return (
    <section>
      <h2 data-part="Its words">
        What it says differently <Help id="says-differently" />
      </h2>
      {error ? <Failed message={error} retry={reload} /> : !data && <Loading>Comparing the latest reports.</Loading>}
      {own.length > 0 && (
        <div className="new-passages">
          <h3>Its own figures count something else</h3>
          <OwnFigures changed={own} />
        </div>
      )}
      {claims && (
        <div className="new-passages">
          <h3>Claims that are gone</h3>
          <Boasts
            gone={claims.boasts!}
            ask={
              SITE
                ? undefined
                : (phrase) => {
                    setDraft(phrase);
                    ask(phrase);
                    search.current?.scrollIntoView({ block: "center" });
                  }
            }
          />
          <p className="fine">
            They were in the annual report a year before, and are not in{" "}
            <a href={claims.now.url} target="_blank" rel="noreferrer">
              the one of {day(claims.now.filed)}
            </a>
            . It does not say why.
          </p>
        </div>
      )}
      {data && !own.length && !claims && <p>MMI found no claim that is gone, and none of its own figures counts something else.</p>}
      {/* The website has no server to ask. */}
      {!SITE && (
        <div ref={search}>
          <PhraseSearch symbol={symbol} draft={draft} setDraft={setDraft} asked={asked} ask={ask} />
        </div>
      )}
      <p className="actions">
        <Link to={`/changes/${symbol}`}>See everything that changed in its reports</Link>
      </p>
    </section>
  );
}

/** The sections that a company's reports fill, in the order in which they usually stand. */
const FILLED = ["financials", "debt", "sales", "valuation", "quarter", "words", "filings"] as const;
type Filled = Record<(typeof FILLED)[number], ReactNode>;
type Of = { symbol: string; currency: string | null; of: ReturnType<typeof useApi<Financials>> };

/**
 * What the company reported: all the years there are or the last ten, the latest quarter and recent filings.
 * Until the reports are read, there is only a note that says so.
 */
export function useNumbers({ symbol, currency: known, of }: Of): { sections: Filled } | { sections: null; note: ReactNode } {
  const { data, error, reload } = of;
  // The newest annual report's own page. Both the split of the sales and the debt read it.
  const page = useApi<PartsData>(data?.source === "sec" ? `/company/${symbol}/parts` : null);
  const [near, place] = useNear(symbol);
  const words = useApi<Changes>(data?.source === "sec" && near ? `/company/${symbol}/changes` : null);
  const [tenFor, setTenFor] = useState<string | null>(null); // the company that shows only its last ten years
  const all = tenFor !== symbol;
  if (error) return { sections: null, note: <Failed message={error} retry={reload} /> };
  if (!data) return { sections: null, note: <Loading>Reading annual reports.</Loading> };
  const years = yearsOf(data, all);
  const currency = data.currency ?? known;
  const sections: Filled = {
    financials: (
      <section>
        <h2 data-part="Financials">{years.length} years of financials <Help id="financials" /></h2>
        {data.note && <p className="notice">{data.note}</p>}
        <AllYears all={all} most={yearsOf(data, true).length} shown={data.annual.length} onChange={(all) => setTenFor(all ? null : symbol)} />
        <div className="bar-grid">
          {BARS.map((line) => (
            <YearBars key={line} line={line} years={years} currency={currency} />
          ))}
        </div>
        <YearTable years={years} linked={data.source === "sec"} currency={currency} />
      </section>
    ),
    debt: data.source === "sec" && (
      <DebtDue of={data.debt_due} known={data.debt_known} said={page.data?.report?.debt} own={page.data?.report?.own_now} ownBefore={page.data?.report?.own_loans}>
        <div ref={place}>
          <DebtNotes {...words} />
        </div>
      </DebtDue>
    ),
    sales: data.source === "sec" && <SalesParts data={page.data} error={page.error} currency={currency} />,
    valuation: !SITE && data.valuation.length > 0 && (
      <Suspense fallback={null}>
        <Valuation points={data.valuation} />
      </Suspense>
    ),
    quarter: data.quarter && (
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
                  <td>{lineValue(l.line, l.year_ago, currency)}</td>
                  <td>
                    <strong>{lineValue(l.line, l.now, currency)}</strong>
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
    ),
    words: data.source === "sec" && (
      <div ref={place}>
        <NewWords symbol={symbol} {...words} />
      </div>
    ),
    filings: data.filings.length > 0 && (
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
    ),
  };
  return { sections };
}

/** All of them below each other, as on the website, where the page cannot be arranged. */
export function Numbers(props: Of) {
  const found = useNumbers(props);
  if (!found.sections) return found.note;
  return FILLED.map((id) => <Fragment key={id}>{found.sections[id]}</Fragment>);
}

/** Every one of them for a page in someone's own order. While they are read, the first that shows says so. */
export function whileRead(found: ReturnType<typeof useNumbers>, { sections, away }: { sections: string[]; away: string[] }): Filled {
  if (found.sections) return found.sections;
  const first = sections.find((id) => !away.includes(id) && (FILLED as readonly string[]).includes(id));
  return Object.fromEntries(FILLED.map((id) => [id, id === first || away.includes(id) ? found.note : null])) as Filled;
}
