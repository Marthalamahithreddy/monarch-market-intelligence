import { useEffect, useRef, useState } from "react";
import type { Year } from "../lib/api";
import { compact, day } from "../lib/format";

const BOTTOM = 22;
const TOP = 6;

/** Both on one scale, so that the gap between the bars is what the business costs to run. Losses hang below the line. */
export function SalesAndProfit({ years }: { years: Year[] }) {
  const box = useRef<SVGSVGElement>(null);
  const [{ width, height }, setSize] = useState({ width: 0, height: 0 });
  const [hover, setHover] = useState<number | null>(null);
  useEffect(() => {
    const observer = new ResizeObserver(([entry]) => setSize(entry.contentRect));
    if (box.current) observer.observe(box.current);
    return () => observer.disconnect();
  }, []);

  const values = years.flatMap((y) => [y.revenue ?? 0, y.net_income ?? 0]);
  const top = Math.max(0, ...values);
  const low = Math.min(0, ...values);
  const y = (v: number) => TOP + ((top - v) / (top - low || 1)) * (height - TOP - BOTTOM);
  const step = width / years.length;
  const bar = Math.max(2, Math.min(step * 0.36, 34));
  const shown = hover ?? years.length - 1;
  const now = years[shown];
  const every = step < 44 ? 3 : 1; // on a phone there is no room for every year

  const part = (value: number | null, x: number, name: string) => {
    if (value == null) return null;
    const size = Math.max(1, Math.abs(y(value) - y(0)));
    return <rect className={name} x={x} y={value < 0 ? y(0) : y(0) - size} width={bar} height={size} rx={Math.min(3, size / 2)} />;
  };
  return (
    <figure className="twin" onPointerLeave={() => setHover(null)}>
      <figcaption>
        <span>
          <i className="sales" />
          Sales <strong>{compact(now.revenue, "$")}</strong>
        </span>
        <span>
          <i className="profit" />
          Profit <strong>{compact(now.net_income, "$")}</strong>
        </span>
        <time>Year to {day(now.period_end, "month")}</time>
      </figcaption>
      <svg ref={box} role="img" aria-label="Sales and profit by year. The table under Financials has the same figures.">
        {width > 0 &&
          years.map((year, i) => {
            const middle = i * step + step / 2;
            return (
              <g key={year.period_end} className={hover != null && i !== shown ? "rest" : undefined} onPointerEnter={() => setHover(i)}>
                <rect x={i * step} y={0} width={step} height={height} fill="transparent" />
                {part(year.revenue, middle - bar - 1, "sales")}
                {part(year.net_income, middle + 1, "profit")}
                {(years.length - 1 - i) % every === 0 && (
                  <text x={middle} y={height - 5} textAnchor="middle">
                    {year.period_end.slice(0, 4)}
                  </text>
                )}
              </g>
            );
          })}
        {width > 0 && <line x1={0} x2={width} y1={y(0)} y2={y(0)} />}
      </svg>
    </figure>
  );
}
