import {
  AreaSeries,
  type AutoscaleInfo,
  BaselineSeries,
  ColorType,
  createChart,
  createSeriesMarkers,
  HistogramSeries,
  LineSeries,
  LineStyle,
  PriceScaleMode,
  type ISeriesApi,
  type SeriesMarker,
  TickMarkType,
  type Time,
} from "lightweight-charts";
import { useEffect, useRef, useState } from "react";
import { day, hour, moment } from "../lib/format";
import { useHidden } from "../lib/hide";
import { useTheme } from "../theme/theme";

export type Series = {
  name: string;
  color: string; // name of a CSS variable
  area?: boolean;
  /** For what the others are measured against. */
  dashed?: boolean;
  /** Draws a dashed line here and colours the price by the side it is on. */
  base?: number;
  /** A calendar day, or seconds since 1970 for a time within the day. */
  points: { date: string | number; value: number | null }[];
  markers?: { date: string; side: "buy" | "sell" | "insider" }[];
};
/** Grey bars in a strip of their own under the lines, on a scale of their own. */
export type Bars = { name: string; points: Series["points"]; format: (value: number) => string };

/** When the highest line ends this many times above the lowest, use `log`. */
export const WIDE = 12;

/** The library labels some months with only the day a price falls on, so name the month too. */
function tick(time: Time, type: TickMarkType): string {
  if (typeof time === "number") {
    return type === TickMarkType.Time || type === TickMarkType.TimeWithSeconds ? hour(time) : moment(time).split(",")[0];
  }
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
  when,
  log = false,
  bars,
}: {
  label: string;
  series: Series[];
  format: (value: number) => string;
  /** Pixels, or any CSS length. */
  height?: number | string;
  /** What to call a date, where the real one means nothing or must stay hidden. Must be stable too. */
  when?: (date: string) => string;
  /** The same step up is the same percentage, so that a line that grew a hundredfold does not flatten the others. */
  log?: boolean;
  /** Must be stable too. */
  bars?: Bars;
}) {
  const box = useRef<HTMLDivElement>(null);
  const [at, setAt] = useState<{ date: string | number; values: (number | null)[] } | null>(null);
  const { version } = useTheme();
  const hidden = useHidden(); // `format` then gives other labels

  useEffect(() => {
    const css = getComputedStyle(document.documentElement);
    const color = (name: string) => css.getPropertyValue(name).trim();
    const chart = createChart(box.current!, {
      autoSize: true,
      layout: {
        background: { type: ColorType.Solid, color: "transparent" },
        panes: { separatorColor: "transparent", separatorHoverColor: "transparent", enableResize: false },
        textColor: color("--muted"),
        fontFamily: color("--font"),
        fontSize: (12 * parseFloat(css.fontSize)) / 16,
        attributionLogo: false, // credited in the footer and on the Why Monarch page instead
      },
      grid: { vertLines: { visible: false }, horzLines: { color: color("--rule") } },
      // A fixed width lines up charts that share the same dates.
      rightPriceScale: { borderVisible: false, minimumWidth: (72 * parseFloat(css.fontSize)) / 16, entireTextOnly: true, mode: log ? PriceScaleMode.Logarithmic : PriceScaleMode.Normal },
      timeScale: { borderVisible: false, timeVisible: true, fixLeftEdge: true, fixRightEdge: true, tickMarkFormatter: when ? (t: Time) => when(String(t)) : tick },
      crosshair: { horzLine: { visible: false, labelVisible: false } },
      localization: {
        ...(!bars && { priceFormatter: format }), // it would name the bars too
        timeFormatter: (t: Time) => when ? when(String(t)) : (typeof t === "number" ? moment(t).replace(" New York time", "") : day(String(t))),
      },
      // Let the page scroll normally over the chart.
      handleScroll: false,
      handleScale: false,
    });
    const lines = series.map((s) => {
      const own = bars && { priceFormat: { type: "custom" as const, formatter: format, minMove: 0.01 } };
      const base = { lineWidth: 2 as const, priceLineVisible: false, lastValueVisible: false, ...own };
      const line: ISeriesApi<"Area"> | ISeriesApi<"Line"> | ISeriesApi<"Baseline"> = s.base !== undefined
        ? chart.addSeries(BaselineSeries, {
            ...base,
            lastValueVisible: true,
            baseValue: { type: "price", price: s.base },
            // Keep the dashed line in view when the price stays away from it.
            autoscaleInfoProvider: (original: () => AutoscaleInfo | null) => {
              const info = original();
              if (!info?.priceRange) return info;
              const { minValue, maxValue } = info.priceRange;
              return { ...info, priceRange: { minValue: Math.min(minValue, s.base!), maxValue: Math.max(maxValue, s.base!) } };
            },
            topLineColor: color("--up"),
            topFillColor1: `${color("--up")}40`,
            topFillColor2: `${color("--up")}08`,
            bottomLineColor: color("--down"),
            bottomFillColor1: `${color("--down")}08`,
            bottomFillColor2: `${color("--down")}40`,
          })
        : s.area
        ? chart.addSeries(AreaSeries, {
            ...base,
            lineColor: color(s.color),
            topColor: `${color(s.color)}33`,
            bottomColor: `${color(s.color)}08`,
          })
        : chart.addSeries(LineSeries, { ...base, color: color(s.color), lineStyle: s.dashed ? LineStyle.Dashed : LineStyle.Solid });
      line.setData(
        s.points.map((p) => (p.value == null ? { time: p.date as Time } : { time: p.date as Time, value: p.value })),
      );
      if (s.base !== undefined) {
        line.createPriceLine({
          price: s.base,
          color: color("--muted"),
          lineWidth: 1,
          lineStyle: LineStyle.Dashed,
          axisLabelVisible: false,
        });
      }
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
    const below = bars && chart.addSeries(
      HistogramSeries,
      { color: `${color("--muted")}99`, priceLineVisible: false, lastValueVisible: false, priceFormat: { type: "custom", formatter: bars.format, minMove: 1 } },
      1,
    );
    if (bars && below) {
      below.setData(bars.points.map((p) => (p.value == null ? { time: p.date as Time } : { time: p.date as Time, value: p.value })));
      below.priceScale().applyOptions({ scaleMargins: { top: 0.15, bottom: 0 } });
      chart.panes()[0].setStretchFactor(4);
      chart.panes()[1].setStretchFactor(1);
    }
    const drawn = below ? [...lines, below] : lines;
    chart.timeScale().fitContent();
    chart.subscribeCrosshairMove((move) => {
      if (!move.time) return setAt(null);
      setAt({
        date: typeof move.time === "number" ? move.time : String(move.time),
        values: drawn.map((line) => (move.seriesData.get(line) as { value?: number } | undefined)?.value ?? null),
      });
    });
    return () => chart.remove();
  }, [series, format, version, hidden, when, log, bars]);

  const end = series[0]?.points.at(-1)?.date;
  const last = series.map((s) => s.points.findLast((p) => p.value != null)?.value ?? null);
  if (bars) last.push(bars.points.find((p) => p.date === end)?.value ?? null); // none yet while the market is open
  const date = at?.date ?? end;
  const values = at?.values ?? last;
  return (
    <figure className="chart">
      <figcaption>
        <strong>{label}</strong>
        {series.map((s, i) => (
          <span key={s.name} className={s.dashed ? "key dashed" : "key"}>
            <i style={{ background: `var(${s.color})` }} />
            {s.name} {values[i] == null ? "-" : format(values[i]!)}
          </span>
        ))}
        {bars && (
          <span className="key">
            <i style={{ background: "var(--muted)" }} />
            {bars.name} {values[series.length] == null ? "-" : bars.format(values[series.length]!)}
          </span>
        )}
        {series.some((s) => s.markers?.some((m) => m.side === "insider")) && (
          <span className="key">
            <i className="dot" />
            An insider bought
          </span>
        )}
        {date && <time>{typeof date === "number" ? moment(date) : when ? when(date) : day(date)}</time>}
      </figcaption>
      <div ref={box} style={{ height }} role="img" aria-label={`${label}${bars ? `, and ${bars.name.toLowerCase()}` : ""}, line chart`} />
    </figure>
  );
}
