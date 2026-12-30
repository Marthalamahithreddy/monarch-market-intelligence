import { useState } from "react";
import { SITE, type Dividends as Data, type Profile, useApi } from "../lib/api";
import { compact, day, money, number, percent, sign } from "../lib/format";
import { Help } from "./Help";

const TIMES: Record<number, string> = { 1: "once a year", 2: "twice a year", 4: "every three months", 12: "every month" };
const OF = {
  spare: "spare cash",
  profit: "profit",
  operating: "the cash its business brought in",
} as const;
type Pays = NonNullable<Data["pays"]>;

const MOST = 4; // cuts told one by one
const W = 640;
const H = 150;
const BOTTOM = 20;

/** What one share was paid each year. Extra payments sit on top in a lighter shade. */
function Years({ years, stopped }: { years: Pays["years"]; stopped: boolean }) {
  const [hover, setHover] = useState<number | null>(null);
  const top = Math.max(...years.map((y) => y.regular + y.extra)) || 1;
  const step = W / years.length;
  const bar = Math.min(step - Math.min(6, step * 0.3), 40);
  const every = years.length > 11 ? Math.ceil(years.length / 9) : 1; // years that fit side by side under the bars
  const size = (v: number) => (v / top) * (H - BOTTOM - 6);
  const shown = hover ?? years.length - 1;
  const now = years[shown];
  return (
    <figure className="bars payments" onPointerLeave={() => setHover(null)}>
      <figcaption>
        <strong>Paid per share</strong>
        <span>
          {now.regular || now.extra ? money(now.regular + now.extra) : "Nothing"}
          {now.extra > 0 && `, ${money(now.extra)} of it extra`}{" "}
          <time>
            {now.year}
            {!SITE && shown === years.length - 1 && !stopped && " so far"}
          </time>
        </span>
      </figcaption>
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Dividends per share by year">
        {years.map((y, i) => {
          const x = i * step + (step - bar) / 2;
          const regular = size(y.regular);
          const extra = size(y.extra);
          // A year at either end of a long row starts or ends with its bar, or it would be cut off.
          const side = every === 1 ? 0 : i === years.length - 1 ? 1 : x + bar / 2 < 20 ? -1 : 0;
          return (
            <g key={y.year} onPointerEnter={() => setHover(i)}>
              <title>{`${y.year}: ${money(y.regular + y.extra)}`}</title>
              <rect x={i * step} y={0} width={step} height={H} fill="transparent" />
              {extra > 0 && <rect className="extra" x={x} y={H - BOTTOM - regular - extra} width={bar} height={Math.max(0, extra - 2)} rx={Math.min(3, bar / 2)} />}
              {regular > 0 && (
                <rect className={i === shown ? "bar" : "bar rest"} x={x} y={H - BOTTOM - regular} width={bar} height={regular} rx={Math.min(3, bar / 2)} />
              )}
              {(years.length - 1 - i) % every === 0 && (
                <text x={x + (1 + side) * (bar / 2)} y={H - 4} textAnchor={side < 0 ? "start" : side > 0 ? "end" : "middle"}>
                  {y.year}
                </text>
              )}
            </g>
          );
        })}
        <line x1={0} x2={W} y1={H - BOTTOM} y2={H - BOTTOM} />
      </svg>
    </figure>
  );
}

/** The things worth knowing about a payer, most important first. */
function points(name: string, pays: Pays, data: Data): string[] {
  const out: string[] = [];
  const { cover } = data;
  if (cover && (cover.share == null || cover.share > 100)) {
    const span = cover.years === 1 ? "In its last financial year" : `Over its last ${cover.years} financial years`;
    out.push(
      cover.share == null
        ? cover.kind === "profit"
          ? `${span} it made a loss, so dividends came out of its savings or borrowing.`
          : `${span} it had no cash to spare after running and investing in its business, so dividends were paid with other money.`
        : `${span} it paid out ${compact(cover.paid, sign(cover.currency))}, more than the ${compact(cover.of, sign(cover.currency))} of ${OF[cover.kind]} it had.`,
    );
  }
  const cuts = [...pays.cuts].reverse();
  for (const c of cuts.slice(0, MOST)) {
    out.push(
      `Cut in ${day(c.day, "month")}, from ${money(c.before)} to ${money(c.after)} a year${c.spun ? ", around the time it split off part of its business" : ""}.`,
    );
  }
  if (cuts.length > MOST) out.push(`It also cut its dividend ${cuts.length - MOST === 1 ? "once" : `${cuts.length - MOST} times`} before that, first in ${day(cuts.at(-1)!.day, "month")}.`);
  if (pays.paused) out.push(`Paid nothing between ${day(pays.paused.after, "month")} and ${day(pays.paused.until, "month")}.`);
  if (pays.last12_extra > 0 && !pays.stopped) {
    out.push(`Paid an extra ${money(pays.last12_extra)} a share in the past year. The figures above leave it out, because it may not come again.`);
  }
  if (!pays.steady && !pays.stopped) out.push(`${name}'s payments change from one to the next, so the next one can be higher or lower.`);
  if (data.next) out.push(`To get the next payment, you have to own the shares before ${day(data.next)}.`);
  return out;
}

/** Whether the company pays its owners, whether it has cut that, and whether it can afford it. */
export function Dividends({ symbol, profile }: { symbol: string; profile: Pick<Profile, "name"> }) {
  const { data } = useApi<Data>(`/company/${symbol}/dividends`);
  const pays = data?.pays;
  if (!data || !pays) return null;
  const { cover } = data;
  const thousand = (pays.yield ?? 0) * 10;
  const notes = points(profile.name, pays, data);
  const often = TIMES[pays.times];
  return (
    <section>
      <h2 data-part="Dividends">Dividends <Help id="dividends" /></h2>
      <div className="payout">
        <div>
          <p className="prose">
            {pays.stopped ? (
              <>
                {profile.name} pays no dividend now. The last one was {money(pays.last.amount)} a share in{" "}
                {day(pays.last.day, "month")}.
              </>
            ) : SITE ? (
              <>
                It paid <strong>{money(pays.last12)}</strong> a share in its financial year to {day(pays.last.day, "month")}.
              </>
            ) : (
              <>
                $1,000 of shares pays about <strong>{thousand < 10 ? money(thousand) : `$${number(thousand, 0)}`} a year</strong>
                {often && `, ${often}`}.
              </>
            )}
          </p>
          {!pays.stopped && (
            <dl className="facts">
              {!SITE && (
                <div>
                  <dt>Share of the price, a year</dt>
                  <dd>{percent(pays.yield, 2)}</dd>
                </div>
              )}
              {pays.raised > 1 && (
                <div>
                  <dt>Raised every year for</dt>
                  <dd>
                    {pays.raised} years{pays.raised_more && " or more"}
                  </dd>
                </div>
              )}
              {cover?.share != null && (
                <div>
                  <dt>Takes up</dt>
                  <dd>
                    {percent(cover.share, 0)} of {OF[cover.kind]}
                  </dd>
                </div>
              )}
            </dl>
          )}
          {notes.length > 0 && (
            <ul className="marks">
              {notes.map((n) => (
                <li key={n}>{n}</li>
              ))}
            </ul>
          )}
        </div>
        <Years years={pays.years} stopped={pays.stopped} />
      </div>
      <p className="fine">
        Before tax.{" "}
        {cover && (
          <>
            {cover.kind === "spare" && "Spare cash is what is left after running and investing in the business. "}
            What it takes up covers the {cover.years === 1 ? "year" : `${cover.years} years`} to {day(cover.period_end, "month")}
            {cover.url ? (
              <>
                , from its{" "}
                <a href={cover.url} target="_blank" rel="noreferrer">
                  SEC filing
                </a>
              </>
            ) : null}
            .{" "}
          </>
        )}
        {SITE
          ? "Payments are each financial year's total, from SEC filings."
          : "Payments are from Yahoo Finance, adjusted for later stock splits."}
      </p>
    </section>
  );
}
