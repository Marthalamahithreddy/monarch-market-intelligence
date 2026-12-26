import { useState, type CSSProperties } from "react";
import type { Outlook as Data } from "../lib/api";
import { money, number, percent } from "../lib/format";
import { useLast, useSettled } from "../lib/typing";
import { Failed, Loading } from "./Bits";
import { Help } from "./Help";

type Guess = NonNullable<Data["guess"]>;
type Own = { growth?: string; later?: string };
const LEANS = { bullish: "Leans bullish", neutral: "About average", bearish: "Leans bearish" } as const;
const WHY_NOT = {
  fund: "",
  loss: "There is no estimate, because it makes no steady profit to work from.",
  property: "There is no estimate. Profit is the wrong yardstick for a property company, because wear on its buildings costs no cash.",
  figures: "There is no estimate, because there are too few figures to work from.",
} as const;
const list = new Intl.ListFormat("en-US");

const place = (symbol: string) => `mmi-outlook-${symbol}`;
function kept(symbol: string): Own {
  try {
    return JSON.parse(localStorage.getItem(place(symbol)) ?? "{}");
  } catch {
    return {};
  }
}
function keep(symbol: string, own: Own) {
  try {
    if (own.growth || own.later) localStorage.setItem(place(symbol), JSON.stringify(own));
    else localStorage.removeItem(place(symbol));
  } catch {
    // Without storage the numbers last until the page is closed.
  }
}
const valid = (text: string | undefined, low: number, high: number) =>
  text?.trim() && Number(text) >= low && Number(text) <= high ? Number(text) : undefined;

/** The range of returns, with the two marks that decide the answer. */
function Range({ of: g }: { of: Guess }) {
  const from = Math.min(g.yearly.low, 0) - 1;
  const to = Math.max(g.yearly.high, g.usual_return + 3) + 1;
  const at = (v: number) => `${(100 * (v - from)) / (to - from)}%`;
  return (
    <div className="reach">
      <div className="strip" aria-hidden="true">
        <i className={`band ${g.lean}`} style={{ left: at(g.yearly.low), right: `calc(100% - ${at(g.yearly.high)})` }} />
        <i className="tick" style={{ left: at(g.safe) }} />
        <i className="tick" style={{ left: at(g.usual_return) }} />
        <i className="now" style={{ left: at(g.yearly.middle) }} />
      </div>
      <div className="reach-marks" aria-hidden="true">
        <span style={{ "--at": at(g.safe) } as CSSProperties}>Bond {percent(g.safe)}</span>
        <span style={{ "--at": at(g.usual_return) } as CSSProperties}>S&amp;P 500 {percent(g.usual_return, 0)}</span>
      </div>
    </div>
  );
}

function sources(g: Guess): string {
  const { ahead, past, past_years, usual, alike, alike_name } = g.from;
  const growth = [
    ahead != null && `analysts’ ${percent(ahead, 0)} for next year`,
    past != null && `its own ${percent(past, 0)} in a typical one of the last ${past_years} years`,
    "the 6% that is ordinary",
  ].filter((t) => t !== false);
  const later = [
    usual != null && `${number(usual, 0)} for this company`,
    alike != null && `${number(alike, 0)} in ${alike_name}`,
  ].filter((t) => t !== false);
  return `MMI’s growth of ${percent(g.ours.growth, 0)} lies between ${list.format(growth)}, never above 15%. Its ${number(g.ours.later, 0)} times profit is halfway from today’s ${number(g.now, 0)} to what is usual: ${list.format(later)}.`;
}

/** Bullish or bearish, from two numbers the reader can change. Always shown as an estimate. */
export function Outlook({ symbol }: { symbol: string }) {
  const [own, setOwn] = useState<Own>(() => kept(symbol));
  const [asked] = useSettled(own);
  const query = new URLSearchParams();
  const growth = valid(asked.growth, -30, 50);
  const later = valid(asked.later, 2, 150);
  if (growth !== undefined) query.set("growth", String(growth));
  if (later !== undefined) query.set("later", String(later));
  const { last: data, error, reload } = useLast<Data>(`/company/${symbol}/outlook${query.size ? `?${query}` : ""}`);
  if (data?.why_not === "fund") return null;

  function change(next: Own) {
    setOwn(next);
    keep(symbol, next);
  }
  const g = data?.guess;
  const up = data?.reasons.filter((r) => r.up) ?? [];
  const down = data?.reasons.filter((r) => !r.up) ?? [];
  return (
    <section>
      <h2 data-part="Outlook">
        Outlook <span className="sure not">estimate</span> <Help id="outlook" />
      </h2>
      {error ? (
        <Failed message={error} retry={reload} />
      ) : !data ? (
        <Loading>Working out an estimate from forecasts and past figures.</Loading>
      ) : (
        <>
          {g ? (
            <div className="payout outlook">
              <div>
                <p className="lean">
                  <strong className={g.lean}>{LEANS[g.lean]}</strong> <span>with {g.confidence} confidence</span>
                </p>
                <p className="guess">
                  If profit grows{" "}
                  <label>
                    <span className="hidden">Growth in profit, percent a year</span>
                    <input
                      type="number"
                      step="1"
                      min="-30"
                      max="50"
                      placeholder={String(g.ours.growth)}
                      value={own.growth ?? ""}
                      onChange={(e) => change({ ...own, growth: e.target.value })}
                    />
                  </label>
                  % a year, and in {g.years} years people pay{" "}
                  <label>
                    <span className="hidden">Price as times profit, in {g.years} years</span>
                    <input
                      type="number"
                      step="1"
                      min="2"
                      max="150"
                      placeholder={String(g.ours.later)}
                      value={own.later ?? ""}
                      onChange={(e) => change({ ...own, later: e.target.value })}
                    />
                  </label>{" "}
                  times that profit (today {number(g.now, 0)}), it would return about{" "}
                  <strong>{percent(g.yearly.middle, 0)} a year</strong>
                  {g.pays >= 0.5 && `, ${percent(g.pays)} of it from dividends`}.
                </p>
                {g.own && (
                  <p>
                    These are your numbers.{" "}
                    <button type="button" className="link" onClick={() => change({})}>
                      Use MMI’s
                    </button>
                  </p>
                )}
              </div>
              <div>
                <Range of={g} />
                <p>
                  Easily anywhere from {percent(g.yearly.low, 0)} to {percent(g.yearly.high, 0)} a year, or a price of{" "}
                  {money(g.price.low).split(".")[0]} to {money(g.price.high).split(".")[0]} in {g.years} years.
                </p>
                {g.doubts.length > 0 && <p className="fine">Confidence is low because {list.format(g.doubts)}.</p>}
              </div>
            </div>
          ) : (
            data.why_not && <p>{WHY_NOT[data.why_not]}</p>
          )}
          <div className="sides">
            {up.length > 0 && (
              <div>
                <h3>What speaks for it</h3>
                <ul className="marks up">
                  {up.map((r) => (
                    <li key={r.text}>{r.text}</li>
                  ))}
                </ul>
              </div>
            )}
            {down.length > 0 && (
              <div>
                <h3>What speaks against it</h3>
                <ul className="marks down">
                  {down.map((r) => (
                    <li key={r.text}>{r.text}</li>
                  ))}
                </ul>
              </div>
            )}
            {data.risks.length > 0 && (
              <div>
                <h3>What could go wrong</h3>
                <ul className="marks">
                  {data.risks.map((r) => (
                    <li key={r}>{r}</li>
                  ))}
                </ul>
              </div>
            )}
          </div>
          {data.trend != null && (
            <p>
              The price is {percent(Math.abs(data.trend), 0)} {data.trend >= 0 ? "above" : "below"} its 200-day average. That does not
              count here: over 15 years, shares with rising and falling prices did equally well a year later.
            </p>
          )}
          {g && (
            <details className="how">
              <summary>How this is worked out</summary>
              <p className="fine">
                {sources(g)} Bullish means more than the {percent(g.usual_return, 0)} a year that the S&amp;P 500 has usually returned.
                Bearish means less than a 10-year US government bond pays, {percent(g.safe)}. The range is growth 5 points lower or
                higher, and a price of profit a fifth lower or higher. Confidence is never high, because nobody can know. Forecasts
                come from Yahoo Finance.
              </p>
            </details>
          )}
        </>
      )}
    </section>
  );
}
