import { useEffect, useRef, useState } from "react";
import type { Earnings } from "../lib/api";
import { day, money } from "../lib/format";

const H = 190;
const [TOP, BOTTOM, LEFT] = [16, 46, 48];
const LABEL = 4.2; // rem that each date needs

/** Expected and reported profit per share. A ring is the forecast and a dot is the result. A phone shows the latest few. */
export function Forecasts({ rows: all }: { rows: Earnings["forecasts"] }) {
  const box = useRef<SVGSVGElement>(null);
  const [W, setWidth] = useState(896);
  const enough = all.filter((r) => r.reported != null).length >= 2;
  useEffect(() => {
    if (!enough) return;
    const observer = new ResizeObserver(([entry]) => setWidth(Math.max(240, Math.round(entry.contentRect.width))));
    observer.observe(box.current!);
    return () => observer.disconnect();
  }, [enough]);
  if (!enough) return null;
  const rem = parseFloat(getComputedStyle(document.documentElement).fontSize);
  const rows = all.slice(-Math.max(3, Math.floor((W - LEFT) / (LABEL * rem))));
  const known = rows.flatMap((r) => [r.expected, ...(r.reported == null ? [] : [r.reported])]);
  const [low, high] = [Math.min(...known), Math.max(...known)];
  const room = (high - low || Math.abs(high) || 1) * 0.12;
  const y = (v: number) => TOP + ((high + room - v) / (high - low + 2 * room)) * (H - TOP - BOTTOM);
  const step = (W - LEFT) / rows.length;
  const beat = (r: (typeof rows)[number]) => Number((r.reported! - r.expected).toFixed(2));
  const done = rows.filter((r) => r.reported != null);
  const above = done.filter((r) => beat(r) > 0).length;
  return (
    <figure className="forecasts">
      <figcaption>
        <strong>Profit per share against forecasts</strong>
        <span className="key">
          <i className="ring" /> Expected
        </span>
        <span className="key">
          <i className="dot" /> Reported
        </span>
      </figcaption>
      <svg ref={box} height={H} viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`Reported profit was above the forecast in ${above} of the last ${done.length} results.`}>
        {[high, (high + low) / 2, low].map((v) => (
          <g key={v}>
            <line x1={LEFT} x2={W} y1={y(v)} y2={y(v)} />
            <text x={0} y={y(v) + 4}>
              {money(v)}
            </text>
          </g>
        ))}
        {rows.map((r, i) => {
          const x = LEFT + step * (i + 0.5);
          const by = r.reported == null ? null : beat(r);
          const side = by == null || by === 0 ? "" : by > 0 ? "up" : "down";
          return (
            <g key={r.date} className={side}>
              <title>
                {`${day(r.date)}: expected ${money(r.expected)}`}
                {r.reported != null && `, reported ${money(r.reported)}`}
              </title>
              <rect x={x - step / 2} y={0} width={step} height={H} fill="transparent" />
              {r.reported != null && <circle className="reported" cx={x} cy={y(r.reported)} r={7} />}
              <circle className="expected" cx={x} cy={y(r.expected)} r={7} />
              <text x={x} y={H - 24} textAnchor="middle">
                {day(r.date, "month")}
              </text>
              <text className="by" x={x} y={H - 6} textAnchor="middle">
                {by == null ? "Next" : by === 0 ? "Met" : `${by > 0 ? "+" : "\u2212"}${money(Math.abs(by))}`}
              </text>
            </g>
          );
        })}
      </svg>
      <p className="fine">
        Analysts' average forecast and the result as they count it, from Yahoo Finance. It can leave out one-off costs, so it may
        differ from the company's own SEC figures.
      </p>
    </figure>
  );
}
