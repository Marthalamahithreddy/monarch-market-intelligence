import type { Normal, Profile } from "../lib/api";
import { money, number, percent } from "../lib/format";
import { Help } from "./Help";
import { Popover } from "./Popover";

const place = (n: number) => {
  const last = n % 100 > 10 && n % 100 < 14 ? 0 : n % 10;
  return `${n}${["th", "st", "nd", "rd"][last] ?? "th"}`;
};

/** Company value in proportion: "3rd largest in the S&P 500". */
export function Rank({ of }: { of?: Normal }) {
  if (!of?.rank) return null;
  return <>{of.rank === 1 ? "Largest" : `${place(of.rank)} largest`} in the S&amp;P 500</>;
}

/** Whether today's move is anything special. */
export function UsualMove({ of }: { of?: Normal }) {
  if (!of?.day) return null;
  const usual = percent(of.day.typical, 1);
  return <small className="usual">{of.day.big ? `A big move: ${usual} is usual` : `${usual} a day is usual`}</small>;
}

const WORDS = { high: "High", low: "Low", usual: "Usual" } as const;
const CHANGES = {
  high: "A high figure often means investors expect profit to grow. It can also mean the price has run ahead.",
  low: "A low figure often means investors expect less growth, or worry about something. It can also be a bargain.",
  usual: "Investors are paying about what they usually have for each dollar of profit.",
} as const;

/** A strip from the lowest to the highest figure here, with the usual range as a band and a dot for now. */
function Strip({ low, high, now, similar }: { low: number; high: number; now: number; similar?: number }) {
  const all = [low, high, now, ...(similar ? [similar] : [])];
  const [from, to] = [Math.min(...all), Math.max(...all)];
  const pad = (to - from) * 0.08 || 1;
  const at = (v: number) => `${((v - from + pad) / (to - from + 2 * pad)) * 100}%`;
  return (
    <div className="strip" aria-hidden="true">
      <i className="band" style={{ left: at(low), right: `calc(100% - ${at(high)})` }} />
      {similar && <i className="tick" style={{ left: at(similar) }} />}
      <i className="now" style={{ left: at(now) }} />
    </div>
  );
}

/** "Is that normal?" for the price to earnings figure: next to the company's own past, and to similar companies. */
export function UsualPrice({ of, profile }: { of?: Normal; profile: Profile }) {
  if (!of) return null;
  const { symbol, name, pe } = profile;
  if (!pe) return of.loss ? <span>Made a loss this past year</span> : null;
  const { past, similar } = of;
  if (!past && !similar) return null;
  return (
    <Popover
      className="link"
      name="Is this price to earnings normal?"
      label={past ? `${WORDS[past.place]} for ${symbol}` : "Is that normal?"}
    >
      {() => (
        <div className="normal">
          <h3>
            {past
              ? `${number(pe, 1)} is ${past.place === "usual" ? "about usual" : past.place} for ${name}`
              : `${number(pe, 1)}, next to similar companies`}
          </h3>
          <p>You pay {money(pe)} for each $1 of yearly profit.</p>
          {past && <Strip low={past.low} high={past.high} now={pe} similar={similar?.typical} />}
          <dl>
            {past && (
              <div>
                <dt>
                  <i className="band" /> Usual for {symbol}, past {past.years} years
                </dt>
                <dd>
                  {number(past.low, 0)} to {number(past.high, 0)}
                </dd>
              </div>
            )}
            {similar && (
              <div>
                <dt>
                  {past && <i className="tick" />} Typical of {similar.count} others in {similar.name}
                </dt>
                <dd>{number(similar.typical, 0)}</dd>
              </div>
            )}
          </dl>
          {past && <p>{CHANGES[past.place]}</p>}
          <p className="fine">
            {past
              ? `Usual is the middle half of weekly figures${past.gaps ? ", leaving out times it made a loss" : ""}. `
              : "Its own past is left out, because its filings and Yahoo Finance count its profit differently. "}
            Similar companies are from the S&amp;P 500.
          </p>
        </div>
      )}
    </Popover>
  );
}

const wait = (days: number) => {
  if (days < 14) return `${Math.round(days)} days`;
  if (days < 75) return `${Math.round(days / 7)} weeks`;
  if (days < 700) return `${Math.round(days / 30.44)} months`;
  return `${number(days / 365.25, 1)} years`;
};

/** How far below its high the price is, and what followed the last times it was that far down. */
export function Dip({ of, over }: { of?: Pick<Normal, "dip"> | null; over: string }) {
  if (!of?.dip) return null;
  const { below, times, days } = of.dip;
  return (
    <p className="dip">
      It is {percent(-below, 0)} below its highest close {over}.{" "}
      {times === 0 || days == null
        ? "It had not been this far down in that time, so there is nothing to compare it with."
        : `It had been this far down ${times === 1 ? "once" : `${times} times`} before, and ${times === 1 ? "took" : "typically took"} ${wait(days)} to reach a new high. That does not mean it will again.`}{" "}
      <Help id="dip" />
    </p>
  );
}
