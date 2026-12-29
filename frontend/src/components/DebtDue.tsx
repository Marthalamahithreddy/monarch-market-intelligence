import type { DebtDue as Data } from "../lib/api";
import { compact, day } from "../lib/format";
import { Help } from "./Help";

const COVERED = {
  cash: "Its cash covered that.",
  year: "Its cash alone did not cover that, but together with a year of free cash flow it did.",
  neither:
    "Its cash and a year of free cash flow together did not cover that, so it probably has to borrow again to pay it back. Many companies do, power companies above all.",
};

/** A year on the calendar, or the month in which the company's own year ends. */
const yearTo = (until: string) => (until.slice(5, 7) === "12" ? until.slice(0, 4) : `Year to ${day(until, "month")}`);

function ByYear({ of, amount }: { of: NonNullable<Data["by_year"]>; amount: (v: number) => string }) {
  const rows: [string, number | null][] = of.years.map((y) => [yearTo(y.until), y.amount]);
  if (of.later != null) rows.push(["Later", of.later]);
  if (of.rest != null) rows.push([of.later == null ? "Later, or no year given" : "No year given", of.rest]);
  const most = Math.max(...rows.map(([, v]) => v ?? 0));
  return (
    <>
      <h3>Long-term debt by year</h3>
      <ul className="shares due">
        {rows.map(([when, v]) => (
          <li key={when}>
            <span>{when}</span>
            {v ? <i style={{ width: `${(100 * v) / most}%` }} aria-hidden="true" /> : <span />}
            <span>{v == null ? "not given" : v ? amount(v) : "nothing"}</span>
          </li>
        ))}
      </ul>
      <p className="fine">
        From the{" "}
        <a href={of.url} target="_blank" rel="noreferrer">
          annual report
        </a>
        , as of {day(of.date)}. Some of it may have been paid back or borrowed again since.
        {of.short != null && ` Loans for less than a year came on top: ${amount(of.short)}.`}
        {of.rest != null && " What has no year is worked out from all of its long-term debt, and can include some leases."}
      </p>
    </>
  );
}

/** Can the company pay back what is due soon? The newest balance sheet answers that, and the annual report the years after. */
export function DebtDue({ of }: { of: Data }) {
  const { now, by_year: table, spare, lender } = of;
  const amount = (v: number) => compact(v, of.currency === "USD" ? "$" : "");
  return (
    <section className="debt-due">
      <h2 data-part="Debt due">
        When the debt is due <Help id="debt-due" />
      </h2>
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
      {table ? <ByYear of={table} amount={amount} /> : <p className="fine">The annual report does not give the later years in a form that MMI can read.</p>}
    </section>
  );
}
