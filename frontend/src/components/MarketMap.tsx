import { hierarchy, treemap, treemapSquarify } from "d3-hierarchy";
import { useEffect, useMemo, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import type { Row } from "../lib/api";
import { compact, money, percent } from "../lib/format";

type Node = { name: string; row?: Row; children?: Node[] };

const STEPS = [-3, -2, -1, 1, 2, 3];

/** Seven steps: below -3%, down to -2%, down to -1%, about flat, and the same going up. */
function shade(change: number | null): string {
  if (change == null) return "flat";
  const size = Math.min(3, Math.floor(Math.abs(change)));
  return size === 0 ? "flat" : `${change > 0 ? "up" : "down"}${size}`;
}

export function MarketMap({ rows, matches }: { rows: Row[]; matches: Set<string> | null }) {
  const box = useRef<HTMLDivElement>(null);
  const [size, setSize] = useState({ width: 0, height: 0 });
  const [hover, setHover] = useState<{ row: Row; x: number; y: number } | null>(null);
  const navigate = useNavigate();

  useEffect(() => {
    const observer = new ResizeObserver(([entry]) => {
      const { width, height } = entry.contentRect;
      setSize({ width, height });
    });
    if (box.current) observer.observe(box.current);
    return () => observer.disconnect();
  }, []);

  const layout = useMemo(() => {
    if (!size.width) return null;
    const sectors = new Map<string, Node[]>();
    for (const row of rows) {
      if (!row.on_map || !row.market_cap) continue;
      const list = sectors.get(row.sector) ?? [];
      list.push({ name: row.symbol, row });
      sectors.set(row.sector, list);
    }
    const root = hierarchy<Node>({
      name: "S&P 500",
      children: [...sectors].map(([name, children]) => ({ name, children })),
    })
      .sum((d) => d.row?.market_cap ?? 0)
      .sort((a, b) => (b.value ?? 0) - (a.value ?? 0));
    return treemap<Node>()
      .size([size.width, size.height])
      .tile(treemapSquarify.ratio(1.3))
      .paddingTop((n) => (n.depth === 1 ? 20 : 0))
      .paddingInner((n) => (n.depth === 0 ? 6 : 1))
      .round(true)(root);
  }, [rows, size]);

  return (
    <figure className="map">
      <div
        className="map-box"
        ref={box}
        role="img"
        aria-label="Map of companies. Bigger boxes are bigger companies, and colour shows today's change. The table below has the same data."
        onPointerLeave={() => setHover(null)}
      >
        {layout?.children?.map((sector) => (
          <span
            key={sector.data.name}
            className="map-sector"
            style={{ left: sector.x0, top: sector.y0, width: sector.x1 - sector.x0 }}
          >
            {sector.data.name}
          </span>
        ))}
        {layout?.leaves().map((leaf) => {
          const row = leaf.data.row!;
          const width = leaf.x1 - leaf.x0;
          const height = leaf.y1 - leaf.y0;
          const font = Math.min(width / Math.max(row.symbol.length * 0.85, 2.3), height / 2.1, 30);
          return (
            <div
              key={row.symbol}
              className={`tile ${shade(row.change_pct)}${matches && !matches.has(row.symbol) ? " dim" : ""}`}
              style={{ left: leaf.x0, top: leaf.y0, width, height, fontSize: font }}
              onClick={() => navigate(`/company/${row.symbol}`)}
              onPointerMove={(e) => {
                const area = box.current!.getBoundingClientRect();
                setHover({ row, x: e.clientX - area.left, y: e.clientY - area.top });
              }}
            >
              {font >= 9 && <b>{row.symbol}</b>}
              {font >= 15 && <small>{percent(row.change_pct, 1, true)}</small>}
            </div>
          );
        })}
        {hover && (
          <div
            className="tooltip"
            style={{
              left: Math.min(hover.x + 14, size.width - 232),
              top: hover.y > size.height - 120 ? hover.y - 104 : hover.y + 14,
            }}
          >
            <strong>{hover.row.name}</strong>
            <span>{hover.row.industry}</span>
            <span>
              {money(hover.row.price)}, {percent(hover.row.change_pct, 2, true)} today
            </span>
            <span>Worth {compact(hover.row.market_cap, "$")}</span>
          </div>
        )}
      </div>
      <figcaption>
        <span>Box size is company value. Colour is today's change.</span>
        <span className="map-key" aria-hidden="true">
          {["down3", "down2", "down1", "flat", "up1", "up2", "up3"].map((c, i) => (
            <span key={c}>
              <i className={`tile ${c}`} />
              {c === "flat" ? "flat" : percent(STEPS[i > 3 ? i - 1 : i], 0, true)}
            </span>
          ))}
        </span>
      </figcaption>
    </figure>
  );
}
