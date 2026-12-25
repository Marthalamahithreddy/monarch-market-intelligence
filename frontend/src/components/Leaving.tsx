import { useEffect, useRef, useState } from "react";
import { type Account, type Holding, request, type SellCheck, useApi } from "../lib/api";
import { called, unit } from "../lib/assets";
import { Form, TODAY } from "./Accounts";
import { Failed, Loading } from "./Bits";
import { count } from "./Owned";

type Place = { id: number; name: string; shares: number };

function Sale({ of, places, done }: { of: Holding; places: Place[]; done: (said: string) => void }) {
  const [from, setFrom] = useState(places[0]);
  return (
    <Form
      send={async (f) => {
        await request("/portfolio/trades", {
          method: "POST",
          body: JSON.stringify({
            symbol: of.symbol,
            side: "sell",
            day: f.day,
            shares: Number(f.shares),
            price: Number(f.price),
            fee: Number(f.fee || 0),
            account: from.id,
          }),
        });
        done(`Your sale of ${called(of.symbol)} is saved.`);
      }}
    >
      {places.length > 1 && (
        <label>
          From
          <select value={from.id} onChange={(e) => setFrom(places.find((p) => p.id === Number(e.target.value))!)}>
            {places.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}, {count(p.shares)}
              </option>
            ))}
          </select>
        </label>
      )}
      <label>
        {unit(of.symbol)} sold
        <input key={from.id} name="shares" type="number" required min="0" step="any" defaultValue={from.shares} />
      </label>
      <label>
        Price you got, $
        <input name="price" type="number" required min="0" step="any" defaultValue={Number(of.price.toFixed(4))} />
      </label>
      <label>
        Date
        <input name="day" type="date" required max={TODAY()} defaultValue={TODAY()} />
      </label>
      <label>
        Fee, $
        <input name="fee" type="number" min="0" step="any" placeholder="0" />
      </label>
      <button className="primary">Save the sale</button>
    </Form>
  );
}

/** A stock leaves the portfolio: it was sold, which stays in the history, or it should never have been there. */
export function Leaving({
  of,
  sold,
  scope,
  accounts,
  into,
  close,
  done,
}: {
  of: Holding;
  /** Nothing of it is left to sell. */
  sold: boolean;
  scope: string;
  accounts: Account[];
  into: number;
  close: () => void;
  done: (said: string) => void;
}) {
  const box = useRef<HTMLDialogElement>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const several = accounts.length > 1;
  const at = `in=${encodeURIComponent(scope)}`;
  const { data, error, reload } = useApi<SellCheck>(several && !sold ? `/portfolio/sell/${encodeURIComponent(of.symbol)}?${at}` : null);
  const places = several ? data?.accounts : [{ id: into, name: "", shares: of.shares }];
  const name = called(of.symbol);
  const part = several && scope !== "all";
  useEffect(() => box.current?.showModal(), []);
  return (
    <dialog ref={box} className="leaving" aria-labelledby="leaving" onClose={close} onClick={(e) => e.target === box.current && box.current.close()}>
      <div>
        <div className="chart-head">
          <h2 id="leaving">{sold ? `Remove ${name}` : `Sell or remove ${name}`}</h2>
          <button type="button" onClick={() => box.current?.close()}>
            Close
          </button>
        </div>
        {!sold && (
          <section>
            <h3>I sold it</h3>
            <p className="fine">Your gain stays in your history. MMI only writes the sale down. It never sells anything at your broker.</p>
            {error ? <Failed message={error} retry={reload} /> : places ? <Sale of={of} places={places} done={done} /> : <Loading>Looking at your accounts.</Loading>}
          </section>
        )}
        <section>
          <h3>{sold ? "Take it out of the history" : "It should not be here"}</h3>
          <p className="fine">
            This deletes every trade in {name}
            {part && " in what is shown"}, as if you never had it, and any shares it gave you in a spin-off. Your notes stay. A backup is made first.
          </p>
          <p className="actions">
            <button
              type="button"
              disabled={busy}
              onClick={async () => {
                setBusy(true);
                try {
                  await request(`/portfolio/stocks/${encodeURIComponent(of.symbol)}?${at}`, { method: "DELETE" });
                  done(`${name} is removed. To undo it, restore the newest backup in Settings.`);
                } catch (e) {
                  setProblem((e as Error).message);
                  setBusy(false);
                }
              }}
            >
              Remove {name}
            </button>
          </p>
          {problem && <Failed message={problem} />}
        </section>
      </div>
    </dialog>
  );
}
