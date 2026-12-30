import { hierarchy, treemap, treemapSquarify } from "d3-hierarchy";
import { memo, type PointerEvent, type ReactNode, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { percent } from "../lib/format";
import { Segments } from "./Segments";

type Company = { symbol: string; name: string; sector: string };
type Starts = [number, number, number];
type View<R> = {
  label: string;
  /** What the colour stands for, as a sentence. */
  means: string;
  /** Where each colour starts, in percent. */
  starts: Starts;
  /** The name of the middle colour. */
  middle: string;
  value: (row: R) => number | null;
};
/** What a map shows: how big a cell is, the ways to colour it, and what the tooltip says. Keep it outside the component. */
export type Plan<R> = {
  bigger: string;
  size: (row: R) => number | null;
  views: Record<string, View<R>>;
  tip: (row: R) => ReactNode;
};

type Node<R> = { name: string; row?: R; size?: number; children?: Node<R>[] };
type Cell = { symbol: string; x: number; y: number; width: number; height: number; font: number };
type Box = { x: number; y: number; width: number; height: number };

function shade(value: number | null, starts: Starts): string {
  if (value == null) return "flat";
  const step = starts.filter((s) => Math.abs(value) >= s).length;
  return step === 0 ? "flat" : `${value > 0 ? "up" : "down"}${step}`;
}

/** About how wide a ticker is, in letter heights. W is more than twice as wide as I. */
function breadth(symbol: string): number {
  return [...symbol].reduce((sum, c) => sum + ("MW".includes(c) ? 1.05 : "IJ".includes(c) ? 0.45 : 0.75), 0.2);
}

/** Small cells close into spots, like the ones along a monarch's wing edge. */
function corner(width: number, height: number): number {
  const side = Math.min(width, height);
  return side < 16 ? side / 2 : Math.min(14, 4 + side * 0.07);
}

/** Drawn while prices load: made-up sectors, so that the real map appears in a familiar shape. */
const WAITING: Node<never>[] = [34, 13, 11, 10, 9, 8, 5, 3, 3, 2, 2].map((size, i) => ({
  name: String(i),
  children: Array.from({ length: 14 }, (_, n) => ({ name: `${i}-${n}`, size: size / (n + 1.5) })),
}));

function place<R>(groups: Node<R>[], { width, height }: { width: number; height: number }) {
  const root = hierarchy<Node<R>>({ name: "Market", children: groups })
    .sum((d) => d.size ?? 0)
    .sort((a, b) => (b.value ?? 0) - (a.value ?? 0));
  return treemap<Node<R>>()
    .size([width, height])
    .tile(treemapSquarify.ratio(1.3))
    .paddingTop((n) => (n.depth === 1 ? 22 : 0))
    .paddingInner((n) => (n.depth === 0 ? 8 : 2))
    .round(true)(root);
}

/** Kept apart from the tooltip, so that moving the pointer does not redraw 500 cells. */
const Cells = memo(function Cells({
  cells,
  values,
  starts,
  matches,
}: {
  cells: Cell[];
  values: Map<string, number | null>;
  starts: Starts;
  matches: Set<string> | null;
}) {
  return cells.map(({ symbol, x, y, width, height, font }) => (
    <div
      key={symbol}
      data-symbol={symbol}
      className={`tile ${shade(values.get(symbol) ?? null, starts)}${matches && !matches.has(symbol) ? " dim" : ""}`}
      style={{ left: x, top: y, width, height, fontSize: font, borderRadius: corner(width, height) }}
    >
      {font >= 9 && <b>{symbol}</b>}
      {font >= 15 && <small>{percent(values.get(symbol), 1, true)}</small>}
    </div>
  ));
});

const SHORTER: Record<string, string> = {
  "Information Technology": "Tech",
  "Communication Services": "Media",
  "Consumer Discretionary": "Shopping",
  "Consumer Staples": "Staples",
  "Health Care": "Health",
  "Real Estate": "Property",
};

/** A sector's name, or a shorter one where it does not fit. The smallest ones say it only when pointed at. */
function Sector({ name, x, y, width, onClick }: { name: string; x: number; y: number; width: number; onClick: () => void }) {
  const button = useRef<HTMLButtonElement>(null);
  useLayoutEffect(() => {
    const b = button.current!;
    for (const text of [name, SHORTER[name], ""]) {
      if (text === undefined) continue;
      b.textContent = text;
      if (b.scrollWidth <= b.clientWidth) break;
    }
  });
  return (
    <button ref={button} type="button" className="map-sector" aria-label={name} title={name} style={{ left: x, top: y, width }} onClick={onClick} />
  );
}

let opened = false; // the map unfolds once per visit, not each time you come back

export function MarketMap<R extends Company>({
  plan,
  rows,
  matches,
  sector,
  onSector,
  note,
}: {
  plan: Plan<R>;
  /** null while they load */
  rows: R[] | null;
  matches: Set<string> | null;
  sector: string | null;
  onSector: (sector: string | null) => void;
  /** What the map leaves out */
  note?: string;
}) {
  const box = useRef<HTMLDivElement>(null);
  const tip = useRef<HTMLDivElement>(null);
  const [size, setSize] = useState({ width: 0, height: 0 });
  const [view, setView] = useState(() => Object.keys(plan.views)[0]);
  const [hover, setHover] = useState<R | null>(null);
  const [opening] = useState(() => !opened);
  const navigate = useNavigate();

  useEffect(() => {
    opened = true;
    let timer = 0;
    let first = true;
    // The sidebar changes the width a little at a time. The cells are placed again once it has settled.
    const observer = new ResizeObserver(([entry]) => {
      const { width, height } = entry.contentRect;
      clearTimeout(timer);
      timer = window.setTimeout(() => setSize({ width, height }), first ? 0 : 90);
      first = false;
    });
    if (box.current) observer.observe(box.current);
    return () => {
      clearTimeout(timer);
      observer.disconnect();
    };
  }, []);

  const { sectors, cells, ghosts, bySymbol } = useMemo(() => {
    const none = { sectors: [], cells: [] as Cell[], ghosts: [] as Box[], bySymbol: new Map<string, R>() };
    if (!size.width) return none;
    if (!rows) {
      const ghosts = place(WAITING, size)
        .leaves()
        .map((leaf) => ({ x: leaf.x0, y: leaf.y0, width: leaf.x1 - leaf.x0, height: leaf.y1 - leaf.y0 }));
      return { ...none, ghosts };
    }
    const groups = new Map<string, Node<R>[]>();
    const bySymbol = new Map<string, R>();
    for (const row of rows) {
      const size = plan.size(row);
      if (!size || size < 0 || (sector && row.sector !== sector)) continue;
      bySymbol.set(row.symbol, row);
      const list = groups.get(row.sector) ?? [];
      list.push({ name: row.symbol, row, size });
      groups.set(row.sector, list);
    }
    if (!groups.size) return none;
    const layout = place(
      [...groups].map(([name, children]) => ({ name, children })),
      size,
    );
    return {
      ...none,
      bySymbol,
      sectors: (layout.children ?? []).map((s) => ({ name: s.data.name, x: s.x0, y: s.y0, width: s.x1 - s.x0 })),
      cells: layout.leaves().map((leaf): Cell => {
        const symbol = leaf.data.name;
        const width = leaf.x1 - leaf.x0;
        const height = leaf.y1 - leaf.y0;
        const font = Math.min(width / Math.max(breadth(symbol), 2.3), height / 2.1, 34);
        return { symbol, x: leaf.x0, y: leaf.y0, width, height, font };
      }),
    };
  }, [rows, size, sector, plan]);
  const shown = plan.views[view];
  const values = useMemo(() => new Map(rows?.map((r) => [r.symbol, shown.value(r)])), [rows, shown]);
  const options = useMemo(() => Object.fromEntries(Object.entries(plan.views).map(([k, v]) => [k, v.label])), [plan]);

  const symbolAt = (e: { target: EventTarget }) =>
    (e.target as HTMLElement).closest<HTMLElement>("[data-symbol]")?.dataset.symbol;

  function move(e: PointerEvent) {
    const row = bySymbol.get(symbolAt(e) ?? "") ?? null;
    if (row !== hover) setHover(row);
    if (!tip.current || !box.current) return;
    const area = box.current.getBoundingClientRect();
    const [x, y] = [e.clientX - area.left, e.clientY - area.top];
    const left = Math.min(x + 16, size.width - 252);
    const top = y > size.height - 150 ? y - 132 : y + 16;
    tip.current.style.transform = `translate(${left}px, ${top}px)`;
  }

  const [one, two, three] = shown.starts;
  return (
    <figure className="wing">
      <div className="wing-head">
        {sector ? (
          <span>
            {sector}.{" "}
            <button type="button" className="link" onClick={() => onSector(null)}>
              Show all sectors
            </button>
          </span>
        ) : (
          <span>{plan.bigger} Choose a sector's name to see only that one.</span>
        )}
        <Segments label="Colour the map by" options={options} value={view} onChange={setView} />
      </div>
      <div className={rows && opening ? "map-box opening" : "map-box"} ref={box}>
        {ghosts.length > 0 && (
          <div className="map-ghosts" aria-hidden="true">
            {ghosts.map((g, i) => (
              <i key={i} style={{ left: g.x, top: g.y, width: g.width, height: g.height, borderRadius: corner(g.width, g.height) }} />
            ))}
          </div>
        )}
        <div
          className="map-cells"
          role="img"
          aria-hidden={!rows}
          aria-label={`Map of companies. ${shown.means} The table below has the same data.`}
          onPointerMove={move}
          onPointerLeave={() => setHover(null)}
          onClick={(e) => {
            const symbol = symbolAt(e);
            if (symbol) navigate(`/company/${symbol}`);
          }}
        >
          <Cells cells={cells} values={values} starts={shown.starts} matches={matches} />
        </div>
        {sectors.map((s) => (
          <Sector key={s.name} {...s} onClick={() => onSector(sector ? null : s.name)} />
        ))}
        <div className="tooltip" ref={tip} hidden={!hover} style={{ display: hover ? undefined : "none" }}>
          {hover && (
            <>
              <strong>{hover.name}</strong>
              {plan.tip(hover)}
            </>
          )}
        </div>
      </div>
      <figcaption className="map-key">
        <span>
          {shown.means} {note}
        </span>
        {(
          [
            ["down3", `${percent(-three, 0)} or lower`],
            ["down2", percent(-two, 0)],
            ["down1", percent(-one, 0)],
            ["flat", shown.middle],
            ["up1", percent(one, 0, true)],
            ["up2", percent(two, 0, true)],
            ["up3", `${percent(three, 0, true)} or higher`],
          ] as const
        ).map(([name, text]) => (
          <span key={name}>
            <i className={`tile ${name}`} />
            {text}
          </span>
        ))}
      </figcaption>
    </figure>
  );
}
