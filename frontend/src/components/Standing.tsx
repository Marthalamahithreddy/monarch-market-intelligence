import { useWidth } from "../lib/width";

export type Placed = { symbol: string; color: string; value: number };
export type Measure = {
  title: string;
  /** Who leads, in a sentence */
  says: string;
  values: Placed[];
  format: (value: number) => string;
};
const LABEL = 58; // pixels a label needs

/** Moves labels apart that would touch, each group around its own middle. `at` must be sorted. */
export function apart(at: number[], gap: number, width: number): number[] {
  const groups: { sum: number; count: number }[] = [];
  at.forEach((x, i) => {
    groups.push({ sum: x - i * gap, count: 1 });
    while (groups.length > 1) {
      const [a, b] = groups.slice(-2);
      if (a.sum / a.count <= b.sum / b.count) break;
      groups.splice(-2, 2, { sum: a.sum + b.sum, count: a.count + b.count });
    }
  });
  const most = width - gap / 2 - (at.length - 1) * gap;
  return groups
    .flatMap((g) => Array<number>(g.count).fill(Math.max(gap / 2, Math.min(most, g.sum / g.count))))
    .map((x, i) => x + i * gap);
}

function Track({ of: { values, format } }: { of: Measure }) {
  const [box, width] = useWidth<HTMLDivElement>();
  const sorted = [...values].sort((a, b) => a.value - b.value);
  const low = Math.min(0, sorted[0].value);
  const high = Math.max(0, sorted.at(-1)!.value);
  const inner = width - LABEL;
  const place = (v: number) => LABEL / 2 + ((v - low) / (high - low || 1)) * inner;
  const dots = sorted.map((v) => place(v.value));
  const labels = apart(dots, LABEL, width);
  return (
    <div className="track" ref={box}>
      {width > 0 && (
        <>
          <svg width={width} height="34" aria-hidden="true">
            <line x1={LABEL / 2} x2={width - LABEL / 2} y1="9" y2="9" />
            <line className="zero" x1={place(0)} x2={place(0)} y1="2" y2="16" />
            {sorted.map((v, i) => (
              <g key={v.symbol}>
                <path d={`M${dots[i]} 9V20L${labels[i]} 32`} />
              </g>
            ))}
            {sorted.map((v, i) => (
              <circle key={v.symbol} cx={dots[i]} cy="9" r="6" style={{ fill: `var(${v.color})` }} />
            ))}
          </svg>
          <ul>
            {sorted.map((v, i) => (
              <li key={v.symbol} style={{ left: labels[i] }}>
                <strong>{v.symbol}</strong>
                {format(v.value)}
              </li>
            ))}
          </ul>
        </>
      )}
    </div>
  );
}

/** Every company as a dot on the same line, one line for each measure. The small mark on a line is zero. */
export function Standing({ measures }: { measures: Measure[] }) {
  return (
    <div className="standings">
      {measures.map((m) => (
        <div key={m.title}>
          <h3>{m.title}</h3>
          <p>{m.says}</p>
          <Track of={m} />
        </div>
      ))}
    </div>
  );
}
