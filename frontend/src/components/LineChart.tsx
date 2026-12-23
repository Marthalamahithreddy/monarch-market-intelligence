import {
  AreaSeries,
  ColorType,
  createChart,
  createSeriesMarkers,
  LineSeries,
  type ISeriesApi,
  type SeriesMarker,
  TickMarkType,
  type Time,
} from "lightweight-charts";
import { useEffect, useRef, useState } from "react";
import { day } from "../lib/format";
import { useTheme } from "../theme/theme";

export type Series = {
  name: string;
  color: string; // name of a CSS variable
  area?: boolean;
  points: { date: string; value: number | null }[];
  markers?: { date: string; side: "buy" | "sell" | "insider" }[];
};

/** The library labels some months with only the day a price falls on, so name the month too. */
function tick(time: Time, type: TickMarkType): string {
  const part = { [TickMarkType.Year]: { year: "numeric" }, [TickMarkType.Month]: { month: "short" } } as const;
  return new Date(`${time}T12:00:00Z`).toLocaleDateString("en-US", {
    timeZone: "UTC",
    ...(type === TickMarkType.Year || type === TickMarkType.Month ? part[type] : { month: "short", day: "numeric" }),
  });
}

/** `series` and `format` must be stable between renders (useMemo or module scope). */
export function LineChart({
  label,
  series,
  format,
  height = 260,
}: {
  label: string;
  series: Series[];
  format: (value: number) => string;
  height?: number;
}) {
  const box = useRef<HTMLDivElement>(null);
  const [at, setAt] = useState<{ date: string; values: (number | null)[] } | null>(null);
  const { version } = useTheme();

  useEffect(() => {
    const css = getComputedStyle(document.documentElement);
    const color = (name: string) => css.getPropertyValue(name).trim();
    const chart = createChart(box.current!, {
      autoSize: true,
      layout: {
        background: { type: ColorType.Solid, color: "transparent" },
        textColor: color("--muted"),
        fontFamily: color("--font"),
        fontSize: (12 * parseFloat(css.fontSize)) / 16,
        attributionLogo: false, // credited in the footer instead
      },
      grid: { vertLines: { visible: false }, horzLines: { color: color("--rule") } },
      // A fixed width lines up charts that share the same dates.
      rightPriceScale: { borderVisible: false, minimumWidth: (72 * parseFloat(css.fontSize)) / 16, entireTextOnly: true },
      timeScale: { borderVisible: false, fixLeftEdge: true, fixRightEdge: true, tickMarkFormatter: tick },
      crosshair: { horzLine: { visible: false, labelVisible: false } },
      localization: { priceFormatter: format },
      // Let the page scroll normally over the chart.
      handleScroll: false,
      handleScale: false,
    });
    const lines = series.map((s) => {
      const base = { lineWidth: 2 as const, priceLineVisible: false, lastValueVisible: false };
      const line: ISeriesApi<"Area"> | ISeriesApi<"Line"> = s.area
        ? chart.addSeries(AreaSeries, {
            ...base,
            lineColor: color(s.color),
            topColor: `${color(s.color)}33`,
            bottomColor: `${color(s.color)}08`,
          })
        : chart.addSeries(LineSeries, { ...base, color: color(s.color) });
      line.setData(
        s.points.map((p) => (p.value == null ? { time: p.date as Time } : { time: p.date as Time, value: p.value })),
      );
      if (s.markers?.length) {
        createSeriesMarkers(
          line as ISeriesApi<"Line">,
          s.markers.map(
            (m): SeriesMarker<Time> => ({
              time: m.date as Time,
              position: m.side === "sell" ? "aboveBar" : "belowBar",
              shape: m.side === "insider" ? "circle" : m.side === "buy" ? "arrowUp" : "arrowDown",
              color: color(m.side === "insider" ? "--ink" : m.side === "buy" ? "--up" : "--down"),
              size: 0.8,
            }),
          ),
        );
      }
      return line;
    });
    chart.timeScale().fitContent();
    chart.subscribeCrosshairMove((move) => {
      if (!move.time) return setAt(null);
      setAt({
        date: String(move.time),
        values: lines.map((line) => (move.seriesData.get(line) as { value?: number } | undefined)?.value ?? null),
      });
    });
    return () => chart.remove();
  }, [series, format, version]);

  const last = series.map((s) => s.points.findLast((p) => p.value != null)?.value ?? null);
  const date = at?.date ?? series[0]?.points.at(-1)?.date;
  const values = at?.values ?? last;
  return (
    <figure className="chart">
      <figcaption>
        <strong>{label}</strong>
        {series.map((s, i) => (
          <span key={s.name} className="key">
            <i style={{ background: `var(${s.color})` }} />
            {s.name} {values[i] == null ? "\u2013" : format(values[i]!)}
          </span>
        ))}
        {series.some((s) => s.markers?.some((m) => m.side === "insider")) && (
          <span className="key">
            <i className="dot" />
            An insider bought
          </span>
        )}
        {date && <time>{day(date)}</time>}
      </figcaption>
      <div ref={box} style={{ height }} role="img" aria-label={`${label}, line chart`} />
    </figure>
  );
}
