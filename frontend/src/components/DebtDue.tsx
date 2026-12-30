import { type ReactNode, useEffect, useRef } from "react";
import { useLocation } from "react-router-dom";
import type { ChangedSection, Changes, DebtDue as Data } from "../lib/api";
import { compact, day } from "../lib/format";
import { COVERED } from "../lib/moved";
import { Failed, Loading } from "./Bits";
import { Help } from "./Help";
import { SectionText } from "./ReportText";

/** A year on the calendar, or the month in which the company's own year ends. */
export const yearTo = (until: string) => (until.slice(5, 7) === "12" ? until.slice(0, 4) : `Year to ${day(until, "month")}`);

type Table = NonNullable<Data["by_year"]>;
type Said = { until: string; said: string[] }[];

/** The years that moved a lot since the report before, each with the report's own sentences about it. */
function Moved({ of, amount, said }: { of: Table; amount: (v: number) => string; said?: Said | null }) {
  const moved = of.years.filter((y) => y.moved);
  if (!moved.length) return null;
  const about = (until: string) => said?.find((s) => s.until === until)?.said ?? [];
  // One sentence can be about several years, and is shown once, below all of them.
  const together: (typeof moved)[] = [];
  for (const y of moved) {
    const same = together.find(([first]) => about(y.until).length > 0 && about(first.until).join() === about(y.until).join());
    if (same) same.push(y);
    else together.push([y]);
  }
  const silent = said ? moved.filter((y) => !about(y.until).length) : [];
  return (
    <>
      <h4>Moved since the report before</h4>
      <ul className="moved">
        {together.map((years) => (
          <li key={years[0].until}>
            {years.map((y) => (
              <strong key={y.until}>
                {yearTo(y.until)}: {y.amount ? amount(y.amount) : "nothing"}, {y.amount! > y.before! ? "up" : "down"} from{" "}
                {y.before ? amount(y.before) : "nothing"}.
              </strong>
            ))}
            {about(years[0].until).map((s) => (
              <q key={s}>{s}</q>
            ))}
          </li>
        ))}
      </ul>
      {silent.length > 0 && (
        <p className="fine">
          {silent.length === moved.length
            ? "MMI found no sentence in the report's debt footnote that says why."
            : `For ${silent.map((y) => yearTo(y.until).toLowerCase()).join(" and ")}, MMI found no sentence that says why.`}
        </p>
      )}
    </>
  );
}

function ByYear({ of, amount, said }: { of: Table; amount: (v: number) => string; said?: Said | null }) {
  const rows: [string, number | null, (number | null)?][] = of.years.map((y) => [yearTo(y.until), y.amount, y.before]);
  if (of.later != null) rows.push(["Later", of.later]);
  if (of.rest != null) rows.push([of.later == null ? "Later, or no year given" : "No year given", of.rest]);
  const most = Math.max(...rows.flatMap(([, now, before]) => [now ?? 0, before ?? 0]));
  const earlier = of.before;
  const text = (v: number | null) => (v == null ? "not given" : v ? amount(v) : "nothing");
  const bar = (v: number | null | undefined, name?: string) => (v ? <i className={name} style={{ width: `${(100 * v) / most}%` }} /> : null);
  return (
    <>
      <h3>Long-term debt by year</h3>
      <ul className={earlier ? "shares due twice" : "shares due"}>
        {earlier && (
          <li className="fine">
            <span>Due in</span>
            <span />
            <span>{day(of.date, "month")}</span>
            <span>{day(earlier.date, "month")}</span>
          </li>
        )}
        {rows.map(([when, now, before]) => (
          <li key={when}>
            <span>{when}</span>
            <span aria-hidden="true">
              {bar(now)}
              {bar(before, "before")}
            </span>
            <span>{text(now)}</span>
            {earlier && <span>{before == null ? "" : text(before)}</span>}
          </li>
        ))}
      </ul>
      <p className="fine">
        From the{" "}
        <a href={of.url} target="_blank" rel="noreferrer">
          annual report
        </a>
        , as of {day(of.date)}. Some of it may have been paid back or borrowed again since.
        {earlier && (
          <>
            {" "}
            The thin bars show what{" "}
            <a href={earlier.url} target="_blank" rel="noreferrer">
              the report before
            </a>{" "}
            gave for the same years.
          </>
        )}
        {of.short != null && ` Loans for less than a year came on top: ${amount(of.short)}.`}
        {of.rest != null && " What has no year is worked out from all of its long-term debt, and can include some leases."}
      </p>
      <Moved of={of} amount={amount} said={said} />
    </>
  );
}

/** How much there is behind a closed line. */
function found({ added_total: added, figures = [] }: ChangedSection) {
  const parts = [
    figures.length > 0 && `${figures.length} ${figures.length === 1 ? "figure" : "figures"} that moved`,
    added > 0 && `${added} new ${added === 1 ? "passage" : "passages"}`,
  ].filter(Boolean);
  return parts.join(" and ");
}

/** What is new in the words of the debt footnote, in the newest quarterly and annual report. */
export function DebtNotes({ data, error, reload }: { data?: Changes; error?: string; reload: () => void }) {
  const notes = (data?.reports ?? []).flatMap((r) => {
    const section = r.sections.find((s) => s.name === "Debt");
    return section && section.status !== "missing" ? [{ r, section }] : [];
  });
  if (data && !notes.length) return null;
  return (
    <>
      <h3>What is new in its debt footnote</h3>
      {error ? <Failed message={error} retry={reload} /> : !data && <Loading>Comparing the latest reports. The first time can take up to a minute.</Loading>}
      {notes.map(({ r, section }) => {
        const text = (
          <>
            <p className="fine">
              From the{" "}
              <a href={r.now.url} target="_blank" rel="noreferrer">
                {r.now.form === "10-K" ? "annual" : "quarterly"} report
              </a>{" "}
              of {day(r.now.filed)}.
            </p>
            <SectionText section={section} annual={r.now.form === "10-K"} few />
          </>
        );
        // The newest report with news stands open.
        return section === (notes.find((n) => found(n.section))?.section ?? notes[0].section) ? (
          <div key={r.now.url}>{text}</div>
        ) : (
          <details key={r.now.url} className="debt-note">
            <summary>
              In the {r.now.form === "10-K" ? "annual" : "quarterly"} report of {day(r.now.filed)}: {found(section) || "nothing new"}
            </summary>
            {text}
          </details>
        );
      })}
    </>
  );
}

/** Keeps the section in place after a link to it, while the parts above it are still arriving. */
function useArrival() {
  const box = useRef<HTMLElement>(null);
  const { hash, key } = useLocation();
  useEffect(() => {
    if (hash !== "#debt") return;
    const go = () => box.current?.querySelector("h2")?.scrollIntoView();
    const watch = new ResizeObserver(go);
    const stop = () => watch.disconnect();
    go();
    watch.observe(document.getElementById("main")!);
    const touched = ["wheel", "touchmove", "keydown", "pointerdown"];
    for (const kind of touched) addEventListener(kind, stop, { passive: true });
    const late = setTimeout(stop, 10_000);
    return () => {
      stop();
      clearTimeout(late);
      for (const kind of touched) removeEventListener(kind, stop);
    };
  }, [hash, key]);
  return box;
}

/** Can the company pay back what is due soon? The newest balance sheet answers that, and the annual report the years after. */
export function DebtDue({ of, said, children }: { of?: Data | null; said?: Said | null; children?: ReactNode }) {
  const box = useArrival();
  return (
    <section className="debt-due" ref={box}>
      <h2 data-part="Debt">
        Debt <Help id="debt-due" />
      </h2>
      {of ? <Due of={of} said={said} /> : <p>The company gives no figures for when its debt is due in a form that MMI can read.</p>}
      {children}
    </section>
  );
}

function Due({ of, said }: { of: Data; said?: Said | null }) {
  const { now, by_year: table, spare, lender } = of;
  const amount = (v: number) => compact(v, of.currency === "USD" ? "$" : "");
  return (
    <>
      {now && (
        <>
          <p>
            On {day(now.date)}, <strong>{now.due ? `${amount(now.due)} was due within a year.` : "no debt was due within a year."}</strong>{" "}
            {lender
              ? "Much of the cash of a bank or an insurer is there for its customers, so it is not compared here."
              : now.due > 0 && now.covered && COVERED[now.covered]}
          </p>
          {!lender && (
            <dl className="facts">
              {now.cash != null && (
                <div>
                  <dt>Cash and short-term investments</dt>
                  <dd>{amount(now.cash)}</dd>
                </div>
              )}
              {spare != null && (
                <div>
                  <dt>Free cash flow, last full year</dt>
                  <dd>{amount(spare)}</dd>
                </div>
              )}
            </dl>
          )}
          <p className="fine">
            From the{" "}
            <a href={now.url} target="_blank" rel="noreferrer">
              {now.quarterly ? "quarterly report" : "annual report"}
            </a>
            .{of.currency !== "USD" && ` Amounts are in ${of.currency}.`}
            {now.newer && ` The report for ${day(now.newer)} is newer, but does not give this in a form that MMI can read.`}
          </p>
        </>
      )}
      {table ? <ByYear of={table} amount={amount} said={said} /> : <p className="fine">The annual report does not give the later years in a form that MMI can read.</p>}
    </>
  );
}
