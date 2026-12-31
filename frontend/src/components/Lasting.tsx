import { useEffect, useMemo, useRef, useState } from "react";
import { useLocation } from "react-router-dom";
import { type Goals, type Lasting as Data, type OneSum, useApi } from "../lib/api";
import { monthName, number, percent, span } from "../lib/format";
import { Failed, Loading } from "./Bits";
import { divided, FEW, parts, starts, whole } from "./GoalCheck";
import { Help } from "./Help";
import { LineChart, type Series } from "./LineChart";
import { dollars } from "./Owned";
import { added, Sums, sumWords } from "./Sums";

const KEY = "mmi-lasting"; // kept in this browser only
const YEARS = 40;
type Typed = { counts: string; saved: string; stocks: string; spend: string; years: string; bonds?: string; fee?: string; tax?: string; sums?: string };

function last(): Typed | null {
  try {
    return JSON.parse(localStorage.getItem(KEY) ?? "null");
  } catch {
    return null;
  }
}

function planned(typed: Typed | null): OneSum[] {
  try {
    return JSON.parse(typed?.sums ?? "[]");
  } catch {
    return [];
  }
}

function Outcome({ data }: { data: Data }) {
  const { years, safe } = data;
  const reached = (100 * data.lasted) / data.starts;
  const series = useMemo<Series[]>(() => {
    const now = new Date();
    const at = (months: number) => {
      const d = new Date(Date.UTC(now.getFullYear(), now.getMonth() + months, 1));
      return d.toISOString().slice(0, 10);
    };
    const line = (key: "poor" | "middle" | "good") => data.curve.map((p) => ({ date: at(p.month), value: p[key] }));
    return [
      { name: "Good start", color: "--second", points: line("good") },
      { name: "Middle", color: "--main-line", points: line("middle") },
      { name: "Poor start", color: "--second", points: line("poor") },
    ];
  }, [data]);
  const facts: [string, number][] = [
    ["Left after a poor start", data.poor],
    ["Left after a middle one", data.middle],
    ["Left after a good one", data.good],
    ["To take out in all", data.taken * 12 * years + added(data.sums, true) / (1 - data.tax / 100)],
  ];
  const income = added(data.sums, false);
  if (income) facts.push(["One-time sums coming in", income]);
  const large = data.sums.some((s) => s.amount < 0);
  const ended = large ? "there was not enough" : "the money was gone";
  const gone = (months: number) => (months ? `after ${span(months)}` : "in the first month");
  return (
    <>
      <p className="prose" role="status">
        <strong>
          {data.lasted ? `It lasted ${span(12 * years)} from ${starts(reached)}.` : `It never lasted ${span(12 * years)}.`}
        </strong>{" "}
        {data.worst.months < 12 * years
          ? `The hardest start was ${monthName(data.worst.start)}: ${ended} ${gone(data.worst.months)}.`
          : `It even lasted from the hardest start, ${monthName(data.worst.start)}.`}
        {data.poor_months != null && data.poor_months !== data.worst.months && ` From 1 start in 10, ${large ? ended : "it was gone"} ${gone(data.poor_months)} or sooner.`}
      </p>
      <p className="prose">
        MMI took {whole(data.now)}, with {divided(data)}, and {dollars(data.taken)} a month out of it, through the{" "}
        {years === 1 ? "year" : `${years} years`} after each of {number(data.starts, 0)} months since {monthName(data.first)}. That is{" "}
        {percent(data.rate, 1)} of the money in the first year.
        {data.tax > 0 && ` ${dollars(data.spending)} of it is yours after ${data.tax}% tax.`}
        {sumWords(data.sums)}
        {data.tax > 0 && large && " The tax on what goes out once comes on top of it."}
        {data.fee > 0 && ` Fund fees took another ${data.fee}% a year.`}
      </p>
      <dl className="facts year-facts">
        {facts.map(([name, value]) => (
          <div key={name}>
            <dt>{name}</dt>
            <dd>{whole(value)}</dd>
          </div>
        ))}
      </dl>
      <LineChart label="What is left" series={series} format={whole} height={260} />
      {data.spending > data.spend ? (
        <>
          <p className="prose">
            To last {span(12 * years)} from {safe}% of the starts, one of these would have done it:
          </p>
          <ul className="marks">
            {data.spend > 0 && (
              <li>
                Take out <strong>{whole(data.spend)}</strong> a month{data.tax > 0 && ", after tax"}.
              </li>
            )}
            <li>
              Begin with <strong>{whole(data.have)}</strong>.
            </li>
          </ul>
        </>
      ) : (
        <p className="prose">
          Up to <strong>{whole(data.spend)}</strong> a month{data.tax > 0 && ", after tax,"} would have lasted from {safe}% of the starts.
        </p>
      )}
      <p className="prose">
        {data.always > 0
          ? `From every start there was, ${whole(data.always)} a month lasted.`
          : "From some starts there was not even enough for the one-time sums."}
      </p>
      {data.separate < FEW && (
        <p className="notice">
          The past holds only {data.separate} separate {data.separate === 1 ? "stretch" : "stretches"} this long. Take this as a rough guide.
        </p>
      )}
    </>
  );
}

/** The other side of a goal: living from the money, taken through every stretch of the past since 1926. */
export function Lasting({ sources }: { sources: Goals["sources"] }) {
  const [typed, setTyped] = useState(last);
  const known = typed && (typed.counts === "typed" || sources.some((s) => s.counts === typed.counts)) ? typed : null;
  const [counts, setCounts] = useState(known?.counts ?? (sources[0].value ? "all" : "typed"));
  const source = sources.find((s) => s.counts === counts);
  const { stocks, bonds } = known?.counts === counts ? { stocks: known.stocks, bonds: Number(known.bonds) || undefined } : parts(source);
  const path = known ? `/portfolio/lasting?${new URLSearchParams(known)}` : null;
  const { data: fresh, error, reload } = useApi<Data>(path);
  const [before, setBefore] = useState<Data>();
  if (fresh && fresh !== before) setBefore(fresh); // the last answer stays up while a new one is worked out
  const data = error ? undefined : (fresh ?? before);
  const box = useRef<HTMLElement>(null);
  const { hash } = useLocation();
  useEffect(() => {
    if (hash === "#lasting") box.current?.scrollIntoView(); // it was not there yet when the page opened
  }, [hash]);
  return (
    <section id="lasting" className="lasting" ref={box}>
      <h2>
        Will your money last? <span className="sure not">estimate</span> <Help id="lasting" />
      </h2>
      <p className="prose">
        For living from what you saved. Type what you need each month, on top of a pension or Social Security. It rises with prices, so it
        always buys the same.
      </p>
      <form
        className="filters trade-form"
        onSubmit={(e) => {
          e.preventDefault();
          const f = Object.fromEntries(new FormData(e.currentTarget)) as Record<string, string>;
          const next: Typed = { counts: f.counts, saved: f.saved || "0", stocks: f.stocks, spend: f.spend, years: f.years, bonds: f.bonds || "0", fee: f.fee || "0", tax: f.tax || "0", sums: f.sums };
          setTyped(next);
          try {
            localStorage.setItem(KEY, JSON.stringify(next));
          } catch {
            // It still counts until the page is closed.
          }
        }}
      >
        <label>
          What you live from
          <select name="counts" value={counts} onChange={(e) => setCounts(e.target.value)}>
            {sources.map((s) => (
              <option key={s.counts} value={s.counts}>
                {s.name}
                {s.value != null && `: ${whole(s.value)}`}
              </option>
            ))}
            <option value="typed">An amount I type</option>
          </select>
        </label>
        {counts === "typed" && (
          <label>
            You have, $
            <input name="saved" type="number" required min="1" step="any" defaultValue={known?.counts === "typed" ? known.saved : undefined} />
          </label>
        )}
        <label>
          Of it in stocks, %
          <input key={counts} name="stocks" type="number" required min="0" max="100" step="any" defaultValue={stocks} />
        </label>
        <label>
          Of it in bonds, %
          <input key={counts} name="bonds" type="number" min="0" max="100" step="any" placeholder="0" defaultValue={bonds} />
        </label>
        <label>
          Monthly need after tax, $
          <input name="spend" type="number" required min="1" step="any" defaultValue={known?.spend} />
        </label>
        <label>
          For how many years
          <input name="years" type="number" required min="1" max={YEARS} step="1" defaultValue={known?.years ?? 30} />
        </label>
        <label>
          Fund fees a year, %
          <input name="fee" type="number" min="0" max="5" step="any" placeholder="0" defaultValue={Number(known?.fee) || undefined} />
        </label>
        <label>
          Tax on what you take out, %
          <input name="tax" type="number" min="0" max="60" step="any" placeholder="0" defaultValue={Number(known?.tax) || undefined} />
        </label>
        <Sums of={planned(known)} />
        <button className="primary">See if it lasts</button>
      </form>
      {path && !data && !error && <Loading>Living through the past.</Loading>}
      {error && <Failed message={error} retry={reload} />}
      {data && known && <Outcome data={data} />}
      <p className="fine">
        All results are in today's money. Bonds earn what ten-year US government bonds did, and the rest what cash did. Fund fees and tax count only if you type them in,
        and they make money last less long. What you typed here stays in this browser.
      </p>
    </section>
  );
}
