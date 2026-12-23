import { hierarchy, treemap, treemapSquarify } from "d3-hierarchy";
import { memo, type PointerEvent, useEffect, useMemo, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import type { Row } from "../lib/api";
import { compact, money, percent } from "../lib/format";
import { Segments } from "./Segments";

type Node = { name: string; row?: Row; size?: number; children?: Node[] };
type Cell = { row: Row; x: number; y: number; width: number; height: number; font: number };
type Box = { x: number; y: number; width: number; height: number };
type View = "change_pct" | "vs_sma50" | "vs_sma200";

const VIEWS: Record<View, string> = { change_pct: "Today", vs_sma50: "vs 50-day", vs_sma200: "vs 200-day" };
const MEANS: Record<View, string> = {
  change_pct: "Colour is the change since the previous close.",
  vs_sma50: "Colour is the price against its average of the last 50 trading days.",
  vs_sma200: "Colour is the price against its average of the last 200 trading days.",
};
/** Where each colour starts, in percent. A price sits further from its average than it moves in a day. */
const STARTS: Record<View, [number, number, number]> = {
  change_pct: [1, 2, 3],
  vs_sma50: [3, 6, 12],
  vs_sma200: [5, 10, 20],
};

function shade(value: number | null, starts: [number, number, number]): string {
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
const WAITING: Node[] = [34, 13, 11, 10, 9, 8, 5, 3, 3, 2, 2].map((size, i) => ({
  name: String(i),
  children: Array.from({ length: 14 }, (_, n) => ({ name: `${i}-${n}`, size: size / (n + 1.5) })),
}));

function place(groups: Node[], { width, height }: { width: number; height: number }) {
  const root = hierarchy<Node>({ name: "Market", children: groups })
    .sum((d) => d.row?.market_cap ?? d.size ?? 0)
    .sort((a, b) => (b.value ?? 0) - (a.value ?? 0));
  return treemap<Node>()
    .size([width, height])
    .tile(treemapSquarify.ratio(1.3))
    .paddingTop((n) => (n.depth === 1 ? 22 : 0))
    .paddingInner((n) => (n.depth === 0 ? 8 : 2))
    .round(true)(root);
}

/** Kept apart from the tooltip, so that moving the pointer does not redraw 500 cells. */
const Cells = memo(function Cells({
  cells,
  view,
  matches,
}: {
  cells: Cell[];
  view: View;
  matches: Set<string> | null;
}) {
  return cells.map(({ row, x, y, width, height, font }) => (
    <div
      key={row.symbol}
      data-symbol={row.symbol}
      className={`tile ${shade(row[view], STARTS[view])}${matches && !matches.has(row.symbol) ? " dim" : ""}`}
      style={{ left: x, top: y, width, height, fontSize: font, borderRadius: corner(width, height) }}
    >
      {font >= 9 && <b>{row.symbol}</b>}
      {font >= 15 && <small>{percent(row[view], 1, true)}</small>}
    </div>
  ));
});

let opened = false; // the map unfolds once per visit, not each time you come back

export function MarketMap({
  rows,
  matches,
  sector,
  onSector,
}: {
  /** null while prices load */
  rows: Row[] | null;
  matches: Set<string> | null;
  sector: string | null;
  onSector: (sector: string | null) => void;
}) {
  const box = useRef<HTMLDivElement>(null);
  const tip = useRef<HTMLDivElement>(null);
  const [size, setSize] = useState({ width: 0, height: 0 });
  const [view, setView] = useState<View>("change_pct");
  const [hover, setHover] = useState<Row | null>(null);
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
    const none = { sectors: [], cells: [] as Cell[], ghosts: [] as Box[], bySymbol: new Map<string, Row>() };
    if (!size.width) return none;
    if (!rows) {
      const ghosts = place(WAITING, size)
        .leaves()
        .map((leaf) => ({ x: leaf.x0, y: leaf.y0, width: leaf.x1 - leaf.x0, height: leaf.y1 - leaf.y0 }));
      return { ...none, ghosts };
    }
    const groups = new Map<string, Node[]>();
    const bySymbol = new Map<string, Row>();
    for (const row of rows) {
      if (!row.on_map || !row.market_cap || (sector && row.sector !== sector)) continue;
      bySymbol.set(row.symbol, row);
      const list = groups.get(row.sector) ?? [];
      list.push({ name: row.symbol, row });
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
        const row = leaf.data.row!;
        const width = leaf.x1 - leaf.x0;
        const height = leaf.y1 - leaf.y0;
        const font = Math.min(width / Math.max(breadth(row.symbol), 2.3), height / 2.1, 34);
        return { row, x: leaf.x0, y: leaf.y0, width, height, font };
      }),
    };
  }, [rows, size, sector]);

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

  const [one, two, three] = STARTS[view];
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
          <span>Bigger cells are bigger companies. Choose a sector's name to see only that one.</span>
        )}
        <Segments label="Colour the map by" options={VIEWS} value={view} onChange={setView} />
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
          aria-label={`Map of companies. ${MEANS[view]} The table below has the same data.`}
          onPointerMove={move}
          onPointerLeave={() => setHover(null)}
          onClick={(e) => {
            const symbol = symbolAt(e);
            if (symbol) navigate(`/company/${symbol}`);
          }}
        >
          <Cells cells={cells} view={view} matches={matches} />
        </div>
        {sectors.map((s) => (
          <button
            key={s.name}
            type="button"
            className="map-sector"
            style={{ left: s.x, top: s.y, width: s.width }}
            onClick={() => onSector(sector ? null : s.name)}
          >
            {s.name}
          </button>
        ))}
        <div className="tooltip" ref={tip} hidden={!hover} style={{ display: hover ? undefined : "none" }}>
          {hover && (
            <>
              <strong>{hover.name}</strong>
              <span>{hover.industry}</span>
              <b>
                {money(hover.price)} {percent(hover.change_pct, 2, true)}
              </b>
              <span>Worth {compact(hover.market_cap, "$")}</span>
            </>
          )}
        </div>
      </div>
      <figcaption className="map-key">
        <span>{MEANS[view]}</span>
        {(
          [
            ["down3", `${percent(-three, 0)} or lower`],
            ["down2", percent(-two, 0)],
            ["down1", percent(-one, 0)],
            ["flat", "Little change"],
            ["up1", percent(one, 0, true)],
            ["up2", percent(two, 0, true)],
            ["up3", `${percent(three, 0, true)} or higher`],
          ] as const
        ).map(([name, text]) => (
          <span key={name}>
            <i className={`tile ${name}`} />
            {name === "flat" && view !== "change_pct" ? "Close to it" : text}
          </span>
        ))}
      </figcaption>
    </figure>
  );
}
