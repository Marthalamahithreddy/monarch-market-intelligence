import { Link } from "react-router-dom";
import { type CheckedGoal, useApi } from "../lib/api";
import { day, monthName, percent } from "../lib/format";
import { DOTS, isHidden } from "../lib/hide";
import { dollars } from "./Owned";

/** Cents say nothing about a sum years from now. */
export const whole = (value: number) => isHidden() ? `$${DOTS}` : `$${Math.round(value).toLocaleString("en-US")}`;

/** As in "60% in stocks and 30% in bonds". */
export const divided = ({ stocks, bonds }: { stocks: number; bonds: number }) =>
  `${percent(stocks, 0)} in stocks${bonds > 0 ? ` and ${percent(bonds, 0)} in bonds` : ""}`;
/** What to fill in for a source, in whole percents that never pass 100 together. */
export function parts(source?: { stocks: number | null; bonds: number | null }) {
  if (source?.stocks == null) return { stocks: undefined, bonds: undefined };
  const stocks = Math.round(source.stocks);
  return { stocks, bonds: Math.min(100 - stocks, Math.round(source.bonds ?? 0)) || undefined };
}

export const FEW = 5; // separate stretches of the past, under which the result is only a rough guide
const STANDING = { ahead: "Ahead", even: "On track", behind: "Behind", there: "You have enough now", over: "Its month has come" };
const CLOSE = 0.02; // of what was expected. A payment made early or late should not count as a difference either

export const starts = (reached: number) =>
  reached >= 99.95 ? "every past start" : reached === 0 ? "no past start" : `${reached < 1 ? "under 1%" : percent(Math.min(reached, 99), 0)} of past starts`;

/** What there is, next to what the plan expected by now. */
function Expected({ goal }: { goal: CheckedGoal }) {
  const { have, expected, monthly } = goal;
  const old = goal.counts === "typed" && Date.now() - Date.parse(goal.noted) > 45 * 24 * 3600 * 1000;
  const off = expected == null ? 0 : have! - expected;
  const same = Math.abs(off) <= Math.max(CLOSE * (expected ?? 0), monthly);
  const when = goal.counts === "typed" ? `on ${day(goal.noted)}` : "by now";
  return (
    <>
      {expected != null &&
        (same
          ? `You have ${whole(have!)}, about what your plan expected ${when}. `
          : `You have ${whole(have!)}, which is ${whole(Math.abs(off))} ${off > 0 ? "more" : "less"} than your plan expected ${when}. `)}
      {goal.missed && "The month of a one-time sum has come since you typed in what you have, so update it for a fair check. "}
      {old && !goal.missed && `${expected == null ? `You typed in what you have on ${day(goal.noted)}` : "That figure is old"}, so update it for a fair check. `}
    </>
  );
}

/** Ahead, on track or behind, and why. `short` leaves out what the Goals page says elsewhere. */
export function Standing({ goal, short }: { goal: CheckedGoal; short?: boolean }) {
  const r = goal.result;
  if (goal.standing == null) return <>A price is missing, so it cannot be checked right now.</>;
  return (
    <>
      <strong>{STANDING[goal.standing]}.</strong>{" "}
      {goal.standing === "there" || goal.standing === "over"
        ? `You have ${whole(goal.have!)} of ${whole(goal.amount)}.`
        : r && (
            <>
              From here, {starts(r.reached)} got there. <Expected goal={goal} />
              {!short && goal.standing === "behind" && `Adding ${dollars(r.monthly)} a month${goal.monthly > 0 ? ` instead of ${dollars(goal.monthly)}` : ""}${goal.rise > 0 ? `, rising by ${goal.rise}% a year,` : ""} would make it 80%.`}
            </>
          )}
    </>
  );
}

/** A line for each goal, on other pages. Nothing is shown without one. */
export function GoalCheck() {
  const { data, error } = useApi<CheckedGoal[]>("/portfolio/goals/check");
  if (error) return <p className="fine">Your goals could not be checked right now.</p>;
  if (!data?.length) return null;
  return (
    <section>
      <div className="chart-head">
        <h2>
          Your goals <span className="sure not">estimate</span>
        </h2>
        <Link to="/portfolio?view=goals">See more</Link>
      </div>
      <dl className="goal-check">
        {data.map((g) => (
          <div key={g.id}>
            <dt>
              {g.name}: {whole(g.amount)} by {monthName(g.until)}
            </dt>
            <dd>
              <Standing goal={g} />
            </dd>
          </div>
        ))}
      </dl>
    </section>
  );
}
