import { useState } from "react";
import { type MixKind, type NewMoney as Data, request } from "../lib/api";
import { percent } from "../lib/format";
import { useLast, useSettled } from "../lib/typing";
import { Failed, Loading } from "./Bits";
import { Help } from "./Help";
import { dollars } from "./Owned";
import { GROUPS } from "./Whole";

type Parts = Record<MixKind, string>;

/** Whole percentages that add up to 100: the largest part takes what rounding left over. */
function start(data: Data): Parts {
  const from = data.rows.map((r) => ({ kind: r.kind, part: data.chosen ? r.wanted : Math.round(r.now) }));
  const total = from.reduce((sum, r) => sum + r.part, 0);
  if (!data.chosen && total > 0) from.reduce((a, b) => (b.part > a.part ? b : a)).part += 100 - total;
  return Object.fromEntries(from.map((r) => [r.kind, r.part ? String(r.part) : ""])) as Parts;
}

function ChooseMix({ data, done }: { data: Data; done: () => void }) {
  const [parts, setParts] = useState(() => start(data));
  const [problem, setProblem] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const total = data.rows.reduce((sum, r) => sum + (Number(parts[r.kind]) || 0), 0);
  const left = Math.round((100 - total) * 100) / 100;
  return (
    <form
      onSubmit={async (e) => {
        e.preventDefault();
        setBusy(true);
        try {
          const mix = Object.fromEntries(data.rows.map((r) => [r.kind, Number(parts[r.kind]) || 0]));
          await request("/portfolio/mix", { method: "PUT", body: JSON.stringify({ mix }) });
          setProblem(null);
          done();
        } catch (error) {
          setProblem((error as Error).message);
        }
        setBusy(false);
      }}
    >
      <div className="filters mix-form">
        {data.rows.map((r) => (
          <label key={r.kind}>
            {GROUPS[r.kind]}, %
            <input
              type="number"
              min="0"
              max="100"
              step="any"
              placeholder="0"
              value={parts[r.kind]}
              onChange={(e) => setParts({ ...parts, [r.kind]: e.target.value })}
            />
          </label>
        ))}
      </div>
      <p className="actions">
        <button className="primary" disabled={busy || left !== 0}>
          Save this mix
        </button>
        <span role="status">{left === 0 ? "Adds up to 100%." : left > 0 ? `${left}% left to give out.` : `${-left}% too much.`}</span>
      </p>
      {problem && <Failed message={problem} />}
    </form>
  );
}

/** Divides new money so that the whole comes closer to the mix someone chose. It never suggests the mix. */
export function NewMoney({ scope }: { scope: string }) {
  const [typed, setTyped] = useState("1000");
  const [asked] = useSettled(typed);
  const [changing, setChanging] = useState(false);
  const amount = Math.max(0, Number(asked) || 0);
  const { last: data, error, reload } = useLast<Data>(`/portfolio/new-money?in=${encodeURIComponent(scope)}&amount=${amount}`);
  const adding = data?.rows.filter((r) => r.add >= 0.5) ?? [];
  const words = new Intl.ListFormat("en-US").format(adding.map((r) => `${dollars(r.add)} to ${GROUPS[r.kind].toLowerCase()}`));
  const done = () => {
    setChanging(false);
    reload();
  };
  return (
    <section>
      <h2>
        Where should new money go? <Help id="new-money" />
      </h2>
      {error ? (
        <Failed message={error} retry={reload} />
      ) : !data ? (
        <Loading>Adding up what you have.</Loading>
      ) : !data.chosen ? (
        <>
          <p className="prose">
            Choose how you want your money divided. The boxes start with what you have now. MMI does not know what suits you, so the mix is
            your own decision.
          </p>
          <ChooseMix data={data} done={done} />
        </>
      ) : (
        <>
          <div className="filters sell-form">
            <label>
              New money, $
              <input type="number" min="0" step="any" value={typed} onChange={(e) => setTyped(e.target.value)} />
            </label>
          </div>
          {data.amount > 0 && words && (
            <p className="prose">
              To come closer to your mix without selling, add <strong>{words}</strong>.
            </p>
          )}
          <div className="scroll" tabIndex={0} role="region" aria-label="Your mix, now and after">
            <table className="ledger narrow">
              <thead>
                <tr>
                  <th scope="col">Kind</th>
                  <th scope="col">You have</th>
                  <th scope="col">Now</th>
                  <th scope="col">You want</th>
                  <th scope="col">Add</th>
                  <th scope="col">After</th>
                </tr>
              </thead>
              <tbody>
                {data.rows
                  .filter((r) => r.value > 0 || r.wanted > 0)
                  .map((r) => (
                    <tr key={r.kind}>
                      <th scope="row">{GROUPS[r.kind]}</th>
                      <td>{dollars(r.value)}</td>
                      <td>{percent(r.now, 0)}</td>
                      <td>{percent(r.wanted, r.wanted % 1 ? 1 : 0)}</td>
                      <td>{r.add >= 0.5 ? <strong>{dollars(r.add)}</strong> : "Nothing"}</td>
                      <td>{percent(r.after, 0)}</td>
                    </tr>
                  ))}
              </tbody>
            </table>
          </div>
          <p className="fine">
            {data.exact == null
              ? "You own something that is not in your mix, so new money alone brings you closer but never all the way. "
              : data.exact > data.amount + 1
                ? `It would take ${dollars(data.exact)} of new money to reach your mix exactly without selling. `
                : ""}
            {data.left_out > 0 && `${dollars(data.left_out)} in property and other things is left out. `}
            This is arithmetic on the mix you chose, not advice.
          </p>
          {changing ? (
            <ChooseMix data={data} done={done} />
          ) : (
            <p className="actions">
              <button type="button" onClick={() => setChanging(true)}>
                Change your mix
              </button>
            </p>
          )}
        </>
      )}
    </section>
  );
}
