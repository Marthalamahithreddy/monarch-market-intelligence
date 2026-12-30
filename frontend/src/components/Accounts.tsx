import { type FormEvent, type ReactNode, useState } from "react";
import { Link } from "react-router-dom";
import { type Account, type Portfolio, request } from "../lib/api";
import { called, isShare, OTHERS } from "../lib/assets";
import { day } from "../lib/format";
import { Failed } from "./Bits";
import { Help } from "./Help";
import { count, dollars, Gain } from "./Owned";
import { PickTicker } from "./PickTicker";

export const TODAY = () => new Date().toLocaleDateString("en-CA");
const people = (accounts: Account[]) => [...new Set(accounts.map((a) => a.owner).filter(Boolean))].sort();

/** Which accounts the page shows. Nothing to choose with only one. */
export function ShowAccounts({ accounts, scope, onChange }: { accounts: Account[]; scope: string; onChange: (scope: string) => void }) {
  if (accounts.length < 2) return null;
  const names = people(accounts);
  return (
    <label className="showing">
      Show
      <select value={scope} onChange={(e) => onChange(e.target.value)}>
        <option value="all">Everything together</option>
        {names.length > 0 && (
          <optgroup label="One person">
            {names.map((n) => (
              <option key={n} value={`person:${n}`}>
                {n}
              </option>
            ))}
          </optgroup>
        )}
        <optgroup label="One account">
          {accounts.map((a) => (
            <option key={a.id} value={a.id}>
              {a.owner ? `${a.name} (${a.owner})` : a.name}
            </option>
          ))}
        </optgroup>
      </select>
    </label>
  );
}

/** Where new trades go: the account on screen, or else the one chosen last. */
export type Into = { accounts: Account[]; into: number; setInto: (id: number) => void };

/** For a form that adds something to one account. */
export function PickAccount({
  accounts,
  value,
  onChange,
  label = "Account",
}: {
  accounts: Account[];
  value: number;
  onChange: (id: number) => void;
  label?: string;
}) {
  return (
    <label>
      {label}
      <select value={value} onChange={(e) => onChange(Number(e.target.value))}>
        {accounts.map((a) => (
          <option key={a.id} value={a.id}>
            {a.owner ? `${a.name} (${a.owner})` : a.name}
          </option>
        ))}
      </select>
    </label>
  );
}

/** Each account in a line. They add up to the figures above. */
export function Parts({ data, link }: { data: Portfolio; link: (scope: string) => string }) {
  if (!data.parts.length) return null;
  const things = data.parts.some((p) => p.own > 0);
  return (
    <section>
      <h2>
        By account <Help id="accounts" />
      </h2>
      <div className="scroll" tabIndex={0} role="region" aria-label="By account">
        <table className="ledger narrow">
          <thead>
            <tr>
              <th scope="col">Account</th>
              <th scope="col">{things ? "Investments" : "Value"}</th>
              <th scope="col">Last day</th>
              <th scope="col">{data.inflation ? "Gain after inflation" : "Total gain"}</th>
              {things && <th scope="col">Cash and other</th>}
            </tr>
          </thead>
          <tbody>
            {data.parts.map((p) => {
              const a = data.accounts.find((x) => x.id === p.id)!;
              return (
                <tr key={p.id}>
                  <th scope="row">
                    <Link to={link(String(p.id))}>
                      <strong>{a.name}</strong>
                      {a.owner && <small>{a.owner}</small>}
                    </Link>
                  </th>
                  <td>{p.value == null ? "-" : dollars(p.value)}</td>
                  <td>{p.day_change == null ? "-" : <Gain value={p.day_change} />}</td>
                  <td>{p.gain == null ? "-" : <Gain value={p.gain} />}</td>
                  {things && <td>{dollars(p.own)}</td>}
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </section>
  );
}

export function Form({ send, children }: { send: (f: Record<string, string>) => Promise<unknown>; children: ReactNode }) {
  const [problem, setProblem] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget;
    setBusy(true);
    try {
      await send(Object.fromEntries(new FormData(form)) as Record<string, string>);
      setProblem(null);
      form.reset();
    } catch (error) {
      setProblem((error as Error).message);
    }
    setBusy(false);
  }
  return (
    <form className="filters trade-form" onSubmit={submit}>
      <fieldset disabled={busy}>{children}</fieldset>
      {problem && <Failed message={problem} />}
    </form>
  );
}

function Details({ of, names }: { of?: Account; names: string[] }) {
  return (
    <>
      <label>
        Name
        <input name="name" required maxLength={40} defaultValue={of?.name} placeholder="Schwab" autoComplete="off" />
      </label>
      <label>
        Whose, if not yours
        <input name="owner" maxLength={40} defaultValue={of?.owner} placeholder="Mum" list="people" autoComplete="off" />
      </label>
      <datalist id="people">
        {names.map((n) => (
          <option key={n} value={n} />
        ))}
      </datalist>
      <label className="tick">
        <input name="retirement" type="checkbox" defaultChecked={of?.retirement} />
        Retirement account, such as an IRA
      </label>
    </>
  );
}

const body = (f: Record<string, string>) => JSON.stringify({ name: f.name, owner: f.owner, retirement: f.retirement === "on" });

/** Add, rename and remove accounts, and move shares between them. */
export function ManageAccounts({ data, done, gone }: { data: Portfolio; done: () => void; gone: (id: number) => void }) {
  const { accounts, moves } = data;
  const [editing, setEditing] = useState<number | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const names = people(accounts);
  const of = [...new Set(data.trades.map((t) => t.symbol))].sort();
  const name = (id: number) => accounts.find((a) => a.id === id)?.name ?? "a deleted account";
  async function remove(path: string, then = done) {
    try {
      await request(path, { method: "DELETE" });
      setProblem(null);
      then();
    } catch (e) {
      setProblem((e as Error).message);
    }
  }
  return (
    <section>
      <h2>
        Accounts <Help id="accounts" />
      </h2>
      <ul className="accounts">
        {accounts.map((a) =>
          editing === a.id ? (
            <li key={a.id}>
              <Form
                send={async (f) => {
                  await request(`/accounts/${a.id}`, { method: "PUT", body: body(f) });
                  setEditing(null);
                  done();
                }}
              >
                <Details of={a} names={names} />
                <button className="primary">Save</button>
                <button type="button" onClick={() => setEditing(null)}>
                  Cancel
                </button>
              </Form>
            </li>
          ) : (
            <li key={a.id}>
              <span>
                <strong>{a.name}</strong>
                {a.owner && <>, {a.owner}</>}
                {a.retirement && <span className="fine"> Retirement</span>}
              </span>
              <span>
                <button type="button" className="link quiet" aria-label={`Change ${a.name}`} onClick={() => setEditing(a.id)}>
                  Change
                </button>{" "}
                {accounts.length > 1 && (
                  <button
                    type="button"
                    className="link quiet"
                    aria-label={`Delete ${a.name}`}
                    onClick={() => remove(`/accounts/${a.id}`, () => gone(a.id))}
                  >
                    Delete
                  </button>
                )}
              </span>
            </li>
          ),
        )}
      </ul>
      {problem && <Failed message={problem} />}
      <details>
        <summary>Add an account</summary>
        <Form
          send={async (f) => {
            await request("/accounts", { method: "POST", body: body(f) });
            done();
          }}
        >
          <Details names={names} />
          <button className="primary">Add account</button>
        </Form>
      </details>
      {accounts.length > 1 && of.length > 0 && (
        <>
          <details>
            <summary>Move shares to another account</summary>
            <p className="fine">
              For shares that a broker transferred. It is not a sale: they keep their purchase date, cost and dividends, and the oldest go
              first.
            </p>
            <Form
              send={async (f) => {
                const move = { ...f, symbol: f.symbol.trim(), shares: Number(f.shares), source: Number(f.source), target: Number(f.target) };
                await request("/portfolio/moves", { method: "POST", body: JSON.stringify(move) });
                done();
              }}
            >
              <What of={of} />
              <label>
                Shares
                <input name="shares" type="number" required min="0" step="any" />
              </label>
              <label>
                Date
                <input name="day" type="date" required max={TODAY()} />
              </label>
              <FromTo accounts={accounts} />
              <button className="primary">Move shares</button>
            </Form>
          </details>
          <details>
            <summary>Correct trades in the wrong account</summary>
            <p className="fine">Puts every trade in one stock into the account where it belongs.</p>
            <Form
              send={async (f) => {
                const fix = { symbol: f.symbol.trim(), source: Number(f.source), target: Number(f.target) };
                await request("/portfolio/correct", { method: "POST", body: JSON.stringify(fix) });
                done();
              }}
            >
              <What of={of} />
              <FromTo accounts={accounts} />
              <button className="primary">Correct trades</button>
            </Form>
          </details>
        </>
      )}
      {moves.length > 0 && (
        <details>
          <summary>
            {moves.length} {moves.length === 1 ? "move" : "moves"} between accounts
          </summary>
          <ul className="accounts">
            {moves.map((m) => (
              <li key={m.id}>
                <span>
                  {day(m.day)}: {count(m.shares)} <strong>{called(m.symbol)}</strong> from {name(m.source)} to {name(m.target)}
                </span>
                <button
                  type="button"
                  className="link quiet"
                  aria-label={`Undo the ${called(m.symbol)} move of ${day(m.day)}`}
                  onClick={() => remove(`/portfolio/moves/${m.id}`)}
                >
                  Undo
                </button>
              </li>
            ))}
          </ul>
        </details>
      )}
    </section>
  );
}

/** One of the things that have trades. */
function What({ of }: { of: string[] }) {
  return (
    <label>
      What
      <select name="symbol">
        {of.map((s) => (
          <option key={s} value={s}>
            {called(s)}
          </option>
        ))}
      </select>
    </label>
  );
}

/** A stock or fund by its ticker, or Bitcoin, Ether or gold by its name. */
/** A stock or fund by name or ticker, or one of the things that have a price and no ticker. */
export function Ticker({ value, onChange }: { value: string; onChange: (symbol: string) => void }) {
  const what = isShare(value) ? "" : value;
  return (
    <>
      <label>
        What
        <select value={what} onChange={(e) => onChange(e.target.value)}>
          <option value="">Stock or fund</option>
          {Object.entries(OTHERS).map(([symbol, o]) => (
            <option key={symbol} value={symbol}>
              {o.name}
            </option>
          ))}
        </select>
      </label>
      {!what && <PickTicker value={value} onChange={onChange} />}
    </>
  );
}

function FromTo({ accounts }: { accounts: Account[] }) {
  return (
    <>
      {(["source", "target"] as const).map((end, i) => (
        <label key={end}>
          {i ? "To" : "From"}
          <select name={end} defaultValue={accounts[i].id}>
            {accounts.map((a) => (
              <option key={a.id} value={a.id}>
                {a.owner ? `${a.name} (${a.owner})` : a.name}
              </option>
            ))}
          </select>
        </label>
      ))}
    </>
  );
}
