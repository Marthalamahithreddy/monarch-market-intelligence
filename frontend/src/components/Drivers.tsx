import { isThing } from "../lib/assets";
import { type BigWeeks, type Driver, type Drivers as Data, useApi } from "../lib/api";
import { number, percent } from "../lib/format";
import { Failed, Loading } from "./Bits";
import { Help } from "./Help";

const NAMES: Record<Driver, { title: string; it: string; are: string }> = {
  oil: { title: "Oil", it: "oil", are: "is" },
  rates: { title: "Interest rates", it: "interest rates", are: "are" },
  dollar: { title: "The US dollar", it: "the dollar", are: "is" },
};
const amount = (name: Driver, v: number, plus = false) =>
  name === "rates" ? `${plus && v > 0 ? "+" : ""}${number(v)} points` : percent(v, v % 1 ? 1 : 0, plus);
const list = (names: string[]) => names.join(", ").replace(/, ([^,]*)$/, " or $1");

/** How often the stock went the usual way. The tick marks half, which is what chance alone would give. */
function Weeks({ of, up, when }: { of: BigWeeks; up: boolean; when: string }) {
  return (
    <li>
      <span>{when}</span>
      <span className={up ? "tally up" : "tally down"} aria-hidden="true">
        <i style={{ width: `${(100 * of.usual) / of.weeks}%` }} />
      </span>
      <span>
        it {up ? "rose" : "fell"} in <strong>{of.usual}</strong> of {of.weeks} weeks, typically {percent(of.typical, 1, true)}
      </span>
    </li>
  );
}

/** Links with oil, interest rates and the dollar. It says so when there are none. */
export function Drivers({ symbol }: { symbol: string }) {
  const { data, error, reload } = useApi<Data>(`/company/${symbol}/drivers`);
  if (data && !data.years) return null; // too young, or the market itself
  const all = Object.keys(NAMES) as Driver[];
  const clear = data ? all.filter((n) => data.links[n]) : [];
  const none = all.filter((n) => !clear.includes(n)).map((n) => NAMES[n].it);
  const market = data?.market;
  return (
    <section>
      <h2 data-part="What moves it">{isThing(symbol) ? "What moves its price" : "What moves this stock"} <Help id="drivers" /></h2>
      {error ? (
        <Failed message={error} retry={reload} />
      ) : !data ? (
        <Loading>Comparing its weekly moves over the years.</Loading>
      ) : (
        <>
          <div className="drivers">
            {market?.sure && (
              <div>
                <h3>The whole market</h3>
                <p>For every 1% the S&amp;P 500 moves, it usually moves about {percent(market.times)}.</p>
                <ul>
                  <Weeks of={market.bad} up={false} when={`When the S&P 500 fell ${market.fall}% or more in a week`} />
                </ul>
              </div>
            )}
            {clear.map((n) => {
              const one = data.links[n]!;
              const { title, are } = NAMES[n];
              return (
                <div key={n}>
                  <h3>{title}</h3>
                  <p>
                    Usually {one.with ? "rises" : "falls"} when {NAMES[n].it} {are} up. {one.reason}
                  </p>
                  <ul>
                    <Weeks of={one.rose} up={one.with} when={`When ${NAMES[n].it} rose ${amount(n, one.big)} or more in a week`} />
                    <Weeks of={one.fell} up={!one.with} when={`When ${NAMES[n].it} fell ${amount(n, one.big)} or more in a week`} />
                  </ul>
                  <p className="fine">
                    Over the past month, {NAMES[n].it} {Math.abs(one.month) < 0.005 ? "did not move" : `moved ${amount(n, one.month, true)}`}.
                  </p>
                </div>
              );
            })}
          </div>
          {none.length > 0 && <p>No clear link with {list(none)}.</p>}
          <p className="fine">
            From weekly moves over {data.years} years. For {list(all.map((n) => NAMES[n].it)).replace(" or ", " and ")}, the
            market’s own move is taken out first. A link in the past can fade, and does not prove a cause.
          </p>
        </>
      )}
    </section>
  );
}
