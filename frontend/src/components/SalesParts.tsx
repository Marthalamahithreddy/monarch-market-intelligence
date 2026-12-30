import { useState } from "react";
import { type PartProfits, type SalesPart, type SalesParts as Data, SITE } from "../lib/api";
import { compact, day, moneyName, percent, sign } from "../lib/format";
import { Change, Loading } from "./Bits";
import { Help } from "./Help";
import { Segments } from "./Segments";

type Kind = "products" | "parts" | "regions";
const KINDS: Record<Kind, string> = { products: "Products", parts: "Parts", regions: "Regions" };
const COUNTRIES = new Intl.DisplayNames("en", { type: "region" });
const nameOf = (p: SalesPart) => (p.country ? (COUNTRIES.of(p.country) ?? p.name) : p.name);

/** The name inside a sentence: "the United States", or "other countries". */
function inSentence(p: SalesPart) {
  const name = nameOf(p);
  if (/^(United|Netherlands|Philippines)/.test(name) && p.country) return `the ${name}`;
  return /^(Other|All other|Outside|Rest) \w/i.test(name) ? name[0].toLowerCase() + name.slice(1) : name;
}

/** Points by which the largest part's share must have moved in two years to be mentioned. */
const SHIFT = 5;

/** A small part is not nothing. */
const shareText = (v: number) => (v > 0 && v < 0.5 ? "< 1%" : percent(v, 0));

const isRest = (p: { name: string; correction?: boolean }) => !!p.correction || /^((all )?other|rest)\b/i.test(p.name);
const inOrder = (rows: SalesPart[]) =>
  [...rows].sort((a, b) => Number(isRest(a)) - Number(isRest(b)) || Number(!!a.correction) - Number(!!b.correction) || (b.now ?? 0) - (a.now ?? 0));

/** The largest part, and the one behind more than half of the growth, if there is one. */
function InShort({ rows, now, before, earlier }: { rows: SalesPart[]; now: number; before: number; earlier: number | null }) {
  const parts = rows.filter((p) => !p.correction);
  const moved = (p: SalesPart) => (p.now ?? 0) - (p.before ?? 0);
  const [largest] = [...parts].sort((a, b) => (b.now ?? 0) - (a.now ?? 0));
  const grew = now - before;
  const [most] = [...parts].sort((a, b) => (moved(b) - moved(a)) * Math.sign(grew || 1));
  const clear = Math.abs(grew) >= 0.01 * before && moved(most) / grew > 0.5;
  const share = (100 * (largest.now ?? 0)) / now;
  const then = earlier && largest.earlier != null ? (100 * largest.earlier) / earlier : null;
  const shifted = then != null && Math.abs(share - then) >= SHIFT;
  return (
    <p>
      <strong>
        The largest is {inSentence(largest)}, with {percent(share, 0)} of sales{shifted && `, after ${percent(then, 0)} two years before`}.
      </strong>{" "}
      {clear &&
        (most === largest
          ? `Most of the ${grew > 0 ? "growth" : "decline"} came from it too.`
          : `Most of the ${grew > 0 ? "growth" : "decline"} came from ${inSentence(most)}.`)}
    </p>
  );
}

type TableData = { rows: SalesPart[]; now: number; before: number; earlier: number | null; until: string; amount: (v: number | null) => string };

function Table({ rows, now, before, earlier, until, amount }: TableData) {
  const change = (a: number | null, b: number | null) => (a != null && a >= 0 && b != null && b > 0 ? 100 * (a / b - 1) : null);
  const share = (p: SalesPart) => (100 * (p.now ?? 0)) / now;
  return (
    <div className="scroll" tabIndex={0} role="region" aria-label="Where the sales come from">
      <table className="ledger narrow">
        <thead>
          <tr>
            <th scope="col">Year to {day(until, "month")}</th>
            <th scope="col">Share</th>
            <th scope="col">Sales</th>
            <th scope="col">Change</th>
            <th scope="col" className="earlier">Year before</th>
            {earlier != null && <th scope="col" className="earlier">Two years before</th>}
          </tr>
        </thead>
        <tbody>
          {inOrder(rows).map((p, i) => (
            <tr key={i}>
              <th scope="row">{nameOf(p)}</th>
              <td>
                <span aria-hidden="true">
                  <i style={{ width: `${Math.min(100, Math.max(0, share(p)))}%` }} />
                </span>
                <span className="percent">{shareText(share(p))}</span>
              </td>
              <td>{amount(p.now)}</td>
              <td>{p.correction ? "" : <Change value={change(p.now, p.before)} digits={0} />}</td>
              <td className="earlier">{amount(p.before)}</td>
              {earlier != null && <td className="earlier">{amount(p.earlier ?? null)}</td>}
            </tr>
          ))}
          <tr>
            <th scope="row">All sales</th>
            <td>{percent(100, 0)}</td>
            <td>{amount(now)}</td>
            <td>
              <Change value={change(now, before)} digits={0} />
            </td>
            <td className="earlier">{amount(before)}</td>
            {earlier != null && <td className="earlier">{amount(earlier)}</td>}
          </tr>
        </tbody>
      </table>
    </div>
  );
}

const YEARS = ["now", "before", "earlier"] as const;
type ProfitRow = PartProfits["rows"][number];

/** What was left of each dollar of a part's sales. Without a word where that says nothing, such as at a part that hardly sells anything. */
function kept(row: ProfitRow, when: (typeof YEARS)[number], all: number) {
  const [profit, sales] = [row[when], row.sales[when]];
  if (profit == null || !sales || sales < 0.01 * all) return null;
  return Math.abs(profit) <= sales ? percent((100 * profit) / sales, 0) : null;
}

/** Which part earns the money? Often not the one that sells the most. */
type ProfitsData = { of: PartProfits; parts: SalesPart[]; sales: number; until: string; amount: (v: number | null) => string };

function Profits({ of, parts, sales, until, amount }: ProfitsData) {
  const rows = [...of.rows].sort((a, b) => Number(isRest(a)) - Number(isRest(b)) || (b.now ?? 0) - (a.now ?? 0));
  const [best] = [...rows].sort((a, b) => (b.now ?? 0) - (a.now ?? 0));
  const losing = rows.filter((r) => (r.now ?? 0) < 0);
  const worthTelling = losing.filter((r) => -r.now! >= 0.01 * Math.abs(of.together));
  const years = YEARS.filter((y) => rows.some((r) => r[y] != null));
  const sold = parts.find((p) => p.name === best.name)?.now;
  return (
    <>
      <h3>What each part earns</h3>
      <p>
        {best.now! > 0 && (
          <strong>
            {best.name} earned the most: {amount(best.now)}
            {/* A share of the profit only makes sense if no part has a loss. */}
            {!!sold && !losing.length && `. It brings ${percent((100 * sold) / sales, 0)} of the sales and ${percent((100 * best.now!) / of.together, 0)} of the profit`}.
          </strong>
        )}{" "}
        {worthTelling.length > 0 && `${worthTelling.map((r) => `${isRest(r) ? "The other parts" : r.name} lost ${amount(-r.now!)}`).join(", and ")}.`}
      </p>
      <div className="scroll" tabIndex={0} role="region" aria-label="What each part earns">
        <table className="ledger narrow">
          <thead>
            <tr>
              <th scope="col">Year to {day(until, "month")}</th>
              <th scope="col">Profit</th>
              <th scope="col">Of its sales</th>
              {years.slice(1).map((y) => (
                <th key={y} scope="col" className="earlier" colSpan={2}>
                  {y === "before" ? "Year before" : "Two years before"}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.name}>
                <th scope="row">{r.name}</th>
                {years.flatMap((y) => [
                  <td key={y} className={y === "now" ? undefined : "earlier"}>
                    {amount(r[y])}
                  </td>,
                  <td key={`${y} share`} className={y === "now" ? undefined : "earlier"}>
                    {kept(r, y, sales) ?? ""}
                  </td>,
                ])}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="fine">
        The company calls it "{of.called}".{of.kind === "gross" && " That is before what it spends on research, selling and its head office."} Every company counts this in its
        own way, so compare the parts and the years, not two companies.
        {of.whole != null &&
          ` Together the parts have ${amount(of.together)}, and the whole company ${amount(of.whole)}, because some ${of.whole < of.together ? "costs" : "income"} ${of.whole < of.together ? "belong" : "belongs"} to no part.`}
        {!of.checked && " The report gives no total to check it against."}
      </p>
    </>
  );
}

/** The newest annual report's own split of its sales. Shown only if it adds up. */
export function SalesParts({ data, error, currency }: { data?: Data; error?: string; currency: string | null }) {
  const [chosen, setChosen] = useState<Kind | null>(null);
  // The website's figures saved before v2.4 lack this part.
  if (data ? !data.report : SITE) return null;
  const report = data?.report;
  const given = (Object.keys(KINDS) as Kind[]).filter((k) => report?.splits[k]);
  // "Products" and "Services" say less than the parts of the business.
  const first = (report?.splits.products?.length ?? 0) > 3 ? "products" : (["parts", "products", "regions"] as const).find((k) => given.includes(k));
  const kind = chosen && given.includes(chosen) ? chosen : first;
  const rows = kind && report?.splits[kind];
  const earlier = rows?.some((p) => p.earlier != null) ? (report?.earlier ?? null) : null;
  return (
    <section className="sales-parts">
      <h2 data-part="Sales parts">
        Where the sales come from <Help id="sales-parts" />
      </h2>
      {error && <p className="notice">{error}</p>}
      {!data && !error && <Loading>Reading the newest annual report.</Loading>}
      {report && rows && report.now != null && report.before != null && report.until && (
        <>
          {given.length > 1 && (
            <Segments
              label="Split the sales by"
              options={Object.fromEntries(given.map((k) => [k, KINDS[k]])) as Record<Kind, string>}
              value={kind}
              onChange={setChosen}
            />
          )}
          <InShort rows={rows} now={report.now} before={report.before} earlier={earlier} />
          <Table rows={rows} now={report.now} before={report.before} earlier={earlier} until={report.until} amount={(v) => compact(v, sign(currency))} />
          <p className="fine">
            From the{" "}
            <a href={report.url} target="_blank" rel="noreferrer">
              annual report
            </a>
            , which gives {earlier != null ? "all three years" : "both years"}. The rows add up to all sales.{currency && currency !== "USD" && ` Amounts are in ${moneyName(currency)}.`}
          </p>
        </>
      )}
      {report?.profits && report.now != null && report.until && (
        <Profits of={report.profits} parts={report.splits.parts ?? []} sales={report.now} until={report.until} amount={(v) => compact(v, sign(currency))} />
      )}
      {report && !rows && (
        <p className="fine">
          {report.checked
            ? "The newest annual report has no split of its sales that MMI can read and that adds up to all of them, so none is shown. "
            : "The newest annual report is so new that the SEC has not published its yearly sales as data yet. MMI shows the split once it can check it. "}
          <a href={report.url} target="_blank" rel="noreferrer">
            Open the report
          </a>
        </p>
      )}
    </section>
  );
}
