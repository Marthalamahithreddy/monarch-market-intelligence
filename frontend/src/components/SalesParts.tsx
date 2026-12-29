import { useState } from "react";
import { type SalesPart, type SalesParts as Data, SITE, useApi } from "../lib/api";
import { compact, day, percent } from "../lib/format";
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

/** A small part is not nothing. */
const shareText = (v: number) => (v > 0 && v < 0.5 ? "< 1%" : percent(v, 0));

const isRest = (p: SalesPart) => !!p.correction || /^((all )?other|rest)\b/i.test(p.name);
const inOrder = (rows: SalesPart[]) =>
  [...rows].sort((a, b) => Number(isRest(a)) - Number(isRest(b)) || Number(!!a.correction) - Number(!!b.correction) || (b.now ?? 0) - (a.now ?? 0));

/** The largest part, and the one behind more than half of the growth, if there is one. */
function InShort({ rows, now, before }: { rows: SalesPart[]; now: number; before: number }) {
  const parts = rows.filter((p) => !p.correction);
  const moved = (p: SalesPart) => (p.now ?? 0) - (p.before ?? 0);
  const [largest] = [...parts].sort((a, b) => (b.now ?? 0) - (a.now ?? 0));
  const grew = now - before;
  const [most] = [...parts].sort((a, b) => (moved(b) - moved(a)) * Math.sign(grew || 1));
  const clear = Math.abs(grew) >= 0.01 * before && moved(most) / grew > 0.5;
  return (
    <p>
      <strong>
        The largest is {inSentence(largest)}, with {percent((100 * (largest.now ?? 0)) / now, 0)} of sales.
      </strong>{" "}
      {clear &&
        (most === largest
          ? `Most of the ${grew > 0 ? "growth" : "decline"} came from it too.`
          : `Most of the ${grew > 0 ? "growth" : "decline"} came from ${inSentence(most)}.`)}
    </p>
  );
}

function Table({ rows, now, before, until, amount }: { rows: SalesPart[]; now: number; before: number; until: string; amount: (v: number | null) => string }) {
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
            <th scope="col" className="earlier">Year before</th>
            <th scope="col">Change</th>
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
              <td className="earlier">{amount(p.before)}</td>
              <td>{p.correction ? "" : <Change value={change(p.now, p.before)} digits={0} />}</td>
            </tr>
          ))}
          <tr>
            <th scope="row">All sales</th>
            <td>{percent(100, 0)}</td>
            <td>{amount(now)}</td>
            <td className="earlier">{amount(before)}</td>
            <td>
              <Change value={change(now, before)} digits={0} />
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  );
}

/** The newest annual report's own split of its sales. Shown only if it adds up. */
export function SalesParts({ symbol, currency }: { symbol: string; currency: string | null }) {
  const { data, error } = useApi<Data>(`/company/${symbol}/parts`);
  const [chosen, setChosen] = useState<Kind | null>(null);
  // The website's figures saved before v2.4 lack this part.
  if (data ? !data.report : SITE) return null;
  const report = data?.report;
  const given = (Object.keys(KINDS) as Kind[]).filter((k) => report?.splits[k]);
  // "Products" and "Services" say less than the parts of the business.
  const first = (report?.splits.products?.length ?? 0) > 3 ? "products" : (["parts", "products", "regions"] as const).find((k) => given.includes(k));
  const kind = chosen && given.includes(chosen) ? chosen : first;
  const rows = kind && report?.splits[kind];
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
          <InShort rows={rows} now={report.now} before={report.before} />
          <Table rows={rows} now={report.now} before={report.before} until={report.until} amount={(v) => compact(v, currency === "USD" ? "$" : "")} />
          <p className="fine">
            From the{" "}
            <a href={report.url} target="_blank" rel="noreferrer">
              annual report
            </a>
            , which gives both years. The rows add up to all sales.{currency && currency !== "USD" && ` Amounts are in ${currency}.`}
          </p>
        </>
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
