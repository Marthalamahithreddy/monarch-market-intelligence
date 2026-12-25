import { type Group, type Large, type Portfolio } from "../lib/api";
import { percent } from "../lib/format";
import { Help } from "./Help";
import { dollars } from "./Owned";

export const GROUPS: Record<Group, string> = {
  stock: "Stocks",
  fund: "Funds",
  cash: "Cash",
  crypto: "Crypto",
  gold: "Gold",
  bond: "Bonds",
  property: "Property",
  other: "Other",
  unknown: "Stocks or funds",
};

/** The falls are measured from Yahoo's daily closes. */
export function warning({ group, name, weight }: Large) {
  const part = percent(weight, 0);
  if (group === "stock") return `${name} is ${part} of your money. Trouble at one company would hurt everything you have.`;
  if (group === "gold") return `Gold is ${part} of your money. It fell by 44% between 2011 and 2015.`;
  return `Crypto is ${part} of your money. Bitcoin has twice lost more than three quarters of its value, down to its lows of 2018 and 2022.`;
}

/** Everything the user has, by kind, and what is a large part of it. */
export function Whole({ data }: { data: Portfolio }) {
  const { split, large, together, own } = data;
  const several = split.length > 1;
  if (together == null || (!several && !large.length)) return null;
  const most = split[0].weight;
  return (
    <section>
      <h2>
        Everything together{own.length > 0 && `: ${dollars(together)}`} <Help id="whole" />
      </h2>
      {large.length > 0 && (
        <>
          <ul className="marks worth">
            {large.map((x) => (
              <li key={x.name ?? x.group}>{warning(x)}</li>
            ))}
          </ul>
          {split.some((s) => s.group === "property") && <p className="fine">Property is left out of these percentages.</p>}
        </>
      )}
      {several && (
        <ul className="shares split">
          {split.map((s) => (
            <li key={s.group}>
              <span>{GROUPS[s.group]}</span>
              <i style={{ width: `${(100 * s.weight) / most}%` }} />
              <span>
                {dollars(s.value)} <small>{s.weight < 1 ? "<1%" : percent(s.weight, 0)}</small>
              </span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
