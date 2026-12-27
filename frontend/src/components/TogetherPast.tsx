import { useMemo, useState } from "react";
import type { ComparedPast } from "../lib/api";
import { day, percent } from "../lib/format";
import { Help } from "./Help";
import { LineChart, type Series, WIDE } from "./LineChart";
import { dollars } from "./Owned";
import { Segments } from "./Segments";

type Key = keyof ComparedPast["periods"];
const SHORT: Record<Key, string> = { year: "YTD", "1y": "1Y", "5y": "5Y", "10y": "10Y", "20y": "20Y", all: "All" };
const FULL: Record<Key, string> = { year: "This year", "1y": "1 year", "5y": "5 years", "10y": "10 years", "20y": "20 years", all: "All the years they share" };

/** What the same $1,000 became in each company, over the same days. */
export function TogetherPast({ data, colors }: { data: ComparedPast; colors: Record<string, string> }) {
  const keys = (Object.keys(SHORT) as Key[]).filter((k) => data.periods[k]);
  const [asked, setAsked] = useState<Key>("5y");
  const key = keys.includes(asked) ? asked : keys.includes("5y") ? "5y" : "all";
  const period = data.periods[key]!;
  const mine = Object.keys(period.results).filter((s) => s !== data.fund);
  const series = useMemo((): Series[] => {
    const line = (s: string) => period.lines.map((p) => ({ date: p.date, value: p[s] as number }));
    return [
      { name: "S&P 500 fund", color: "--edge", dashed: true, points: line(data.fund) },
      ...Object.keys(period.results)
        .filter((s) => s !== data.fund)
        .map((s) => ({ name: s, color: colors[s], points: line(s) })),
    ];
  }, [data, period, colors]);
  const ranked = [...mine].sort((a, b) => period.results[b].worth - period.results[a].worth);
  const [first, last] = [ranked[0], ranked.at(-1)!];
  const worth = (s: string) => period.results[s].worth;
  const log = Math.max(...mine.map(worth)) > WIDE * Math.min(...mine.map(worth), worth(data.fund));
  const hardest = [...mine].sort((a, b) => period.results[a].fall - period.results[b].fall)[0];
  const since = key === "year" ? "this year" : key === "all" ? `since ${day(period.since, "month")}` : `over ${FULL[key]}`;
  return (
    <section>
      <h2 className="verdict calm">
        $1,000 in {first} became {dollars(worth(first))} {since}
        {ranked.length > 1 && `, and in ${last} ${dollars(worth(last))}`}. An S&amp;P 500 fund made it {dollars(worth(data.fund))}.{" "}
        <Help id="compare" />
      </h2>
      <p className="prose">
        {ranked.length > 1 ? `The hardest to hold was ${hardest}: at its worst, it was` : "At its worst, it was"} down{" "}
        {percent(Math.abs(period.results[hardest].fall), 0)} from an earlier high.
        {key === "all" && ranked.length > 1 && ` The chart begins with ${data.youngest === data.fund ? "the fund" : data.youngest}, the youngest.`}
      </p>
      <Segments
        label="Time"
        options={Object.fromEntries(keys.map((k) => [k, SHORT[k]])) as Record<Key, string>}
        names={Object.fromEntries(keys.map((k) => [k, FULL[k]])) as Record<Key, string>}
        value={key}
        onChange={setAsked}
      />
      <div className="together-chart">
        <LineChart label="What $1,000 became" series={series} format={dollars} height={340} log={log} />
      </div>
      <p className="fine">
        With dividends put back in, before tax.
        {log && " The lines ended so far apart that each step up the chart is the same percentage, not the same amount."} Past
        returns do not predict future ones.
      </p>
    </section>
  );
}

/** Whether two of them would fall together. */
export function Alike({ data }: { data: NonNullable<ComparedPast["alike"]> }) {
  const { pairs } = data;
  const [most, least] = [pairs[0], pairs.at(-1)!];
  return (
    <section>
      <h2>Do they move together?</h2>
      <p className="prose">
        {pairs.length === 1
          ? `${most.a} and ${most.b} moved the same way in ${percent(most.same, 0)} of the weeks.`
          : `${most.a} and ${most.b} are the most alike: they moved the same way in ${percent(most.same, 0)} of the weeks. ${least.a} and ${least.b} are the least, with ${percent(least.same, 0)}.`}{" "}
        Two stocks with nothing in common would agree in about half. The more alike they are, the less it helps to own both.
      </p>
      {pairs.length > 1 && (
        <ul className="pairs">
          {pairs.map((p) => (
            <li key={`${p.a} ${p.b}`}>
              <span>
                {p.a} and {p.b}
              </span>
              <i aria-hidden="true">
                <b style={{ width: `${p.same}%` }} />
              </i>
              <strong>{percent(p.same, 0)}</strong>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
