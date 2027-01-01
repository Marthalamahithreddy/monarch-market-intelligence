import type { Changes, DebtDue, Financials, SalesParts } from "./api";

/** What pays for the debt that is due within a year. */
export const COVERED = {
  cash: "Its cash covered that.",
  year: "Its cash alone did not cover that, but together with a year of free cash flow it did.",
  neither:
    "Its cash and a year of free cash flow together did not cover that, so it probably has to borrow again to pay it back. Many companies do, power companies above all.",
};

/** The part of a company that lends money to its customers, such as Ford Credit, if it owes any of what is due soon. */
export const lender = (of: DebtDue) => of.parts?.find((p) => p.lends && p.due > 0);

/** Below a sentence about a credit line. Its size says nothing about how much of the change it explains. */
export const ONLY_A_LIMIT = "This does not say how much of the credit line was borrowed, so how much of the change it explains stays open.";

/** How the pages write an amount, a day and a business year. Handed over, so that this file needs nothing else. */
type Say = { amount: (v: number, currency: string) => string; day: (d: string, style?: "month") => string; year: (until: string) => string; money: (currency: string) => string };

const FORM = { "10-K": "Annual", "10-Q": "Quarterly" };
const quote = (s: string) => `"${s.replace(/[“”]/g, "'").trim()}"`;

function debt(of: DebtDue, said: NonNullable<SalesParts["report"]>["debt"], say: Say): string[] {
  const { now, by_year: table } = of;
  const amount = (v: number | null | undefined) => (v == null ? "not given" : v ? say.amount(v, of.currency) : "nothing");
  const out: string[] = [];
  if (now) {
    const why = of.lender || !now.due || !now.covered ? "" : ` ${COVERED[now.covered]}`;
    out.push(`On ${say.day(now.date)}, ${now.due ? amount(now.due) : "no debt"} was due within a year.${why}`);
    for (const p of of.parts ?? []) out.push(`- ${p.name}: ${amount(p.due)}`);
  }
  if (table) {
    const earlier = table.before;
    out.push(`Long-term debt by year, on ${say.day(table.date)}${earlier ? `, and what the report before said on ${say.day(earlier.date)}` : ""}:`);
    for (const y of table.years) out.push(`- ${say.year(y.until)}: ${amount(y.amount)}${y.before == null ? "" : `, before ${amount(y.before)}`}`);
    if (table.later != null) out.push(`- Later: ${amount(table.later)}`);
    if (table.rest != null) out.push(`- No year given: ${amount(table.rest)}`);
    for (const y of table.years.filter((y) => y.moved)) {
      const { said: words = [], limit = false } = said?.find((s) => s.until === y.until) ?? {};
      out.push(`${say.year(y.until)} moved a lot. ${words.length ? `The report says: ${words.map(quote).join(" ")}${limit ? ` ${ONLY_A_LIMIT}` : ""}` : "MMI found no sentence that says why."}`);
    }
    for (const y of of.over_years?.rising ?? [])
      out.push(`The debt due in ${say.year(y.until)} rose from report to report: ${y.reports.map((r) => `${amount(r.amount)} (${say.day(r.date, "month")})`).join(", ")}.`);
    out.push(`Source: ${table.url}`);
  }
  if (of.currency !== "USD") out.push(`Amounts are in ${say.money(of.currency)}.`);
  return out;
}

/** Everything that moved between two reports, as plain text with links, for notes, an email or any AI the reader likes. */
export function movedText(
  name: string,
  { changes, financials, parts }: { changes: Changes; financials?: Financials | null; parts?: SalesParts | null },
  say: Say,
): string {
  const { symbol, reports } = changes;
  const from = (r: Changes["reports"][number]) => `${FORM[r.now.form]} report of ${say.day(r.now.filed)}`;
  const chapters: [string, string[]][] = [
    ["Debt", financials?.debt_due ? debt(financials.debt_due, parts?.report?.debt, say) : []],
    [
      "New in its debt footnote, shortened, in its own words",
      reports.flatMap((r) =>
        (r.sections.find((s) => s.name === "Debt")?.added ?? [])
          .filter((p) => p.place === "first")
          .map((p) => `- ${from(r)}: ${[p.new_heading ? p.heading : null, ...(p.lines ?? [])].filter(Boolean).join(" ")}`),
      ),
    ],
    [
      "Figures that moved",
      reports.flatMap((r) =>
        r.sections.flatMap((s) => (s.figures ?? []).map((f) => `- ${from(r)}, ${s.name}: ${f.now}, before ${f.before}. ${quote(f.sentence)}`)),
      ),
    ],
    [
      "Its own figures that count something else",
      reports.flatMap((r) =>
        (r.measures ?? []).flatMap((m) => [
          `- ${from(r)}: ${m.name}.${m.added.length ? ` Now also names: ${m.added.join(", ")}.` : ""}${m.gone.length ? ` No longer names: ${m.gone.join(", ")}.` : ""}`,
          ...m.pairs.flatMap((p) => [`  Before: ${quote(p.before)}`, `  Now: ${quote(p.pieces.map(([text]) => text).join(" "))}`]),
        ]),
      ),
    ],
    [
      "Claims that are gone",
      reports.flatMap((r) =>
        (r.boasts ?? []).flatMap((b) => [`- ${from(r)} no longer says: ${quote(b.before)}`, ...(b.now ? [`  The closest it says now: ${quote(b.now)}`] : [])]),
      ),
    ],
    [
      "The reports",
      reports.flatMap((r) => [`- ${from(r)}: ${r.now.url}`, ...(r.before ? [`  Compared with the one of ${say.day(r.before.filed)}: ${r.before.url}`] : [])]),
    ],
  ];
  const told = chapters.filter(([, lines]) => lines.length);
  return [
    `What moved at ${name === symbol ? symbol : `${name} (${symbol})`}`,
    "Found by Monarch Market Intelligence in the company's reports to the SEC. What stands in quotes is the company's own text. Fixed rules chose it, and they can miss or misjudge something, so check the reports.",
    ...told.map(([title, lines]) => `${title}\n${lines.join("\n")}`),
  ].join("\n\n");
}
