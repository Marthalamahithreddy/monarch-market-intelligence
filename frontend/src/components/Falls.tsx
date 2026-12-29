import { useMemo, useState } from "react";
import { type Falls as Data, type Holding, useApi } from "../lib/api";
import { day, percent } from "../lib/format";
import { Failed, Loading } from "./Bits";
import { LineChart, type Series } from "./LineChart";
import { dollars } from "./Owned";
import { Segments } from "./Segments";
import { called } from "../lib/assets";
import { Help } from "./Help";

type Year = keyof NonNullable<Data>["falls"];
const NAMES: Record<Year, string> = { "2000": "2000", "2008": "2008", "2020": "2020", "2022": "2022" };
const STORY: Record<Year, string> = {
  "2000": "Prices of internet companies had run far ahead of their profits. They fell for two and a half years.",
  "2020": "Covid closed the economy. Prices fell faster than ever before, and came back quickly.",
  "2022": "Interest rates rose fast to fight inflation. Prices slid for most of the year.",
  "2008": "Banks failed after a housing bubble. It was the worst fall since the 1930s.",
};
const FULL: Record<Year, string> = { "2000": "The 2000 crash", "2020": "The 2020 crash", "2022": "The 2022 slide", "2008": "The 2008 crisis" };
const SHOWN = 6;
const span = (months: number) =>
  months < 24 ? `${months} ${months === 1 ? "month" : "months"}` : `${(months / 12).toFixed(1).replace(".0", "")} years`;

const LISTED = new Intl.ListFormat("en", { type: "conjunction" });

/** "Meta and Reddit follow technology stocks. Bitcoin follows the S&P 500." */
function follows(holdings: NonNullable<Data>["falls"][Year]["holdings"]): string {
  const groups = new Map<string, string[]>();
  for (const h of holdings) if (h.stand_in) groups.set(h.stand_in, [...(groups.get(h.stand_in) ?? []), called(h.symbol)]);
  return [...groups].map(([what, who]) => `${LISTED.format(who)} ${who.length === 1 ? "follows" : "follow"} ${what}.`).join(" ");
}

/** Today's shares taken through a past market fall. */
export function Falls({ holdings, scope }: { holdings: Holding[]; scope: string }) {
  const key = holdings.map((h) => `${h.symbol} ${h.shares}`).join();
  const { data, error, reload } = useApi<Data>(holdings.length ? `/portfolio/falls?in=${encodeURIComponent(scope)}&of=${encodeURIComponent(key)}` : null);
  const [year, setYear] = useState<Year>("2020");
  const now = data?.falls[year];
  const series = useMemo<Series[]>(
    () => [
      { name: "S&P 500", color: "--second", points: (now?.points ?? []).map((p) => ({ date: p.date, value: p.market })) },
      { name: "Your shares", color: "--main-line", points: (now?.points ?? []).map((p) => ({ date: p.date, value: p.value })) },
    ],
    [now],
  );
  if (!holdings.length) return null;
  const top = now?.holdings.filter((h) => h.lost > 0).slice(0, SHOWN) ?? [];
  const guessed = now?.holdings.filter((h) => h.stand_in).length ?? 0;
  const most = top[0]?.lost ?? 1;
  return (
    <section>
      <div className="chart-head">
        <h2>What if it falls? <span className="sure not">estimate</span> <Help id="falls" /></h2>
        <Segments label="Which fall" options={NAMES} names={FULL} value={year} onChange={setYear} />
      </div>
      {error ? (
        <Failed message={error} retry={reload} />
      ) : !data || !now ? (
        <Loading>Taking your shares through past falls.</Loading>
      ) : (
        <>
          <p className="prose">
            In {FULL[year].replace("The", "the")}, the shares you own today would have lost{" "}
            <strong>
              {percent(-now.low.pct, 0)}, or {dollars(now.lost)}
            </strong>
            .{" "}
            {now.months == null
              ? "They would still not be back where they started."
              : `They would have been back where they started ${span(now.months)} after the fall began.`}{" "}
            The S&amp;P 500 lost {percent(-now.market.pct, 0)}
            {now.market.months != null && ` and took ${span(now.market.months)}`}.
          </p>
          <div className="payout">
            <LineChart label="Value, starting from what you have today" series={series} format={dollars} height={230} />
            <div>
              <h3>What would have lost the most</h3>
              <ul className="shares losses">
                {top.map((h) => (
                  <li key={h.symbol}>
                    <span>
                      {called(h.symbol)}
                      {h.stand_in && <span className="fine"> estimate</span>}
                    </span>
                    <i style={{ width: `${(100 * h.lost) / most}%` }} />
                    <span>
                      {dollars(h.lost)} <span className="fine">{percent(h.pct, 0)}</span>
                    </span>
                  </li>
                ))}
              </ul>
            </div>
          </div>
          <p className="fine">
            {STORY[year]} From {day(now.from)} to the lowest day, {day(now.low.day)}, with dividends.{" "}
            {guessed > 0 &&
              `${percent(now.estimated, 0)} of the money is an estimate, because not everything you own was listed yet. ${follows(now.holdings)} ${guessed === 1 ? "It" : "Each"} moves by as much as it usually does with what it follows. `}
            The next fall will be different.
          </p>
        </>
      )}
    </section>
  );
}
