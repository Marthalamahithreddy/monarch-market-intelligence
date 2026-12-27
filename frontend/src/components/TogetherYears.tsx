import { useMemo, useState } from "react";
import type { Compared, Line, Year } from "../lib/api";
import { number, percent } from "../lib/format";
import { LineChart, type Series, WIDE } from "./LineChart";
import { Segments } from "./Segments";
import { yearsOf } from "./YearBars";

const FIGURES = { sales: "Sales", operating_margin: "Operating margin", net_margin: "Net margin" };
const yearName = (date: string) => date.slice(0, 4);
const step = (v: number) => number(v, 0);
const share = (v: number) => percent(v, 0);

/** The calendar year that most of a business year lies in, because companies end theirs in different months. */
const inYear = (y: Year) => new Date(Date.parse(y.period_end) - 150 * 864e5).getUTCFullYear();

function points(c: Compared, line: Line): Map<number, number | null> {
  return new Map(yearsOf(c, true).map((y) => [inYear(y), y[line]]));
}

/** One figure of every company on one chart. Sales start at 100 for all, or a small company would be a flat line. */
export function TogetherYears({ companies, colors }: { companies: Compared[]; colors: Record<string, string> }) {
  const [figure, setFigure] = useState<keyof typeof FIGURES>("sales");
  const [series, base] = useMemo((): [Series[], number | null] => {
    const found = companies.map((c) => points(c, figure === "sales" ? "revenue" : figure));
    const years = [...new Set(found.flatMap((f) => [...f.keys()]))].sort((a, b) => a - b);
    const from = figure === "sales" ? years.find((y) => found.every((f) => (f.get(y) ?? 0) > 0)) : years[0];
    if (from === undefined) return [[], null];
    return [
      companies.map((c, i) => ({
        name: c.symbol,
        color: colors[c.symbol],
        points: years
          .filter((y) => y >= from)
          .map((y) => {
            const v = found[i].get(y) ?? null;
            return { date: `${y}-12-31`, value: v === null || figure !== "sales" ? v : (100 * v) / found[i].get(from)! };
          }),
      })),
      from,
    ];
  }, [companies, colors, figure]);
  const ends = series.flatMap((s) => s.points.findLast((p) => p.value != null)?.value ?? []);
  const log = figure === "sales" && Math.min(...ends) > 0 && Math.max(...ends) > WIDE * Math.min(...ends);
  return (
    <section>
      <div className="chart-head">
        <h2>The business over the years</h2>
        <Segments label="Figure" options={FIGURES} value={figure} onChange={setFigure} />
      </div>
      {base === null ? (
        <p className="fine">These companies share no year with sales.</p>
      ) : (
        <LineChart
          label={figure === "sales" ? `Sales, with ${base} as 100` : `${FIGURES[figure]}: what was left of each $100 of sales`}
          series={series}
          format={figure === "sales" ? step : share}
          when={yearName}
          log={log}
          height={280}
        />
      )}
      <p className="fine">
        {figure === "sales"
          ? "A line at 200 means that sales doubled. A sudden jump can be a business it bought."
          : figure === "net_margin"
            ? "After every cost, interest and tax."
            : "After the costs of running the business, before interest and tax."}{" "}
        Business years that end early in a year count for the year before.
        {log && " Each step up the chart is the same percentage, not the same amount."}
      </p>
    </section>
  );
}
