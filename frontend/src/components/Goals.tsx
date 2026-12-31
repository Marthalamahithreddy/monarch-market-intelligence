import { useMemo, useState } from "react";
import { type Goal, type Goals as Data, request, useApi } from "../lib/api";
import { day, monthName, number, span } from "../lib/format";
import { Form } from "./Accounts";
import { Failed, Loading } from "./Bits";
import { divided, FEW, parts, Standing, starts, whole } from "./GoalCheck";
import { Help } from "./Help";
import { Lasting } from "./Lasting";
import { LineChart, type Series } from "./LineChart";
import { dollars } from "./Owned";
import { added, MONTHS, Sums, sumWords } from "./Sums";

const YEARS = 40;

function Fields({ data, of }: { data: Data; of?: Goal }) {
  const [counts, setCounts] = useState(of?.counts ?? (data.sources[0].value ? "all" : "typed"));
  const source = data.sources.find((s) => s.counts === counts);
  const now = new Date();
  const [year, month] = of ? of.until.split("-") : [String(now.getFullYear() + 5), String(now.getMonth() + 1).padStart(2, "0")];
  const { stocks, bonds } = of?.counts === counts ? { stocks: of.stocks, bonds: of.bonds || undefined } : parts(source);
  return (
    <>
      <label>
        What for
        <input name="name" required maxLength={60} defaultValue={of?.name} placeholder="A house" autoComplete="off" />
      </label>
      <label>
        Amount in today's money, $
        <input name="amount" type="number" required min="1" step="any" defaultValue={of && Math.round(of.amount)} />
      </label>
      <label>
        By the month of
        <select name="month" defaultValue={month}>
          {MONTHS.map((m, i) => (
            <option key={m} value={String(i + 1).padStart(2, "0")}>
              {m}
            </option>
          ))}
        </select>
      </label>
      <label>
        Year
        <input name="year" type="number" required min={now.getFullYear()} max={now.getFullYear() + YEARS} defaultValue={year} />
      </label>
      <label>
        You add each month, $
        <input name="monthly" type="number" min="0" step="any" placeholder="0" defaultValue={(of && Math.round(of.monthly * 100) / 100) || undefined} />
      </label>
      <label>
        It rises each year by, %
        <input name="rise" type="number" min="0" max="20" step="any" placeholder="0" defaultValue={of?.rise || undefined} />
      </label>
      <label>
        What counts towards it
        <select name="counts" value={counts} onChange={(e) => setCounts(e.target.value)}>
          {data.sources.map((s) => (
            <option key={s.counts} value={s.counts}>
              {s.name}
              {s.value != null && `: ${whole(s.value)}`}
            </option>
          ))}
          <option value="typed">An amount I type</option>
        </select>
      </label>
      {counts === "typed" && (
        <label>
          You have now, $
          <input name="saved" type="number" min="0" step="any" placeholder="0" defaultValue={of?.saved || undefined} />
        </label>
      )}
      <label>
        Of it in stocks, %
        <input key={counts} name="stocks" type="number" required min="0" max="100" step="any" defaultValue={stocks} />
      </label>
      <label>
        Of it in bonds, %
        <input key={counts} name="bonds" type="number" min="0" max="100" step="any" placeholder="0" defaultValue={bonds} />
      </label>
      <label>
        Fund fees a year, %
        <input name="fee" type="number" min="0" max="5" step="any" placeholder="0" defaultValue={of?.fee || undefined} />
      </label>
      <label>
        Tax on the gain at the end, %
        <input name="tax" type="number" min="0" max="60" step="any" placeholder="0" defaultValue={of?.tax || undefined} />
      </label>
      <Sums of={of?.sums} />
    </>
  );
}

const body = (f: Record<string, string>) =>
  JSON.stringify({
    name: f.name,
    amount: Number(f.amount),
    until: `${f.year}-${f.month}`,
    monthly: Number(f.monthly) || 0,
    stocks: Number(f.stocks),
    bonds: Number(f.bonds) || 0,
    counts: f.counts,
    saved: Number(f.saved) || 0,
    fee: Number(f.fee) || 0,
    tax: Number(f.tax) || 0,
    rise: Number(f.rise) || 0,
    sums: JSON.parse(f.sums),
  });

function Ways({ goal, safe }: { goal: Goal; safe: number }) {
  const r = goal.result!;
  const rising = goal.rise > 0 ? `, rising by ${goal.rise}% a year,` : "";
  if (r.reached >= safe) {
    return (
      <p className="prose">
        {r.monthly < goal.monthly
          ? `${r.monthly ? `Adding ${dollars(r.monthly)} a month${rising}` : "Adding nothing more"} would have been enough from ${safe}% of the starts.`
          : `That is at least ${safe}% of the starts.`}
      </p>
    );
  }
  return (
    <>
      <p className="prose">To get there from {safe}% of the starts, one of these would have done it:</p>
      <ul className="marks">
        <li>
          Add <strong>{dollars(r.monthly)}</strong> a month{goal.monthly > 0 ? rising : rising.slice(0, -1)}{goal.monthly > 0 && ` instead of ${dollars(goal.monthly)}`}.
        </li>
        <li>
          {r.later ? (
            <>
              Wait until <strong>{monthName(r.later)}</strong>.
            </>
          ) : (
            `Waiting alone does not do it within ${YEARS} years.`
          )}
        </li>
        {r.count_on >= 1 && (
          <li>
            Aim for <strong>{whole(r.count_on)}</strong>.
          </li>
        )}
      </ul>
    </>
  );
}

function Outcome({ goal, data }: { goal: Goal; data: Data }) {
  const r = goal.result!;
  const series = useMemo<Series[]>(() => {
    const line = (key: "poor" | "middle" | "good") => r.curve.map((p) => ({ date: `${p.month}-01`, value: p[key] }));
    return [
      { name: "Goal", color: "--edge", points: r.curve.map((p) => ({ date: `${p.month}-01`, value: goal.amount })) },
      { name: "Good start", color: "--second", points: line("good") },
      { name: "Middle", color: "--main-line", points: line("middle") },
      { name: "Poor start", color: "--second", points: line("poor") },
    ];
  }, [r, goal.amount]);
  const facts: [string, number][] = [
    ["Worst start of all", r.worst],
    ["Poor: 1 in 10 did worse", r.poor],
    ["Middle", r.middle],
    ["Good: 1 in 10 did better", r.good],
    ["You put in", r.put_in],
  ];
  const out = added(goal.sums, true);
  if (out) facts.push(["One-time sums taken out", out]);
  return (
    <>
      <p className="prose">
        <Standing goal={goal} short />
      </p>
      <p className="prose">
        MMI took what you have, {whole(goal.have!)}
        {goal.monthly > 0 && `, and ${dollars(goal.monthly)} a month`}
        {goal.monthly > 0 && goal.rise > 0 && `, rising by ${goal.rise}% each ${MONTHS[Number(goal.began!.slice(5, 7)) - 1]}`}, with {divided(goal)}, through the {goal.months === 1 ? "month" : goal.months === 12 ? "year" : span(goal.months)} after each of{" "}
        {number(r.starts, 0)} months since {monthName(data.first)}.
        {sumWords(goal.sums)}
        {r.short > 0 && ` From ${starts(r.short)}, there was not enough for that when it was due, so those do not count as getting there.`}
        {goal.fee > 0 && ` Fund fees took ${goal.fee}% a year.`}
        {goal.tax > 0 && ` At the end, ${goal.tax}% of the gain went to tax.`}
        {Math.round(goal.amount) > Math.round(goal.set) &&
          ` Prices have risen since ${day(goal.began!)}, so the ${whole(goal.set)} you typed in then is ${whole(goal.amount)} now.`}
      </p>
      <dl className="facts year-facts">
        {facts.map(([name, value]) => (
          <div key={name}>
            <dt>{name}</dt>
            <dd>{whole(value)}</dd>
          </div>
        ))}
      </dl>
      <LineChart label={goal.name} series={series} format={whole} height={260} />
      <Ways goal={goal} safe={data.safe} />
      {r.separate < FEW && (
        <p className="notice">
          The past holds only {r.separate} separate {r.separate === 1 ? "stretch" : "stretches"} this long. Take this as a rough guide.
        </p>
      )}
    </>
  );
}

function One({ goal, data, done }: { goal: Goal; data: Data; done: () => void }) {
  const [changing, setChanging] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  return (
    <section>
      <h2>
        {goal.name}: {whole(goal.amount)} by {monthName(goal.until)}
      </h2>
      {goal.have == null ? (
        <p>A price is missing, so what you have cannot be added up right now.</p>
      ) : goal.result ? (
        <Outcome goal={goal} data={data} />
      ) : (
        <p className="prose">
          <Standing goal={goal} /> Change the date to go on.
        </p>
      )}
      {changing && (
        <Form
          send={async (f) => {
            await request(`/portfolio/goals/${goal.id}`, { method: "PUT", body: body(f) });
            setChanging(false);
            done();
          }}
        >
          <Fields data={data} of={goal} />
          <button className="primary">Save</button>
          <button type="button" onClick={() => setChanging(false)}>
            Cancel
          </button>
        </Form>
      )}
      {!changing && (
        <p className="actions goal-actions">
          <button type="button" onClick={() => setChanging(true)}>
            Change
          </button>
          <button
            type="button"
            onClick={async () => {
              if (!confirm(`Delete the goal "${goal.name}"? Your trades and accounts stay as they are.`)) return;
              try {
                await request(`/portfolio/goals/${goal.id}`, { method: "DELETE" });
                done();
              } catch (e) {
                setProblem((e as Error).message);
              }
            }}
          >
            Delete
          </button>
        </p>
      )}
      {problem && <Failed message={problem} />}
    </section>
  );
}

/** What someone is saving for, and how the same plan would have ended from every month since 1926. */
export function Goals() {
  const { data: fresh, error, reload } = useApi<Data>("/portfolio/goals");
  const [last, setLast] = useState<Data>();
  if (fresh && fresh !== last) setLast(fresh); // the goals stay up while a change is worked out
  const data = fresh ?? last;
  return (
    <>
      <section>
        <h2>
          Your goals <span className="sure not">estimate</span> <Help id="goals" />
        </h2>
        <p className="prose">
          Type what you are saving for. MMI takes your plan through the real markets and prices of the past, and shows how it would have
          ended. The past is not a promise.
        </p>
        <p className="prose">
          Living from your savings, or soon? See <a href="#lasting">whether your money lasts</a>.
        </p>
        {error && <Failed message={error} retry={reload} />}
        {!data && !error && <Loading>Living through the past.</Loading>}
        {data?.twice && <p className="notice">More than one goal counts the same money, so together they look better than they are.</p>}
      </section>
      {data?.goals.map((g) => <One key={g.id} goal={g} data={data} done={reload} />)}
      {data && (
        <section>
          <h2>{data.goals.length ? "Add another goal" : "Add a goal"}</h2>
          <Form
            send={async (f) => {
              await request("/portfolio/goals", { method: "POST", body: body(f) });
              reload();
            }}
          >
            <Fields key={data.goals.length} data={data} />
            <button className="primary">Add goal</button>
          </Form>
          <p className="fine">
            Bonds earn what ten-year US government bonds did, and what is neither stocks nor bonds what short US Treasury bills paid. Gold and
            crypto count as stocks. All results are in today's money, and so are one-time sums. The dollars you add each month stay the same, unless you let them rise. Fund fees
            and tax count only if you type them in. The figures run from {monthName(data.first)} to {monthName(data.last)}, for the US, which did better than most
            countries.
          </p>
        </section>
      )}
      {data && <Lasting sources={data.sources} />}
    </>
  );
}
