import { type CSSProperties, type PointerEvent, useMemo, useState } from "react";
import { type Dollar, type Past, type Spread, useApi } from "../lib/api";
import { compact, day, percent } from "../lib/format";
import { Failed } from "./Bits";
import { Help } from "./Help";
import { Segments } from "./Segments";

const TABS = { invest: "If you had invested", wait: "Does waiting help?", dollar: "Where $1 goes" };
type Tab = keyof typeof TABS;

const whole = (v: number) => (v >= 1e6 ? compact(v, "$") : `$${Math.round(v).toLocaleString("en-US")}`);

/** An answer that is read out once a slider rests, not at every step. */
function Slider({ label, value, max, text, onChange }: { label: string; value: number; max: number; text: string; onChange: (v: number) => void }) {
  return (
    <input
      type="range"
      className="try-range"
      aria-label={label}
      aria-valuetext={text}
      min={0}
      max={max}
      value={value}
      onChange={(e) => onChange(Number(e.target.value))}
    />
  );
}

/** Points for a line in a box of 1000 by 100. More than about 900 cannot be told apart at this size. */
function path(values: number[], from: number, to: number, count: number, scale: (v: number) => number): string {
  const out: string[] = [];
  const step = Math.max(1, Math.round(count / 900));
  for (let i = from; i <= to; i = i === to ? to + 1 : Math.min(i + step, to)) {
    out.push(`${((i / (count - 1)) * 1000).toFixed(1)} ${scale(values[i]).toFixed(2)}`);
  }
  return out.length > 1 ? `M${out.join("L")}` : "";
}

function Invested({ symbol, past }: { symbol: string; past: Past }) {
  const { dates, stock, market } = past;
  const last = dates.length - 1;
  const yearsBack = (n: number) => {
    const day = `${Number(dates[last].slice(0, 4)) - n}${dates[last].slice(4)}`;
    return dates.findLastIndex((d) => d <= day);
  };
  const [start, setStart] = useState(() => Math.max(0, ...[20, 10, 5].map(yearsBack).filter((i) => i >= 0).slice(0, 1)));
  const [typed, setTyped] = useState("1000");
  const amount = Math.min(1e9, Math.max(1, Number(typed) || 1000));

  // Someone who bought last week knows nothing yet, so the luckiest and unluckiest days are at least a year old.
  const [lucky, unlucky] = useMemo(() => {
    const year = yearsBack(1);
    const old = stock.slice(0, (year > 0 ? year : last - 1) + 1);
    return [old.indexOf(Math.min(...old)), old.indexOf(Math.max(...old))];
  }, [past]);

  const mine = stock.map((v) => (amount * v) / stock[start]);
  // The S&P 500 fund began in 1993. A purchase before that has nothing to be set against.
  const other = market?.[start];
  const theirs = other ? market.map((v) => (amount * (v ?? 0)) / other) : null;
  let low = start;
  let top = amount;
  for (let i = start; i <= last; i++) {
    if (mine[i] < mine[low]) low = i;
    top = Math.max(top, mine[i], theirs?.[i] ?? 0);
  }
  // The line before the start is only there to choose from, and may leave the picture.
  const scale = (v: number) => 98 - Math.min(1.02, v / top) * 94;
  const now = mine[last];
  const x = (i: number) => `${(i / last) * 100}%`;
  const lost = (mine[low] / amount - 1) * 100;

  function drag(e: PointerEvent<HTMLDivElement>) {
    if (e.type === "pointerdown") e.currentTarget.setPointerCapture(e.pointerId);
    else if (!e.currentTarget.hasPointerCapture(e.pointerId)) return;
    const box = e.currentTarget.getBoundingClientRect();
    setStart(Math.round(Math.min(1, Math.max(0, (e.clientX - box.left) / box.width)) * (last - 1)));
  }
  const presets: [string, number][] = [
    ...[1, 5, 10, 20].map((n): [string, number] => [n === 1 ? "1 year ago" : `${n} years ago`, yearsBack(n)]),
    ["First day", 0],
    ["Luckiest day", lucky],
    ["Unluckiest day", unlucky],
  ];
  return (
    <>
      <p className="try-answer">
        <label>
          $
          <input
            type="number"
            inputMode="decimal"
            aria-label="Dollars invested"
            min={1}
            max={1e9}
            value={typed}
            onChange={(e) => setTyped(e.target.value)}
            onBlur={() => setTyped(String(amount))}
          />
        </label>{" "}
        put in on {day(dates[start])} would now be <b className={now < amount ? "fell" : "rose"}>{whole(now)}</b>
      </p>
      <div className="try-keys">
        <span className="key">
          <i style={{ background: "var(--ink)" }} />
          {symbol} {whole(now)}
        </span>
        {theirs && (
          <span className="key">
            <i style={{ background: "var(--second)" }} />
            S&amp;P 500 fund {whole(theirs[last])}
          </span>
        )}
        {market && !theirs && <span className="fine">The S&amp;P 500 fund only began in {day(dates[market.findIndex((v) => v != null)], "month")}</span>}
      </div>
      <div className="try-plot" onPointerDown={drag} onPointerMove={drag}>
        <svg viewBox="0 0 1000 100" preserveAspectRatio="none" aria-hidden="true">
          <line x1={0} x2={1000} y1={scale(amount)} y2={scale(amount)} />
          <path className="before" d={path(mine, 0, start, dates.length, scale)} />
          {theirs && <path className="other" d={path(theirs, start, last, dates.length, scale)} />}
          <path className="own" d={path(mine, start, last, dates.length, scale)} />
        </svg>
        <span className="try-line" style={{ left: x(start) }} aria-hidden="true">
          <i style={{ top: `${scale(amount)}%` }} />
        </span>
        {low > start && <i className="try-low" style={{ left: x(low), top: `${scale(mine[low])}%` }} aria-hidden="true" />}
      </div>
      <Slider label="Day you invested" value={start} max={last - 1} text={day(dates[start])} onChange={setStart} />
      <div className="try-ends" aria-hidden="true">
        <span>{day(dates[0], "month")}</span>
        <span>Drag to choose the day</span>
        <span>Today</span>
      </div>
      <div className="try-picks">
        {presets
          .filter(([, i]) => i >= 0)
          .map(([name, i]) => (
            <button key={name} type="button" aria-pressed={i === start} onClick={() => setStart(i)}>
              {name}
            </button>
          ))}
      </div>
      <p>
        {low === start ? (
          "It never fell below what you put in."
        ) : (
          <>
            <i className="try-low key-low" aria-hidden="true" /> On the way it was down to <strong>{whole(mine[low])}</strong> ({percent(lost, 0)}), on{" "}
            {day(dates[low])}. Would you have kept it?
          </>
        )}
      </p>
      <p className="fine">
        With dividends put back in, before tax. Nobody can pick the luckiest day in advance. The past does not predict what comes next.
      </p>
    </>
  );
}

const BINS = 25;

/** A hundred results as dots, piled up by size. They glide to their new places when the wait changes. */
function Dots({ of }: { of: Spread }) {
  const [low, high] = [Math.min(0, of.dots[0]), Math.max(0, of.dots.at(-1)!)];
  const width = (high - low) / (BINS - 1) || 1;
  // Zero falls between two piles, so a pile is all gains or all losses.
  const first = Math.floor(low / width);
  const piles: number[] = Array(BINS + 1).fill(0);
  const placed = of.dots.map((v) => {
    const pile = Math.min(BINS, v > 0 ? Math.ceil(v / width) - 1 - first : Math.min(-1, Math.floor(v / width)) - first);
    const at = Math.max(0, pile);
    return { v, pile: at, height: piles[at]++ };
  });
  const zero = (-first / (BINS + 1)) * 100;
  return (
    <div className="dots" style={{ "--piles": BINS + 1, "--tall": Math.max(8, ...piles) } as CSSProperties} aria-hidden="true">
      <div>
        {placed.map((p, i) => (
          <i
            key={i}
            className={p.v > 0 ? "rose" : "fell"}
            title={percent(p.v, 0, true)}
            style={{ "--x": p.pile, "--y": p.height } as CSSProperties}
          />
        ))}
        {zero > 0 && <span style={{ left: `${zero}%` }} />}
      </div>
      <p>
        <span>{percent(low, 0, true)}</span>
        {zero > 15 && zero < 85 && <span style={{ position: "absolute", left: `${zero}%`, transform: "translateX(-50%)" }}>0%</span>}
        <span>{percent(high, 0, true)}</span>
      </p>
    </div>
  );
}

function Waited({ symbol, past }: { symbol: string; past: Past }) {
  const known = past.waits.filter((w) => w.stock);
  const [at, setAt] = useState(() => Math.max(0, known.findIndex((w) => w.label === "1 year")));
  const wait = known[at];
  if (!wait) return <p className="notice">{symbol} has not been listed long enough for this yet.</p>;
  const { stock, market } = wait as { stock: Spread; market: Spread | null };
  const missing = past.waits.length - known.length;
  return (
    <>
      <p className="try-answer">
        Held for {wait.label}, {symbol} made money <b className={stock.up >= 50 ? "rose" : "fell"}>{stock.up} times in 100</b>
      </p>
      <Dots of={stock} />
      <Slider label="How long you hold it" value={at} max={known.length - 1} text={wait.label} onChange={setAt} />
      <div className="try-ends" aria-hidden="true">
        <span>{known[0].label}</span>
        <span>Drag to wait longer</span>
        <span>{known.at(-1)!.label}</span>
      </div>
      <dl className="facts try-facts">
        <div>
          <dt>Very worst</dt>
          <dd>{percent(stock.worst, 0, true)}</dd>
        </div>
        <div>
          <dt>Usual</dt>
          <dd>{percent(stock.usual, stock.usual < 10 && stock.usual > -10 ? 1 : 0, true)}</dd>
        </div>
        <div>
          <dt>Very best</dt>
          <dd>{percent(stock.best, 0, true)}</dd>
        </div>
        {market && (
          <div>
            <dt>S&amp;P 500 fund made money</dt>
            <dd>{market.up} in 100</dd>
          </div>
        )}
      </dl>
      <p className="fine">
        Each dot is one in 100 of the days you could have bought since {day(past.waits_since, "month")}, with dividends.
        {past.waits_since > "2009-06" && " Those years leave out the crash of 2008, so waiting looks safer here than it is."} Long waits overlap, so they
        count the same good or bad years many times.
        {missing > 0 && ` Longer waits need more history than ${symbol} has.`}
      </p>
    </>
  );
}

const PARTS: Record<string, string> = {
  make: "Making what it sells",
  run: "Running and improving the business",
  work: "Making, selling and running it",
  rest: "Interest, taxes and other costs",
  all: "All its costs",
};

function Pennies({ symbol, currency }: { symbol: string; currency: string | null }) {
  const { data, error, reload } = useApi<Dollar>(`/company/${symbol}/dollar`);
  const [picked, setPicked] = useState<number | null>(null);
  if (error) return <Failed message={error} retry={reload} />;
  if (!data) return <div className="ghost-chart one" aria-hidden="true" />;
  if (!data.years.length) {
    return (
      <p className="notice">
        {data.why === "bank"
          ? "Banks and insurers earn from money itself, so their sales do not split up this way."
          : "Its accounts do not give the figures for this."}
      </p>
    );
  }
  const at = picked ?? data.years.length - 1;
  const { year, sales, costs, left, other } = data.years[at];
  const loss = -left;
  const extra = Math.min(100, Math.max(0, loss));
  // A loss is drawn as pennies beyond the dollar.
  const kinds = costs.flatMap((c) => Array<string>(c.cents).fill(c.name)).slice(0, 100);
  while (kinds.length < 100) kinds.push("left");
  return (
    <>
      <p className="try-answer">
        {left >= 0 ? (
          <>
            From each $1 of sales, <b className="rose">{left}¢ was left as profit</b>
          </>
        ) : (
          <>
            For each $1 of sales, it spent <b className="fell">${(1 + loss / 100).toFixed(2)}</b>
          </>
        )}
      </p>
      <div className="pennies-row">
        <div className="pennies" aria-hidden="true">
          {kinds.map((kind, i) => (
            <i key={i} className={kind} />
          ))}
          {Array.from({ length: extra }, (_, i) => (
            <i key={`x${i}`} className="over" />
          ))}
        </div>
        <ul className="plain pennies-key">
          {costs.map((c) => (
            <li key={c.name}>
              <i className={c.name} aria-hidden="true" />
              <span>{PARTS[c.name]}</span>
              <strong>{c.cents.toLocaleString("en-US")}¢</strong>
            </li>
          ))}
          <li>
            <i className={left >= 0 ? "left" : "over"} aria-hidden="true" />
            <span>{left >= 0 ? "Left as profit" : "Spent beyond its sales"}</span>
            <strong>{Math.abs(left).toLocaleString("en-US")}¢</strong>
          </li>
          {other > 0 && <li className="fine">Another {other}¢ came from outside its sales, such as interest or selling something.</li>}
        </ul>
      </div>
      {data.years.length > 1 && (
        <>
          <Slider label="Financial year" value={at} max={data.years.length - 1} text={day(year, "month")} onChange={setPicked} />
          <div className="try-ends" aria-hidden="true">
            <span>{data.years[0].year.slice(0, 4)}</span>
            <span>Drag through the years</span>
            <span>{data.years.at(-1)!.year.slice(0, 4)}</span>
          </div>
        </>
      )}
      <p className="fine">
        Year to {day(year, "month")}, with sales of {compact(sales, currency === "USD" ? "$" : "")}. From its yearly accounts, rounded to whole cents. What counts as making or running
        differs a little between companies.
      </p>
    </>
  );
}

/** Three graphs to play with. One shows at a time, so that the page stays short. */
export function TryIt({ symbol, fund, currency }: { symbol: string; fund: boolean; currency: string | null }) {
  const [tab, setTab] = useState<Tab>("invest");
  const { data, error, reload } = useApi<Past>(`/company/${symbol}/past`);
  const { dollar: _, ...two } = TABS;
  return (
    <section className="try">
      <div className="try-head">
        <h2 data-part="Try it">
          Try it <Help id="try-it" />
        </h2>
        <Segments label="Graph" options={(fund ? two : TABS) as Record<Tab, string>} value={tab} onChange={setTab} />
      </div>
      {tab === "dollar" ? (
        <Pennies symbol={symbol} currency={currency} />
      ) : error ? (
        <Failed message={error} retry={reload} />
      ) : !data ? (
        <div className="ghost-chart one" aria-hidden="true" />
      ) : tab === "invest" ? (
        <Invested symbol={symbol} past={data} />
      ) : (
        <Waited symbol={symbol} past={data} />
      )}
    </section>
  );
}
