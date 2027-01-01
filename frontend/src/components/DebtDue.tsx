import { type ReactNode, useEffect, useRef } from "react";
import { useLocation } from "react-router-dom";
import type { ChangedSection, Changes, DebtDue as Data, DebtKnown } from "../lib/api";
import { compact, day, moneyName, percent, sign } from "../lib/format";
import { COVERED, lender as lenderIn, ONLY_A_LIMIT } from "../lib/moved";
import { wasHere, whileLoading } from "../lib/scroll";
import { Failed, Loading } from "./Bits";
import { Help } from "./Help";
import { SectionText } from "./ReportText";

/** A year on the calendar, or the month in which the company's own year ends. */
export const yearTo = (until: string) => (until.slice(5, 7) === "12" ? until.slice(0, 4) : `Year to ${day(until, "month")}`);

type Table = NonNullable<Data["by_year"]>;
type Said = { until: string; said: string[]; limit?: boolean }[];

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
            {said?.find((s) => s.until === years[0].until)?.limit && <p className="fine">{ONLY_A_LIMIT}</p>}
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

/** The years of each part, at a company that gives its debt only by part. The bars of a part are on a scale of their own. */
function EachPart({ parts, of, amount }: { parts: NonNullable<Data["parts"]>; of: Table; amount: (v: number) => string }) {
  return (
    <details className="debt-note">
      <summary>Show each part by year</summary>
      {parts.map(({ name, years, later }) => {
        const rows: [string, number | null][] = [...of.years.map((y, i): [string, number | null] => [yearTo(y.until), years?.[i] ?? null]), ["Later", later]];
        const most = Math.max(...rows.map(([, v]) => v ?? 0));
        return (
          <div key={name}>
            <h4>{name}</h4>
            <ul className="shares due">
              {rows.map(([when, v]) => (
                <li key={when}>
                  <span>{when}</span>
                  <span aria-hidden="true">{v ? <i style={{ width: `${(100 * v) / most}%` }} /> : null}</span>
                  <span>{v == null ? "not given" : v ? amount(v) : "nothing"}</span>
                </li>
              ))}
            </ul>
          </div>
        );
      })}
    </details>
  );
}

/** Up to ten annual reports: what was due within a year in each, and the cash of that day. */
function OverYears({ of, amount, lacks }: { of: NonNullable<Data["over_years"]>; amount: (v: number) => string; /** Loans that are missing from the figures */ lacks: OwnLoans }) {
  const { reports, rising } = of;
  const partly = lacks.length > 0;
  const known = reports.filter((r) => r.due != null);
  const both = known.filter((r) => r.cash != null);
  const covered = both.filter((r) => r.due! <= r.cash!).length;
  const largest = known.reduce((a, b) => (b.due! > a.due! ? b : a));
  const most = Math.max(...known.flatMap((r) => [r.due!, r.cash ?? 0]));
  const text = (v: number | null | undefined) => (v == null ? "not given" : v ? amount(v) : "nothing");
  const bar = (v: number | null | undefined, name?: string) => (v ? <i className={name} style={{ width: `${(100 * v) / most}%` }} /> : null);
  return (
    <>
      <h3>Over the years</h3>
      {partly && (
        <p>
          These figures lack what the annual report lists as {lacks.map((l) => `“${l.name}”, ${amount(l.amount)}`).join(" and ")}, so they cannot say whether the cash was enough.
        </p>
      )}
      <p>
        {!partly && both.length >= 3 && (
          <>
            Its cash covered what was due within a year in{" "}
            <strong>
              {covered === both.length ? `all of its last ${both.length}` : `${covered || "none"} of its last ${both.length}`} annual reports
            </strong>
            .{" "}
          </>
        )}
        {!partly && largest.due! > 0 && `The most was due at the end of ${day(largest.date, "month")}: ${amount(largest.due!)}.`}
      </p>
      {rising.map((y) => (
        <p key={y.until}>
          The debt due in {yearTo(y.until).replace("Year", "the year")} rose from report to report: {y.reports.map((r) => text(r.amount)).join(", then ")}. That can be new
          loans, or older ones put off.
        </p>
      ))}
      <details className="debt-note">
        <summary>Show each report</summary>
        <ul className={both.length ? "shares due twice" : "shares due"}>
          <li className="fine">
            <span>At the end of</span>
            <span />
            <span>Due</span>
            {both.length > 0 && <span>Cash</span>}
          </li>
          {reports.map((r) => (
            <li key={r.date}>
              <span>
                {r.url ? (
                  <a href={r.url} target="_blank" rel="noreferrer">
                    {day(r.date, "month")}
                  </a>
                ) : (
                  day(r.date, "month")
                )}
              </span>
              <span aria-hidden="true">
                {bar(r.due)}
                {bar(r.cash, "before")}
              </span>
              <span>{text(r.due)}</span>
              {both.length > 0 && <span>{text(r.cash)}</span>}
            </li>
          ))}
        </ul>
        <p className="fine">
          What was due within a year of that day, as each annual report counted it.
          {both.length > 0 && " The thin bars show the cash and short-term investments it had."} Press a date to open the report.
        </p>
      </details>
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
    if (hash !== "#debt" || wasHere(key)) return; // going back returns to where the reader was
    return whileLoading(() => box.current?.querySelector("h2")?.scrollIntoView());
  }, [hash, key]);
  return box;
}

/** Can the company pay back what is due soon? The newest balance sheet answers that, and the annual report the years after. */
export function DebtDue({ of, known, said, own, ownBefore, children }: { of?: Data | null; known?: DebtKnown | null; said?: Said | null; own?: OwnLoans; ownBefore?: OwnLoans; children?: ReactNode }) {
  const box = useArrival();
  return (
    <section className="debt-due" ref={box}>
      <h2 data-part="Debt">
        Debt <Help id="debt-due" />
      </h2>
      {of ? (
        <Due of={of} said={said} own={own} ownBefore={ownBefore} />
      ) : known ? (
        <Known of={known} />
      ) : (
        <p>The company gives no figures for its debt in a form that MMI can read.</p>
      )}
      {children}
    </section>
  );
}

const COUNTED = {
  all: "of debt",
  later: "of long-term debt",
  leases: "of debt, counted together with leases",
  convertible: "of convertible notes, which their holders can swap for shares",
};

/** What there is to say when nothing tells how much is due soon. */
function Known({ of }: { of: DebtKnown }) {
  const amount = (v: number) => compact(v, sign(of.currency));
  return (
    <>
      <p>
        On {day(of.date)},{" "}
        {of.debt ? (
          <>
            it had{" "}
            <strong>
              {amount(of.debt)} {COUNTED[of.kind ?? "all"]}
            </strong>
            . It gives no figure for how much of that is due within a year in a form that MMI can read.
          </>
        ) : (
          <>
            it owed <strong>{amount(of.owed!)} in all</strong>, unpaid bills included. MMI cannot tell how much of that is debt: some companies have
            none, and others split it up in their own way.
          </>
        )}
      </p>
      {of.lender && (
        <p>
          A bank, broker or insurer works with other people's money, so its debt says little.
          {of.own_pct != null && (
            <>
              {" "}
              What counts more is how much of its own money stands behind it: <strong>{percent(of.own_pct, 1)}</strong> of all it has.
            </>
          )}
        </p>
      )}
      {!of.lender && of.cash != null && (
        <dl className="facts">
          <div>
            <dt>Cash and short-term investments</dt>
            <dd>{amount(of.cash)}</dd>
          </div>
        </dl>
      )}
      <p className="fine">
        From{" "}
        <a href={of.url} target="_blank" rel="noreferrer">
          its report
        </a>
        , whose notes say more.{of.currency !== "USD" && ` Amounts are in ${moneyName(of.currency)}.`}
      </p>
    </>
  );
}

type OwnLoans = { name: string; amount: number; date: string }[];

/** `own` are loans at the time of the newest figures, and `ownBefore` those in the annual report. */
function Due({ of, said, own = [], ownBefore = [] }: { of: Data; said?: Said | null; own?: OwnLoans; ownBefore?: OwnLoans }) {
  const { now, by_year: table, spare, lender } = of;
  const amount = (v: number) => compact(v, sign(of.currency));
  const lends = lenderIn(of);
  return (
    <>
      {now && (
        <>
          <p>
            On {day(now.date)}, <strong>{now.due ? `${amount(now.due)}${of.notes ? " of convertible notes" : ""} was due within a year.` : "no debt was due within a year."}</strong>{" "}
            {lender
              ? "Much of the cash of a bank or an insurer is there for its customers, so it is not compared here."
              : now.due > 0 && now.covered && (!own.length || now.covered === "neither") && COVERED[now.covered]}
            {lends && `${lends.name} lends money to customers, and what they pay back pays much of its debt. So the sum is not compared with the cash here.`}
          </p>
          {!lender && (
            <dl className="facts">
              {of.parts?.map((p) => (
                <div key={p.name}>
                  <dt>{p.name}</dt>
                  <dd>{p.due ? `${amount(p.due)} of it` : "nothing"}</dd>
                </div>
              ))}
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
            .{of.notes && " Holders of such notes can swap them for shares instead. MMI found no figure for other debt."}
            {of.currency !== "USD" && ` Amounts are in ${moneyName(of.currency)}.`}
            {now.newer && ` The report for ${day(now.newer)} is newer, but does not give this in a form that MMI can read.`}
          </p>
          {own.map((l) => (
            <p key={l.name}>
              <strong>Not counted here:</strong> its balance sheet of {day(l.date)} also lists “{l.name}” of {amount(l.amount)}. The SEC's data does not show that this
              is due within a year.
              {own.length === 1 && l.date === now.date && ` Together that is ${amount(now.due + l.amount)}.`}
            </p>
          ))}
        </>
      )}
      {table ? <ByYear of={table} amount={amount} said={said} /> : !of.notes && <p className="fine">The annual report does not give the later years in a form that MMI can read.</p>}
      {table && of.parts?.every((p) => p.years) && <EachPart parts={of.parts} of={table} amount={amount} />}
      {of.over_years && <OverYears of={of.over_years} amount={amount} lacks={ownBefore} />}
    </>
  );
}
