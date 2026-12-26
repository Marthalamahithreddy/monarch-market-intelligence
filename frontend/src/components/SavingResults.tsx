import { type ReactNode, useMemo } from "react";
import type { SavingTest } from "../lib/api";
import { day, money, percent } from "../lib/format";
import { LineChart, type Series } from "./LineChart";
import { More } from "./More";
import { dollars } from "./Owned";
import { badYears, YearTable } from "./YearTable";

const years = (t: SavingTest) =>
  Math.round((Date.parse(t.curve.at(-1)!.date) - Date.parse(t.curve[0].date)) / (365.25 * 864e5));

function verdict(symbol: string, t: SavingTest): string {
  const { result, against } = t;
  if (t.strategy === "monthly") {
    return `${dollars(t.amount)} a month in ${symbol} would have become ${dollars(result.value)}. You would have put in ${dollars(t.paid)}.`;
  }
  const gap = result.value - against.value;
  const size = percent(t.fall, Number.isInteger(t.fall) ? 0 : 1);
  if (!t.buys.length) return `${symbol} never fell ${size}, so your money would still be waiting.`;
  if (Math.abs(gap) < against.value * 0.005) return `Waiting for a ${size} fall in ${symbol} made almost no difference.`;
  return `Waiting for a ${size} fall in ${symbol} would have left you ${dollars(Math.abs(gap))} ${gap > 0 ? "ahead of" : "behind"} buying every month.`;
}

/** The result of a rule that saves every month and never sells. */
export function SavingResults({ symbol, test, onward }: { symbol: string; test: SavingTest; onward: ReactNode }) {
  const { result, against } = test;
  const monthly = test.strategy === "monthly";
  const mine = monthly ? "Every month" : "After a fall";
  const other = monthly ? "All on the first day" : "Every month";
  const [value, price] = useMemo((): [Series[], Series[]] => {
    const line = (key: "mine" | "other" | "paid" | "price") => test.curve.map((p) => ({ date: p.date, value: p[key] }));
    return [
      [
        // Someone who pays everything on the first day has put in a different amount until the last month.
        ...(monthly ? [{ name: "You put in", color: "--edge", points: line("paid") }] : []),
        { name: other, color: "--second", points: line("other") },
        { name: mine, color: "--main-line", points: line("mine") },
      ],
      [
        {
          name: symbol,
          color: "--edge",
          points: line("price"),
          markers: test.buys.map((b) => ({ date: b.date, side: "buy" as const })),
        },
      ],
    ];
  }, [test, symbol]);
  const rows: [string, string, string][] = [
    ["Put in", dollars(test.paid), dollars(test.paid)],
    ["Worth now", dollars(result.value), dollars(against.value)],
    ["Times it bought", String(result.buys), String(against.buys)],
    ["Lowest, next to what you had put in", percent(result.lowest, 0), percent(against.lowest, 0)],
    ...(monthly ? [] : [["Still waiting to be spent", dollars(result.waiting), dollars(against.waiting)] as [string, string, string]]),
  ];
  return (
    <section>
      <h2 className="verdict">{verdict(symbol, test)}</h2>
      <p className="prose">
        {monthly
          ? `All ${dollars(test.paid)} on the first day would have become ${dollars(against.value)}, but you would have needed all of it then.`
          : `Both put in ${dollars(test.paid)}, ${dollars(test.amount)} a month. Waiting ended with ${dollars(result.value)}, buying every month with ${dollars(against.value)}.`}{" "}
        This covers about {years(test)} years. The next ones will be different.
      </p>
      {onward}
      <LineChart label="What it would be worth" series={value} format={dollars} height={300} />
      <More>
        <p className="fine">
          From {day(test.curve[0].date)} to {day(test.curve.at(-1)!.date)}, with dividends put back in, before tax. Each buy cost{" "}
          {percent(test.fee_pct, 2)}. {!monthly &&
            (test.interest == null
              ? "Waiting money earned nothing here, because the interest rates could not be loaded."
              : `Waiting money earned what US Treasury bills paid, ${percent(test.interest, 1)} a year.`)}
        </p>
        <div className="scroll">
          <table className="ledger narrow">
            <thead>
              <tr>
                <th scope="col">Same money</th>
                <th scope="col">{mine}</th>
                <th scope="col">{other}</th>
              </tr>
            </thead>
            <tbody>
              {rows.map(([label, a, b]) => (
                <tr key={label}>
                  <th scope="row">{label}</th>
                  <td>{a}</td>
                  <td>{b}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <h3>Year by year</h3>
        <p className="prose">
          What the money itself gained. New money that arrives does not count as a gain.
          {!monthly && ` ${badYears(test.years, "waiting", "Buying every month")}`}
        </p>
        <YearTable years={test.years} names={{ rule: mine, other }} />
        {!monthly && (
          <>
            <h3>Other sizes of fall</h3>
            <p className="prose">
              Nobody knew the best size in advance, so do not choose one because it won here. Buying every month ended with{" "}
              {dollars(against.value)}.
            </p>
            <div className="scroll">
              <table className="ledger narrow">
                <thead>
                  <tr>
                    <th scope="col">Fall</th>
                    <th scope="col">Worth now</th>
                    <th scope="col">Times it bought</th>
                    <th scope="col">Still waiting</th>
                  </tr>
                </thead>
                <tbody>
                  {test.sizes.map((s) => (
                    <tr key={s.fall}>
                      <th scope="row">{s.fall === test.fall ? <strong>{s.fall}%, yours</strong> : `${s.fall}%`}</th>
                      <td>{dollars(s.value)}</td>
                      <td>{s.buys}</td>
                      <td>{dollars(s.waiting)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {test.buys.length > 0 && (
              <>
                <h3>When it bought</h3>
                <LineChart label="Share price. Arrows are buys" series={price} format={money} height={280} />
              </>
            )}
          </>
        )}
        {test.buys.length > 0 && (
          <details>
            <summary>List {test.buys.length === 1 ? "the one buy" : `all ${test.buys.length} buys`}</summary>
            <div className="scroll">
              <table className="ledger narrow">
                <thead>
                  <tr>
                    <th scope="col">Bought</th>
                    <th scope="col">Spent</th>
                    <th scope="col">Price</th>
                  </tr>
                </thead>
                <tbody>
                  {test.buys.map((b) => (
                    <tr key={b.date}>
                      <th scope="row">{day(b.date)}</th>
                      <td>{dollars(b.spent)}</td>
                      <td>{money(b.price)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </details>
        )}
      </More>
    </section>
  );
}
