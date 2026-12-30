import { useState } from "react";
import type { Line, Year } from "../lib/api";
import { day, LINES, lineValue } from "../lib/format";
import { Segments } from "./Segments";

const W = 320;
const H = 130;
const BOTTOM = 18;

/** All the years there are, or the last ten. The website's saved figures have no earlier ones. */
export const yearsOf = (d: { annual: Year[]; earlier?: Year[] }, all: boolean) => (all ? [...(d.earlier ?? []), ...d.annual] : d.annual);

/** Shown only where there is more to see than the `shown` years. `most` is the number of years there are. */
export function AllYears({ all, most, shown, onChange }: { all: boolean; most: number; shown: number; onChange: (all: boolean) => void }) {
  if (most <= shown) return null;
  return (
    <div className="all-years">
      <Segments
        label="Years"
        options={{ some: `${shown} years`, all: `All ${most} years` }}
        value={all ? "all" : "some"}
        onChange={(v) => onChange(v === "all")}
      />
      {all && (
        <p className="fine">
          The SEC's data starts about 2007. A sudden jump can mean that the company bought or sold a business, or changed what it
          counts as sales. An empty space means that the figure could not be read safely.
        </p>
      )}
    </div>
  );
}

/** One line item over the years. Bars share a zero line, so losses hang below it. */
export function YearBars({ line, years, currency }: { line: Line; years: Year[]; currency?: string | null }) {
  const [hover, setHover] = useState<number | null>(null);
  const values = years.map((y) => y[line]);
  const real = values.filter((v) => v != null);
  if (!real.length) {
    return <p className="fine">{LINES[line].label} is not reported by this company.</p>;
  }
  const top = Math.max(0, ...real);
  const low = Math.min(0, ...real);
  const span = top - low || 1;
  const y = (v: number) => 6 + ((top - v) / span) * (H - BOTTOM - 12);
  const step = W / years.length;
  const bar = Math.min(step - 3, 34);
  const shown = hover ?? values.findLastIndex((v) => v != null);

  return (
    <figure className="bars" onPointerLeave={() => setHover(null)}>
      <figcaption>
        <strong>{LINES[line].label}</strong>
        <span>
          {lineValue(line, values[shown], currency)} <time>{day(years[shown].period_end, "month")}</time>
        </span>
      </figcaption>
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`${LINES[line].label} by year. Values are in the table below.`}>
        {years.map((year, i) => {
          const v = values[i];
          const x = i * step + (step - bar) / 2;
          const height = v == null ? 0 : Math.max(1, Math.abs(y(v) - y(0)));
          const r = Math.min(4, height, bar / 2);
          return (
            <g key={year.period_end} onPointerEnter={() => setHover(i)}>
              <rect x={i * step} y={0} width={step} height={H} fill="transparent" />
              {v != null && (
                <path
                  className={`bar${v < 0 ? " loss" : ""}${i === shown ? "" : " rest"}`}
                  d={
                    v >= 0
                      ? `M${x} ${y(0)}v${-(height - r)}q0 ${-r} ${r} ${-r}h${bar - 2 * r}q${r} 0 ${r} ${r}v${height - r}z`
                      : `M${x} ${y(0)}v${height - r}q0 ${r} ${r} ${r}h${bar - 2 * r}q${r} 0 ${r} ${-r}v${-(height - r)}z`
                  }
                />
              )}
              {(i === 0 || i === years.length - 1) && (
                <text
                  x={i === 0 ? x : x + bar}
                  y={H - 3}
                  textAnchor={i === 0 ? "start" : "end"}
                >
                  {year.period_end.slice(0, 4)}
                </text>
              )}
            </g>
          );
        })}
        <line x1={0} x2={W} y1={y(0)} y2={y(0)} />
      </svg>
    </figure>
  );
}
