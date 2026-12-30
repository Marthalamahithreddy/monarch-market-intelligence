import { type ReactNode, useState } from "react";
import { type Account, type Every, type Found, type Regular, request, type Trade } from "../lib/api";
import { called, isShare } from "../lib/assets";
import { day, money } from "../lib/format";
import { type Into, PickAccount, Ticker, TODAY } from "./Accounts";
import { Failed, Loading } from "./Bits";
import { Help } from "./Help";
import { Group } from "./ImportFile";
import { cents, dollars } from "./Owned";

const EVERY: Record<Exclude<Every, "dividend">, string> = { week: "week", fortnight: "two weeks", month: "month" };
const purchases = (n: number) => `${n} ${n === 1 ? "purchase" : "purchases"}`;
const spent = (rows: Found[]) => rows.reduce((sum, t) => sum + t.shares * t.price, 0);

type Plan = {
  symbol: string;
  amount: number;
  every: Every;
  since: string;
  until: string | null;
  account: number;
  /** For dividends: how many shares they add up to at the broker */
  fit?: number | null;
};
type Looked = { plan: Plan; trades: Found[]; problems: string[]; chosen: Set<number> };

/** Looks up what a plan bought, shows it, and saves what the user leaves ticked. */
function usePlan(done: () => void) {
  const [looked, setLooked] = useState<Looked | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [added, setAdded] = useState<string | null>(null);

  async function run(doing: string, work: () => Promise<void>) {
    setBusy(doing);
    setProblem(null);
    try {
      await work();
    } catch (e) {
      setProblem((e as Error).message);
    }
    setBusy(null);
  }
  const forget = () => {
    setLooked(null);
    setAdded(null);
  };
  const look = (plan: Plan) =>
    run("Looking up the prices.", async () => {
      const found = await request<Pick<Looked, "trades" | "problems">>("/portfolio/regular/look", { method: "POST", body: JSON.stringify(plan) });
      setLooked({ ...found, plan, chosen: new Set(found.trades.filter((t) => t.add).map((t) => t.line)) });
    });
  const save = ({ plan, trades, chosen }: Looked) =>
    run("Saving the purchases.", async () => {
      const days = trades.filter((t) => chosen.has(t.line)).map((t) => t.day);
      await request("/portfolio/regular", { method: "POST", body: JSON.stringify({ ...plan, days }) });
      const waits = plan.every === "dividend" ? `MMI asks you after the next dividend of ${called(plan.symbol)}.` : `MMI asks you when the first purchase of ${called(plan.symbol)} is due.`;
      setAdded(days.length ? `${purchases(days.length)} of ${called(plan.symbol)} added.` : waits);
      setLooked(null);
      done();
    });
  const outcome: ReactNode = (
    <>
      {busy && <Loading>{busy}</Loading>}
      {looked && (
        <Review
          looked={looked}
          busy={busy != null}
          choose={(lines, add) => {
            const chosen = new Set(looked.chosen);
            for (const line of lines) add ? chosen.add(line) : chosen.delete(line);
            setLooked({ ...looked, chosen });
          }}
          cancel={() => setLooked(null)}
          save={() => save(looked)}
        />
      )}
      {added && (
        <p className="notice" role="status">
          {added}
        </p>
      )}
      {problem && <Failed message={problem} />}
    </>
  );
  return { busy: busy != null, looked: looked != null, look, forget, outcome };
}

/** One line for the same amount again and again, which becomes a list of purchases to look through. */
export function AddRegular({ done, accounts, into, setInto }: { done: () => void } & Into) {
  const [what, setWhat] = useState(""); // the ticker
  const [round, setRound] = useState(0); // a new one empties the form
  const plan = usePlan(() => {
    setWhat("");
    setRound((n) => n + 1);
    done();
  });
  return (
    <details>
      <summary>Add regular purchases</summary>
      <p className="prose">
        For the same amount every week or month. Type it once, and MMI fills in each purchase at that day's closing price. <Help id="regular" />
      </p>
      <form
        key={round}
        className="filters trade-form"
        onChange={plan.forget}
        onSubmit={(e) => {
          e.preventDefault();
          const f = Object.fromEntries(new FormData(e.currentTarget)) as Record<string, string>;
          plan.look({
            symbol: what.trim(),
            amount: Number(f.amount),
            every: f.every as Every,
            since: f.since,
            until: f.until || null,
            account: into,
          });
        }}
      >
        <fieldset disabled={plan.busy}>
          <Ticker
            value={what}
            onChange={(symbol) => {
              setWhat(symbol);
              plan.forget();
            }}
          />
          <label>
            Amount each time, $
            <input name="amount" type="number" required min="1" step="any" placeholder="200" />
          </label>
          <label>
            Every
            <select name="every" defaultValue="month">
              {Object.entries(EVERY).map(([k, name]) => (
                <option key={k} value={k}>
                  {name}
                </option>
              ))}
            </select>
          </label>
          <label>
            First purchase
            <input name="since" type="date" required max={TODAY()} />
          </label>
          <label>
            Last, if you stopped
            <input name="until" type="date" max={TODAY()} />
          </label>
          {accounts.length > 1 && <PickAccount accounts={accounts} value={into} onChange={setInto} />}
          <button className="primary">Show the purchases</button>
        </fieldset>
      </form>
      {plan.outcome}
    </details>
  );
}

/** Shares a broker bought with the dividends, for one stock at a time. */
export function AddReinvested({ done, accounts, into, setInto, trades }: { done: () => void; trades: Trade[] } & Into) {
  const [chosen, setChosen] = useState("");
  const plan = usePlan(done);
  const bought = trades.filter((t) => t.side === "buy" && isShare(t.symbol));
  const symbols = [...new Set(bought.map((t) => t.symbol))].sort();
  if (!symbols.length) return null;
  const symbol = symbols.includes(chosen) ? chosen : symbols[0];
  const first = bought.filter((t) => t.symbol === symbol).reduce((d, t) => (t.day < d ? t.day : d), TODAY());
  return (
    <details>
      <summary>Add reinvested dividends</summary>
      <p className="prose">
        For a broker that buys more shares with each dividend. MMI works out what each payment bought. <Help id="reinvested" />
      </p>
      <form
        className="filters trade-form"
        onChange={plan.forget}
        onSubmit={(e) => {
          e.preventDefault();
          const f = Object.fromEntries(new FormData(e.currentTarget)) as Record<string, string>;
          plan.look({ symbol, amount: 0, every: "dividend", since: f.since, until: f.until || null, account: into });
        }}
      >
        <fieldset disabled={plan.busy}>
          <label>
            Stock or fund
            <select value={symbol} onChange={(e) => setChosen(e.target.value)}>
              {symbols.map((s) => (
                <option key={s}>{s}</option>
              ))}
            </select>
          </label>
          <label>
            Reinvested since
            <input key={symbol} name="since" type="date" required max={TODAY()} defaultValue={first} />
          </label>
          <label>
            Until, if you stopped
            <input name="until" type="date" max={TODAY()} />
          </label>
          {accounts.length > 1 && <PickAccount accounts={accounts} value={into} onChange={setInto} />}
          <button className="primary">Show the dividends</button>
        </fieldset>
      </form>
      {plan.outcome}
    </details>
  );
}

/** The same for one stock whose dividends would explain what the broker shows. */
export function Reinvest({ done, ...of }: { symbol: string; account: number; since: string; fit?: number | null; done: () => void }) {
  const plan = usePlan(done);
  return (
    <>
      {!plan.looked && (
        <button type="button" disabled={plan.busy} onClick={() => plan.look({ ...of, amount: 0, every: "dividend", until: null })}>
          Show the dividends
        </button>
      )}
      {plan.outcome}
    </>
  );
}

function Review({
  looked: { plan, trades, problems, chosen },
  busy,
  choose,
  save,
  cancel,
}: {
  looked: Looked;
  busy: boolean;
  choose: (lines: number[], add: boolean) => void;
  save: () => void;
  cancel: () => void;
}) {
  const fresh = trades.filter((t) => t.kind === "new");
  const had = trades.filter((t) => t.kind !== "new");
  const ticked = trades.filter((t) => chosen.has(t.line));
  const goesOn = !plan.until;
  const reinvests = plan.every === "dividend";
  return (
    <div className="preview">
      <p role="status">
        <strong>
          {trades.length
            ? `${purchases(ticked.length)} of ${called(plan.symbol)}, ${dollars(spent(ticked))} in all.`
            : reinvests
              ? "There is no dividend to add."
              : "No purchase is due yet."}
        </strong>{" "}
        {trades.length > 0 &&
          (plan.fit
            ? "Prices are set so that the shares add up to what your broker shows. "
            : reinvests
              ? "The days are estimates, so your broker's prices can differ a little. "
              : "Your broker's prices can differ a little. ")}
        {goesOn && `MMI remembers this and asks you ${reinvests ? "after each dividend" : "when the next one is due"}. It never adds one by itself.`}
      </p>
      {problems.map((p) => (
        <p key={p}>{p}</p>
      ))}
      {fresh.length > 0 && <Group name="Purchases to add" rows={fresh} chosen={chosen} choose={choose} />}
      {had.length > 0 && (
        <details>
          <summary>You already have {purchases(had.length)} like these</summary>
          <Group name="Already saved" rows={had} chosen={chosen} choose={choose} />
        </details>
      )}
      <p className="actions">
        <button type="button" className="primary" disabled={busy || (!ticked.length && !goesOn)} onClick={save}>
          {ticked.length ? `Add ${purchases(ticked.length)}` : "Remember this"}
        </button>
        <button type="button" disabled={busy} onClick={cancel}>
          Cancel
        </button>
      </p>
    </div>
  );
}

type Plans = { plans: Regular[]; accounts: Account[]; done: () => void };

const line = (p: Regular, accounts: Account[]) => {
  const where = accounts.length > 1 ? ` in ${accounts.find((a) => a.id === p.account)?.name ?? "a deleted account"}` : "";
  if (p.every === "dividend") return `Dividends of ${called(p.symbol)}, reinvested${where}`;
  return `${Number.isInteger(p.amount) ? dollars(p.amount) : cents(p.amount)} of ${called(p.symbol)} every ${EVERY[p.every]}${where}`;
};

/** On the Overview: purchases that a plan should have made since the last answer. */
export function DuePurchases({ plans, accounts, done }: Plans) {
  const [problem, setProblem] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const due = plans.filter((p) => p.due.length);
  if (!due.length) return null;
  async function answer(p: Regular, bought: boolean) {
    setBusy(true);
    try {
      await request(`/portfolio/regular/${p.id}`, { method: "PUT", body: JSON.stringify({ until: p.due[p.due.length - 1].day, bought }) });
      setProblem(null);
      done();
    } catch (e) {
      setProblem((e as Error).message);
    }
    setBusy(false);
  }
  return (
    <section>
      <h2>
        Did you make these purchases? <Help id="regular" />
      </h2>
      <ul className="spin-offs">
        {due.map((p) => (
          <li key={p.id}>
            <p className="prose">
              <strong>{line(p, accounts)}.</strong>{" "}
              {p.due.length === 1
                ? `One is not in your trades yet: ${day(p.due[0].day)} at ${money(p.due[0].price)}.`
                : `${p.due.length} are not in your trades yet, from ${day(p.due[0].day)} to ${day(p.due[p.due.length - 1].day)}.`}
            </p>
            <p className="actions">
              <button type="button" className="primary" disabled={busy} onClick={() => answer(p, true)}>
                Add {purchases(p.due.length)}
              </button>
              <button type="button" disabled={busy} onClick={() => answer(p, false)}>
                No, leave {p.due.length === 1 ? "it" : "them"} out
              </button>
            </p>
          </li>
        ))}
      </ul>
      {problem && <Failed message={problem} />}
    </section>
  );
}

/** Under Trades: the plans that MMI remembers. */
export function RegularPlans({ plans, accounts, done }: Plans) {
  const [problem, setProblem] = useState<string | null>(null);
  if (!plans.length) return null;
  return (
    <div className="regular">
      <h3>Regular purchases</h3>
      <ul className="accounts">
        {plans.map((p) => (
          <li key={p.id}>
            <span>
              {line(p, accounts)}. <span className="fine">{p.next ? `Next on ${day(p.next)}` : "Asked after each one"}</span>
            </span>
            <button
              type="button"
              className="link quiet"
              aria-label={`Stop asking about ${line(p, accounts)}`}
              onClick={async () => {
                try {
                  await request(`/portfolio/regular/${p.id}`, { method: "DELETE" });
                  setProblem(null);
                  done();
                } catch (e) {
                  setProblem((e as Error).message);
                }
              }}
            >
              Stop asking
            </button>
          </li>
        ))}
      </ul>
      {problem && <Failed message={problem} />}
    </div>
  );
}
