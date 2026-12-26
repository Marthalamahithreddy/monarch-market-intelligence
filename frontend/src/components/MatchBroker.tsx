import { type ReactNode, useState } from "react";
import { Link } from "react-router-dom";
import { type Account, type Cause, type Matched, request, useApi } from "../lib/api";
import { called, unit } from "../lib/assets";
import { Form, PickAccount, TODAY } from "./Accounts";
import { Failed, Loading } from "./Bits";
import { Help } from "./Help";
import { count } from "./Owned";
import { Reinvest } from "./Regular";

type Has = { symbol: string; shares: number | null };

/** Write down the trade that the check found missing. */
function Missing({ symbol, side, shares, account, done }: { symbol: string; side: "buy" | "sell"; shares: number; account: number; done: () => void }) {
  const [open, setOpen] = useState(false);
  const what = side === "buy" ? "purchase" : "sale";
  if (!open) {
    return (
      <button type="button" onClick={() => setOpen(true)}>
        Write down the {what}
      </button>
    );
  }
  return (
    <Form
      send={async (f) => {
        const trade = { symbol, side, account, day: f.day, shares: Number(f.shares), price: Number(f.price), fee: Number(f.fee || 0) };
        await request("/portfolio/trades", { method: "POST", body: JSON.stringify(trade) });
        done();
      }}
    >
      <label>
        {unit(symbol)}
        <input name="shares" type="number" required min="0" step="any" defaultValue={Number(shares.toFixed(8))} />
      </label>
      <label>
        Date
        <input name="day" type="date" required max={TODAY()} />
      </label>
      <label>
        Price, $
        <input name="price" type="number" required min="0" step="any" />
      </label>
      <label>
        Fee, $
        <input name="fee" type="number" min="0" step="any" placeholder="0" />
      </label>
      <button className="primary">Save the {what}</button>
    </Form>
  );
}

/** One press to put a cause right, where MMI can. */
function Fix({ of, why, account, overview, done }: { of: Matched; why: Cause; account: number; overview: string; done: () => void }): ReactNode {
  const [problem, setProblem] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const press = (name: string, path: string, options: RequestInit) => (
    <>
      <button
        type="button"
        disabled={busy}
        onClick={async () => {
          setBusy(true);
          try {
            await request(path, options);
            done();
          } catch (e) {
            setProblem((e as Error).message);
            setBusy(false);
          }
        }}
      >
        {name}
      </button>
      {problem && <Failed message={problem} />}
    </>
  );
  switch (why.kind) {
    case "split":
      return press(why.trades!.length === 1 ? "Correct this trade" : "Correct these trades", "/portfolio/match/split", {
        method: "POST",
        body: JSON.stringify({ trades: why.trades }),
      });
    case "twice":
      return press("Delete one of them", `/portfolio/trades/${why.trades![0]}`, { method: "DELETE" });
    case "reinvested":
      return <Reinvest symbol={of.symbol} account={account} since={why.since!} fit={why.shares} done={done} />;
    case "purchase":
    case "sale":
      return <Missing symbol={of.symbol} side={why.kind === "sale" ? "sell" : "buy"} shares={Math.abs(of.shown - of.ours!)} account={account} done={done} />;
    case "spin-off":
    case "due":
      return <Link to={overview}>Answer on the Overview</Link>;
    default:
      return null;
  }
}

function result(m: Matched): string {
  if (m.state === "same") return "Matches";
  if (m.state === "close") return "Nearly the same";
  if (m.ours == null) return "Not compared";
  return `Your broker has ${count(Math.abs(m.shown - m.ours))} ${m.state === "more" ? "more" : "fewer"}`;
}

function Check({ account, overview, done, close }: { account: number; overview: string; done: () => void; close: () => void }) {
  const { data, error, reload } = useApi<Has[]>(`/portfolio/match?account=${account}`);
  const [typed, setTyped] = useState<Record<string, string>>({});
  const [extra, setExtra] = useState<string[]>([]); // what only the broker shows
  const [found, setFound] = useState<Matched[] | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  if (error) return <Failed message={error} retry={reload} />;
  if (!data) return <Loading>Counting your shares.</Loading>;
  const rows: Has[] = [...data, ...extra.filter((s) => !data.some((h) => h.symbol === s)).map((symbol) => ({ symbol, shares: 0 }))];
  // A stock that was put right can be gone from MMI's list, but its line should stay.
  for (const m of found ?? []) if (!rows.some((r) => r.symbol === m.symbol)) rows.push({ symbol: m.symbol, shares: m.ours });
  const filled = rows.filter((r) => typed[r.symbol]);

  async function check() {
    setBusy(true);
    try {
      const shown = filled.map((r) => ({ symbol: r.symbol, shares: typed[r.symbol] }));
      setFound(await request<Matched[]>("/portfolio/match", { method: "POST", body: JSON.stringify({ account, shown }) }));
      setProblem(null);
    } catch (e) {
      setProblem((e as Error).message);
    }
    setBusy(false);
  }
  const fixed = () => {
    reload();
    done();
    check();
  };
  const good = found?.filter((m) => m.state === "same" || m.state === "close").length ?? 0;
  return (
    <>
      {/* Beside the list and not around it, because a line can hold a form of its own. */}
      <form
        id="match"
        onSubmit={(e) => {
          e.preventDefault();
          check();
        }}
      />
      <ul className="match">
        {rows.map((r) => {
          const m = found?.find((x) => x.symbol === r.symbol);
          const fits = m?.why.some((w) => w.fits);
          return (
            <li key={r.symbol}>
              <strong>{called(r.symbol)}</strong>
              <span className="fine">{r.shares == null ? "MMI could not count it" : `MMI has ${count(r.shares)}`}</span>
              <label>
                <span className="fine">Broker shows</span>
                <input
                  form="match"
                  inputMode="decimal"
                  autoComplete="off"
                  pattern="[0-9,]*\.?[0-9]*"
                  title="A number, such as 12.345"
                  aria-label={`${unit(r.symbol)} of ${called(r.symbol)} at your broker`}
                  value={typed[r.symbol] ?? ""}
                  onChange={(e) => {
                    setTyped({ ...typed, [r.symbol]: e.target.value.replace(/[,\s]/g, "") });
                    setFound(found && found.filter((x) => x.symbol !== r.symbol));
                  }}
                />
              </label>
              {m && <p className={m.state === "same" || m.state === "close" ? "matches" : "differs"}>{result(m)}</p>}
              {m?.state === "close" && <p className="fine why">MMI estimates what your reinvested dividends cost, so a little can be left over.</p>}
              {m && m.why.length > 0 && (
                <div className="why">
                  {fits && m.why.length > 1 && <p>More than one thing would explain this:</p>}
                  {m.why.map((w) => (
                    <div key={w.kind + w.say}>
                      <p className="prose">{w.say}</p>
                      <Fix of={m} why={w} account={account} overview={overview} done={fixed} />
                    </div>
                  ))}
                </div>
              )}
            </li>
          );
        })}
      </ul>
      <Form
        send={async (f) => {
          const symbol = f.symbol.trim().toUpperCase().replace(".", "-");
          if (rows.some((r) => r.symbol === symbol)) throw new Error(`${symbol} is in the list already.`);
          setExtra([...extra, symbol]);
        }}
      >
        <label>
          Not in the list?
          <input name="symbol" required placeholder="Ticker" pattern="[A-Za-z][A-Za-z0-9.\-]{0,9}" autoComplete="off" spellCheck={false} />
        </label>
        <button>Add it to the list</button>
      </Form>
      <p className="actions">
        <button form="match" className="primary" disabled={busy || !filled.length}>
          Compare
        </button>
        <button type="button" onClick={close}>
          Close
        </button>
      </p>
      {busy && <Loading>Comparing, and looking for the reasons.</Loading>}
      {found && found.length > 0 && !busy && (
        <p className="notice" role="status">
          <strong>{good === found.length ? (good === 1 ? "It matches." : `All ${good} match.`) : `${good} of ${found.length} match.`}</strong>{" "}
          {found.length < rows.length && `${rows.length - found.length} not compared, because you typed no number.`}
        </p>
      )}
      {problem && <Failed message={problem} />}
    </>
  );
}

/** The user types what their broker shows, and MMI says what differs and the likely reason. */
export function MatchBroker({ accounts, into, setInto, overview, done }: {
  accounts: Account[];
  into: number;
  setInto: (id: number) => void;
  overview: (account: number) => string;
  done: () => void;
}) {
  const [open, setOpen] = useState(false);
  return (
    <section>
      <h2>
        Does this match your broker? <Help id="match" />
      </h2>
      <p className="prose">Type how many shares your broker shows. MMI names what differs and the likely reason. Nothing is sent to your broker.</p>
      {open ? (
        <>
          {accounts.length > 1 && (
            <div className="filters">
              <PickAccount accounts={accounts} value={into} onChange={setInto} />
            </div>
          )}
          <Check key={into} account={into} overview={overview(into)} done={done} close={() => setOpen(false)} />
        </>
      ) : (
        <p className="actions">
          <button type="button" onClick={() => setOpen(true)}>
            Compare with my broker
          </button>
        </p>
      )}
    </section>
  );
}
