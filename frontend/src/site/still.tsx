/**
 * A page for each company that needs no script, at an address of its own such as company/f/. The website itself keeps
 * its pages after a #, which search engines do not see. vite.config.ts runs this once, when the website is built,
 * and it uses the app's own sections, so that both say the same.
 */
import { renderToStaticMarkup } from "react-dom/server";
import { Fragment, type ReactNode } from "react";
import { MemoryRouter } from "react-router-dom";
import { Change } from "../components/Bits";
import { DebtDue, DebtNotes, yearTo } from "../components/DebtDue";
import { Mark } from "../components/Icons";
import { SalesParts } from "../components/SalesParts";
import { Sign } from "../components/WarningSigns";
import type { Changes, Financials, SalesParts as Parts, Signs } from "../lib/api";
import { compact, day, money, percent } from "../lib/format";
import { lender } from "../lib/moved";
import { readPlain } from "../lib/plain";
import type { Listed } from "../lib/site";

type Saved = { profile: Listed; financials: Financials; parts?: Parts };
type Company = { of: Listed; saved: Saved; changes: Changes; signs: Signs };

const raw = import.meta.glob<string>("../../site-data/site/**/*.json", { query: "?raw", import: "default", eager: true });
const read = <T,>(name: string) => readPlain(raw[`../../site-data/site/${name}.json`]) as T;

/** Ford's, Lowe's, Texas Instruments' */
export const its = (name: string) => (/['’]s$/.test(name) ? name : /s$/i.test(name) ? `${name}'` : `${name}'s`);
const folder = (symbol: string) => `company/${symbol.toLowerCase()}/`;
const newest = ({ saved, changes }: Company) => [...saved.financials.filings.map((f) => f.filed), ...changes.reports.map((r) => r.now.filed)].sort().at(-1)!;
const due = ({ saved }: Company) => saved.financials.debt_due?.now;

function question(c: Company) {
  return c.saved.financials.debt_due ? `When is ${its(c.of.name)} debt due?` : `How does ${c.of.name} earn its money?`;
}

/** The question's answer: what the newest report says is due soon, then the next two years and what comes after all of them. */
function Answer({ of: { of, saved } }: { of: Company }) {
  const { now, by_year: table } = saved.financials.debt_due ?? {};
  const lends = saved.financials.debt_due && lender(saved.financials.debt_due);
  const amount = (v: number) => (v ? compact(v, "$") : "nothing");
  const when = (until: string) => yearTo(until).replace("Year", "the year");
  // The annual report can be older, and what it gave for these twelve months may have been paid back since.
  const soon = new Date(now ? `${now.date}T12:00:00Z` : Date.now());
  if (now) soon.setUTCDate(soon.getUTCDate() + 365 + 10);
  const parts = (table?.years ?? [])
    .filter((y) => y.until > soon.toISOString().slice(0, 10))
    .slice(0, 2)
    .flatMap((y) => (y.amount == null ? [] : [`${amount(y.amount)} in ${when(y.until)}`]));
  const last = table?.years.at(-1);
  if (table?.later != null && last) parts.push(`${amount(table.later)} after ${when(last.until).replace("the year to ", "")}`);
  if (!now && !parts.length) return null;
  return (
    <p>
      {now && (
        <strong>
          On {day(now.date)}, {of.name} had {now.due ? `${amount(now.due)} of debt` : "no debt"} due within a year{lends && `, ${amount(lends.due)} of it at ${lends.name}, which lends money to customers`}.{" "}
        </strong>
      )}
      {parts.length > 0 &&
        `${now?.due ? "Of the rest" : now ? "Of its long-term debt" : `Of ${its(of.name)} long-term debt`}, its annual report for ${day(table!.date, "month")} gives ${new Intl.ListFormat("en-US").format(parts)}.`}
    </p>
  );
}

/** What a search engine shows below the title. */
function inShort(c: Company) {
  const now = due(c);
  const rest = `Its sales by part, profit over the years and what changed in its reports, with a link to each SEC filing.`;
  if (!now) return `${c.of.name} sold ${compact(c.of.sales, "$")} in the year to ${day(c.of.year, "month")} and ${c.of.profit < 0 ? "lost" : "earned"} ${compact(Math.abs(c.of.profit), "$")}. ${rest}`;
  const lends = lender(c.saved.financials.debt_due!);
  if (lends) return `${c.of.name} had ${compact(now.due, "$")} due within a year on ${day(now.date)}, ${compact(lends.due, "$")} of it at ${lends.name}, which lends money to customers. ${rest}`;
  const cash = now.cash != null && !c.saved.financials.debt_due!.lender ? `, and ${compact(now.cash, "$")} in cash and short-term investments` : "";
  return `${c.of.name} had ${now.due ? compact(now.due, "$") : "nothing"} due within a year on ${day(now.date)}${cash}. ${rest}`;
}

function Years({ of: { of, saved } }: { of: Company }) {
  const years = [...saved.financials.annual].reverse();
  const kept = (100 * of.profit) / of.sales;
  return (
    <section>
      <h2>Sales and profit</h2>
      <p>
        In the year to {day(of.year, "month")}, {of.name} sold <strong>{compact(of.sales, "$")}</strong>
        {of.sales_growth != null && `, ${percent(Math.abs(of.sales_growth), 1)} ${of.sales_growth < 0 ? "less" : "more"} than the year before`}. It{" "}
        {kept < 0 ? "lost" : "kept"} <strong>{money(Math.abs(kept))}</strong> {kept < 0 ? "on" : "of"} every $100 of sales{kept < 0 ? "" : " as profit"}.
      </p>
      <div className="scroll" tabIndex={0} role="region" aria-label="Sales and profit by year">
        <table className="ledger narrow">
          <thead>
            <tr>
              <th scope="col">Year to</th>
              <th scope="col">Sales</th>
              <th scope="col">Change</th>
              <th scope="col">Profit</th>
              <th scope="col">Free cash flow</th>
            </tr>
          </thead>
          <tbody>
            {years.map((y) => (
              <tr key={y.period_end}>
                <th scope="row">{y.sources?.revenue ? <a href={y.sources.revenue}>{day(y.period_end, "month")}</a> : day(y.period_end, "month")}</th>
                <td>{compact(y.revenue, "$")}</td>
                <td>
                  <Change value={y.revenue_growth} digits={1} />
                </td>
                <td>{compact(y.net_income, "$")}</td>
                <td>{compact(y.free_cash_flow, "$")}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="fine">Each year leads to its annual report. Sales are called revenue there, and profit is net income.</p>
    </section>
  );
}

function Warnings({ of: { of, signs } }: { of: Company }) {
  if (!signs.covered) return null;
  const recent = signs.signs.filter((s) => s.filed >= signs.year!);
  return (
    <section>
      <h2>Warning signs</h2>
      {recent.length ? (
        <ul className="signs">
          {recent.map((s) => (
            <Sign key={s.id} sign={s} />
          ))}
        </ul>
      ) : (
        <p>None of five serious signs found in the 12 months after {day(signs.year!)}.</p>
      )}
      <p className="fine">
        MMI looks for past results withdrawn, a late report, a stock exchange problem, an auditor resigning, and an auditor's doubt that the company can
        stay in business. Finding none does not make {its(of.name)} stock safe.
        {!signs.complete && " Its latest annual report could not be read, so that last sign was not checked."}
      </p>
    </section>
  );
}

const some = (n: number, word: string) => n > 0 && `${n} ${word}`;

function Moved({ of: { of, changes }, home }: { of: Company; home: string }) {
  return (
    <section>
      <h2>What changed in its reports</h2>
      {changes.reports.map((r) => {
        const rows = r.sections.flatMap((s) => {
          const found = [some(s.added_total, "new"), some(s.removed_total, "gone"), some(s.reworded_total, "reworded")].filter(Boolean);
          return s.status === "compared" ? [{ name: s.name, found: found.join(", ") || "nothing new" }] : [];
        });
        return (
          <Fragment key={r.now.url}>
            <h3>
              <a href={r.now.url}>
                {r.now.form === "10-K" ? "Annual" : "Quarterly"} report of {day(r.now.filed)}
              </a>
            </h3>
            {rows.length > 0 ? (
              <dl className="facts">
                {rows.map((s) => (
                  <div key={s.name}>
                    <dt>{s.name}</dt>
                    <dd>{s.found}</dd>
                  </div>
                ))}
              </dl>
            ) : (
              <p>It has no long texts to compare.</p>
            )}
          </Fragment>
        );
      })}
      <p className="fine">Passages, compared with the report before.</p>
      <p>
        <a href={`${home}#/changes/${of.symbol}`}>Read what is new, line by line</a>
      </p>
    </section>
  );
}

/** What stands around every one of these pages. */
function Frame({ home, children }: { home: string; children: ReactNode }) {
  return (
    <div className="still">
      <header>
        <a className="brand" href={home}>
          <Mark />
          <strong>Monarch Market Intelligence</strong>
        </a>
        <nav aria-label="Website">
          <a href={`${home}company/`}>All companies</a>
          <a href={`${home}#/get`}>Get the live app, free</a>
        </nav>
      </header>
      <main id="main">{children}</main>
      <footer>
        <span>Not investment advice. Figures can be wrong or out of date.</span>
        <a href={`${home}#/privacy`}>Privacy</a>
        <a href={`${home}#/terms`}>Terms</a>
      </footer>
    </div>
  );
}

function CompanyPage({ of: c, all }: { of: Company; all: Company[] }) {
  const home = "../../";
  const { debt_due, debt_known, currency } = c.saved.financials;
  const report = c.saved.parts?.report;
  const apart = (o: Company) => Math.abs(Math.log(o.of.sales / c.of.sales));
  const others = all.filter((o) => o !== c && o.of.sector === c.of.sector).sort((a, b) => apart(a) - apart(b));
  return (
    <Frame home={home}>
      <header className="page-head">
        <h1>{question(c)}</h1>
        <p className="ticker">
          {c.of.name}, {c.of.symbol}, {c.of.sector} <span className="exchange">{c.of.exchange}</span>
        </p>
      </header>
      <Answer of={c} />
      <p className="fine">
        Everything here comes from {its(c.of.name)} own filings with the SEC, up to {day(newest(c))}. It has no share prices: those are in the free app.
      </p>
      <p className="actions">
        <a className="button" href={`${home}#/company/${c.of.symbol}`}>
          See all its figures and charts
        </a>
        <a href={`${home}#/compare?tickers=${c.of.symbol}`}>Compare it with others</a>
      </p>
      <DebtDue of={debt_due} known={debt_known} said={report?.debt} own={report?.own_now} ownBefore={report?.own_loans}>
        <DebtNotes data={c.changes} reload={() => {}} />
      </DebtDue>
      {c.saved.parts && <SalesParts data={c.saved.parts} currency={currency ?? null} />}
      <Years of={c} />
      <Warnings of={c} />
      <Moved of={c} home={home} />
      <section>
        <h2>Others in the same field</h2>
        <ul className="others">
          {others.slice(0, 8).map((o) => (
            <li key={o.of.symbol}>
              <a href={`../${o.of.symbol.toLowerCase()}/`}>{o.of.name}</a>
            </li>
          ))}
          <li>
            <a href="../">All {all.length} companies</a>
          </li>
        </ul>
      </section>
    </Frame>
  );
}

function ListPage({ all }: { all: Company[] }) {
  const sectors = [...new Set(all.map((c) => c.of.sector))];
  return (
    <Frame home="../">
      <header className="page-head">
        <h1>{all.length} large US companies, from their SEC filings</h1>
      </header>
      <p>Choose one to see when its debt is due, where its sales come from and what changed in its reports, with links to the filings.</p>
      {sectors.map((sector) => (
        <section key={sector}>
          <h2>{sector}</h2>
          <div className="scroll" tabIndex={0} role="region" aria-label={sector}>
            <table className="ledger narrow">
              <thead>
                <tr>
                  <th scope="col">Company</th>
                  <th scope="col">Debt due within a year</th>
                  <th scope="col">Sales</th>
                  <th scope="col">Profit</th>
                </tr>
              </thead>
              <tbody>
                {all
                  .filter((c) => c.of.sector === sector)
                  .sort((a, b) => b.of.sales - a.of.sales)
                  .map((c) => (
                    <tr key={c.of.symbol}>
                      <th scope="row">
                        <a href={`${c.of.symbol.toLowerCase()}/`}>
                          {c.of.name} <span className="fine">{c.of.symbol}</span>
                        </a>
                      </th>
                      <td>{!due(c) ? "not given" : due(c)!.due ? compact(due(c)!.due, "$") : "nothing"}</td>
                      <td>{compact(c.of.sales, "$")}</td>
                      <td>{compact(c.of.profit, "$")}</td>
                    </tr>
                  ))}
              </tbody>
            </table>
          </div>
        </section>
      ))}
      <p className="fine">Sales and profit are from the latest annual report, and the debt from the newest report that gives it.</p>
    </Frame>
  );
}

const safe = (text: string) => text.replaceAll("&", "&amp;").replaceAll('"', "&quot;").replaceAll("<", "&lt;");

/** The website's own first page, with another title and text, and without its script. */
function page(index: string, address: string, at: string, title: string, about: string, body: ReactNode) {
  const swap = (html: string, find: RegExp, put: string) => {
    if (!find.test(html)) throw new Error(`The website's page no longer has ${find}.`);
    return html.replace(find, () => put);
  };
  const named = (html: string, name: string, value: string) =>
    swap(html, new RegExp(`(<meta (?:name|property)="${name}" content=")[^"]*"`), `<meta ${name.startsWith("og:") ? "property" : "name"}="${name}" content="${safe(value)}"`);
  let html = index.replace(/\s*<script type="module"[^>]*><\/script>/g, "").replace(/\s*<link rel="modulepreload"[^>]*>/g, "");
  html = swap(html, /<title>[^<]*<\/title>/, `<title>${safe(title)}</title>`);
  html = swap(html, /<link rel="canonical"[^>]*>/, `<link rel="canonical" href="${address}${at}">`);
  for (const [name, value] of [["description", about], ["og:description", about], ["og:title", title], ["og:url", address + at]]) html = named(html, name, value);
  html = html.replaceAll('="./', `="${"../".repeat(at.split("/").length - 1)}`);
  return swap(html, /<div id="root"><\/div>/, renderToStaticMarkup(<MemoryRouter>{body}</MemoryRouter>));
}

/** Every page by its place on the website, and the list of them for search engines. */
export function files(index: string, address: string): Record<string, string> {
  const all = read<Listed[]>("companies").map(
    (of): Company => ({ of, saved: read(`company/${of.symbol}`), changes: read(`changes/${of.symbol}`), signs: read(`signs/${of.symbol}`) }),
  );
  const out: Record<string, string> = {};
  for (const c of all) out[`${folder(c.of.symbol)}index.html`] = page(index, address, folder(c.of.symbol), `${question(c)} Sales and SEC filings | MMI`, inShort(c), <CompanyPage of={c} all={all} />);
  const about = "When each one's debt is due, how much it sells and earns, where its sales come from and what changed in its reports, with a link to each SEC filing.";
  out["company/index.html"] = page(index, address, "company/", `Debt, sales and profit of ${all.length} large US companies | MMI`, about, <ListPage all={all} />);
  const last = all.map(newest).sort().at(-1)!;
  const entry = (at: string, changed: string) => `  <url><loc>${address}${at}</loc><lastmod>${changed}</lastmod></url>`;
  out["sitemap.xml"] = [
    '<?xml version="1.0" encoding="UTF-8"?>',
    '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
    entry("", last),
    entry("company/", last),
    ...all.map((c) => entry(folder(c.of.symbol), newest(c))),
    "</urlset>\n",
  ].join("\n");
  return out;
}
