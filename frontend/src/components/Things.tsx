import { useState } from "react";
import { Link } from "react-router-dom";
import { type OwnKind, type Portfolio, request, type Thing } from "../lib/api";
import { day } from "../lib/format";
import { Form, type Into, PickAccount, TODAY } from "./Accounts";
import { Failed } from "./Bits";
import { Help } from "./Help";
import { dollars } from "./Owned";

const KINDS: Record<OwnKind, string> = { cash: "Cash", bond: "Bond", property: "Property", crypto: "Other crypto", other: "Other" };
const STALE = 90; // days after which a figure is worth another look
const isStale = (t: Thing) => Date.now() - Date.parse(t.day) > STALE * 24 * 3600 * 1000;

/** What the user typed in, beside what has a price. */
export function Things({ data, edit }: { data: Portfolio; edit: string }) {
  const { own, accounts } = data;
  if (!own.length) return null;
  return (
    <section>
      <div className="chart-head">
        <h2>
          Cash and other things <Help id="other-things" />
        </h2>
        <Link to={edit}>Update</Link>
      </div>
      <div className="scroll" tabIndex={0} role="region" aria-label="Cash and other things">
        <table className="ledger narrow">
          <thead>
            <tr>
              <th scope="col">What</th>
              <th scope="col">Value</th>
              <th scope="col">Your own figure from</th>
              {accounts.length > 1 && <th scope="col">Account</th>}
            </tr>
          </thead>
          <tbody>
            {own.map((t) => (
              <tr key={t.id}>
                <th scope="row">
                  <strong>{t.name}</strong>
                  {t.name !== KINDS[t.kind] && <small>{KINDS[t.kind]}</small>}
                </th>
                <td>{dollars(t.value)}</td>
                <td>
                  {day(t.day)}
                  {isStale(t) && <strong className="error"> old</strong>}
                </td>
                {accounts.length > 1 && <td>{accounts.find((a) => a.id === t.account)?.name}</td>}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="fine">They are not part of the gain, the chart or the comparison with a fund.</p>
    </section>
  );
}

function Fields({ of }: { of?: Thing }) {
  const [kind, setKind] = useState<OwnKind>(of?.kind ?? "cash");
  return (
    <>
      <label>
        What
        <select name="kind" value={kind} onChange={(e) => setKind(e.target.value as OwnKind)}>
          {Object.entries(KINDS).map(([k, name]) => (
            <option key={k} value={k}>
              {name}
            </option>
          ))}
        </select>
      </label>
      <label>
        {kind === "cash" ? "Name, if you like" : "Name"}
        <input name="name" maxLength={60} required={kind !== "cash"} defaultValue={of?.name} autoComplete="off" />
      </label>
      <label>
        Worth now, $
        <input name="value" type="number" required min="0" step="any" defaultValue={of?.value} />
      </label>
      <label>
        On
        <input name="day" type="date" required max={TODAY()} defaultValue={TODAY()} />
      </label>
    </>
  );
}

/** Add, update and delete them. */
export function EditThings({ data, accounts, into, setInto, done }: { data: Portfolio; done: () => void } & Into) {
  const [editing, setEditing] = useState<number | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const body = (f: Record<string, string>, account: number) =>
    JSON.stringify({ kind: f.kind, name: f.name, value: Number(f.value), day: f.day, account });
  return (
    <section>
      <h2>
        Cash and other things <Help id="other-things" />
      </h2>
      <p className="prose">Type in what has no price MMI can look up, such as cash, bonds or a home.</p>
      {data.own.length > 0 && (
        <ul className="accounts">
          {data.own.map((t) =>
            editing === t.id ? (
              <li key={t.id}>
                <Form
                  send={async (f) => {
                    await request(`/portfolio/own/${t.id}`, { method: "PUT", body: body(f, t.account) });
                    setEditing(null);
                    done();
                  }}
                >
                  <Fields of={t} />
                  <button className="primary">Save</button>
                  <button type="button" onClick={() => setEditing(null)}>
                    Cancel
                  </button>
                </Form>
              </li>
            ) : (
              <li key={t.id}>
                <span>
                  <strong>{t.name}</strong>, {dollars(t.value)} <span className="fine">on {day(t.day)}</span>
                </span>
                <span>
                  <button type="button" className="link quiet" aria-label={`Update ${t.name}`} onClick={() => setEditing(t.id)}>
                    Update
                  </button>{" "}
                  <button
                    type="button"
                    className="link quiet"
                    aria-label={`Delete ${t.name}`}
                    onClick={async () => {
                      try {
                        await request(`/portfolio/own/${t.id}`, { method: "DELETE" });
                        setProblem(null);
                        done();
                      } catch (e) {
                        setProblem((e as Error).message);
                      }
                    }}
                  >
                    Delete
                  </button>
                </span>
              </li>
            ),
          )}
        </ul>
      )}
      {problem && <Failed message={problem} />}
      <details>
        <summary>Add cash or something else</summary>
        <Form
          send={async (f) => {
            await request("/portfolio/own", { method: "POST", body: body(f, into) });
            done();
          }}
        >
          <Fields />
          {accounts.length > 1 && <PickAccount accounts={accounts} value={into} onChange={setInto} />}
          <button className="primary">Add</button>
        </Form>
      </details>
    </section>
  );
}
