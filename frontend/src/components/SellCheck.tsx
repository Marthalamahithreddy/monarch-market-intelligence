import { useState } from "react";
import { type Holding, type SalePart, type SellCheck as Data } from "../lib/api";
import { called, isShare, unit } from "../lib/assets";
import { day, money } from "../lib/format";
import { useLast, useSettled } from "../lib/typing";
import { Failed, Loading } from "./Bits";
import { count, dollars, Gain } from "./Owned";
import { Conditions } from "./Reason";
import { Help } from "./Help";

const RESULTS = { dividend: "The next dividend goes to whoever owns the shares before", results: "The next results are" };

function Part({ of, name }: { of: SalePart; name: string }) {
  return (
    <tr>
      <th scope="row">{name}</th>
      <td>{count(of.shares)}</td>
      <td>{dollars(of.cost)}</td>
      <td>{dollars(of.value)}</td>
      <td>
        <Gain value={of.gain} />
      </td>
    </tr>
  );
}

/** What to know before pressing sell. It never says whether to. */
export function SellCheck({ holdings, scope }: { holdings: Holding[]; scope: string }) {
  const [symbol, setSymbol] = useState(holdings[0].symbol);
  const [shares, setShares] = useState("");
  const [account, setAccount] = useState<{ symbol: string; id: number } | null>(null);
  const [asked, setAsked] = useSettled(shares);
  const amount = Number(asked) > 0 ? `&shares=${Number(asked)}` : "";
  // The oldest shares are counted in each account by itself, so one has to be chosen.
  const from = account?.symbol === symbol ? String(account.id) : scope;
  const { last, error, reload } = useLast<Data>(`/portfolio/sell/${encodeURIComponent(symbol)}?in=${encodeURIComponent(from)}${amount}`);
  const data = last?.symbol === symbol ? last : undefined;
  const s = data?.sale;
  const [owners, setOwners] = useState<{ symbol: string; list: Data["accounts"] } | null>(null);
  // An answer for one account names only that one, so keep the list from the first answer.
  if (data && from === scope && (owners?.symbol !== symbol || owners.list.length !== data.accounts.length)) {
    setOwners({ symbol, list: data.accounts });
  }
  const choices = owners?.symbol === symbol && owners.list.length > 1 ? owners.list : null;
  return (
    <section>
      <h2>Thinking of selling? <Help id="sell-check" /></h2>
      <div className="filters sell-form">
        <label>
          What
          <select
            value={symbol}
            onChange={(e) => {
              setSymbol(e.target.value);
              setShares("");
              setAsked("");
            }}
          >
            {holdings.map((h) => (
              <option key={h.symbol} value={h.symbol}>
                {isShare(h.symbol) ? `${h.symbol}, ${h.name}` : h.name}
              </option>
            ))}
          </select>
        </label>
        {choices && data && (
          <label>
            From
            <select
              value={account?.symbol === symbol ? account.id : data.account}
              onChange={(e) => {
                setAccount({ symbol, id: Number(e.target.value) });
                setShares("");
                setAsked("");
              }}
            >
              {choices.map((a) => (
                <option key={a.id} value={a.id}>
                  {a.name}, {count(a.shares)}
                </option>
              ))}
            </select>
          </label>
        )}
        <label>
          {unit(symbol)}
          <input
            type="number"
            min="0"
            step="any"
            placeholder={data ? `All ${count(data.owned)}` : "All"}
            value={shares}
            onChange={(e) => setShares(e.target.value)}
          />
        </label>
      </div>
      {error ? (
        <Failed message={error} retry={reload} />
      ) : !data || !s ? (
        <Loading>Looking at when you bought it.</Loading>
      ) : (
        <div className="payout">
          <div>
            <h3>
              You would get about {dollars(s.value)}, {s.gain >= 0 ? "a gain" : "a loss"} of {dollars(Math.abs(s.gain))}
            </h3>
            <div className="scroll" tabIndex={0} role="region" aria-label="Gain by how long you held the shares">
              <table className="ledger narrow">
                <thead>
                  <tr>
                    <th scope="col">Held for</th>
                    <th scope="col">{unit(symbol)}</th>
                    <th scope="col">You paid</th>
                    <th scope="col">Now</th>
                    <th scope="col">Gain</th>
                  </tr>
                </thead>
                <tbody>
                  {s.long && <Part of={s.long} name="Over a year" />}
                  {s.short && <Part of={s.short} name="A year or less" />}
                </tbody>
              </table>
            </div>
            <ul className="marks">
              {data.retirement && (
                <li>This is a retirement account. In the US, a sale inside one is usually not taxed, and a loss does not lower your tax.</li>
              )}
              {!data.retirement && s.all_long_on && s.short && s.short.gain > 0 && (
                <li>
                  In the US, gains on what you held for more than a year are usually taxed less. All of these pass that on{" "}
                  {day(s.all_long_on)}.
                </li>
              )}
              {!data.retirement && s.loss && (
                <li>
                  {data.kind !== "share"
                    ? "In the US, a loss can lower your tax."
                    : s.bought_lately
                    ? `You bought some on ${day(s.bought_lately)}. In the US, a loss usually cannot lower this year’s tax if you buy the same stock within 30 days before or after selling.`
                    : "In the US, a loss can lower your tax, but usually not if you buy the same stock again within 30 days."}
                </li>
              )}
              {!data.retirement && data.kind === "gold" && s.long && s.long.gain > 0 && (
                <li>In the US, gold held for more than a year can be taxed at a higher rate than shares, up to 28%.</li>
              )}
              {data.divided ? (
                <li>
                  A spin-off divided your cost between the old and the new company. MMI divides it by their prices that day. Your broker
                  has the figure for your tax return.
                </li>
              ) : (
                data.spun_off && (
                  <li>
                    It split off part of its business on {day(data.spun_off)}, which changes what counts as your cost. Your broker has
                    the right figure.
                  </li>
                )
              )}
              {data.coming.map((c) => (
                <li key={c.kind}>
                  {RESULTS[c.kind]} {c.kind === "results" && (c.confirmed ? "due on " : "expected about ")}
                  {day(c.day)}.
                </li>
              ))}
            </ul>
          </div>
          <div>
            <h3>Why you bought it</h3>
            {data.reason ? (
              <>
                <p className="prose own-words">{data.reason.text}</p>
                <Conditions note={data.reason} />
                <p>Is this still true? A lower price alone does not make a reason wrong.</p>
              </>
            ) : (
              <p>You have not written a reason for {called(symbol)}. Try to say in one sentence what changed since you bought it.</p>
            )}
          </div>
        </div>
      )}
      <p className="fine">
        {data && `At ${money(data.price)} ${data.kind === "gold" ? "an ounce" : data.kind === "crypto" ? "each" : "a share"}. `}
        The oldest count as sold first, as most brokers do unless you choose others.
        {/^[A-Z]{4}X$/.test(symbol) && " For mutual funds, many brokers use your average cost instead."} General US rules, not
        tax advice.
      </p>
    </section>
  );
}
