import { useState } from "react";
import { type Holding, type SalePart, type SellCheck as Data } from "../lib/api";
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
export function SellCheck({ holdings }: { holdings: Holding[] }) {
  const [symbol, setSymbol] = useState(holdings[0].symbol);
  const [shares, setShares] = useState("");
  const [asked, setAsked] = useSettled(shares);
  const amount = Number(asked) > 0 ? `?shares=${Number(asked)}` : "";
  const { last, error, reload } = useLast<Data>(`/portfolio/sell/${symbol}${amount}`);
  const data = last?.symbol === symbol ? last : undefined;
  const s = data?.sale;
  return (
    <section>
      <h2>Thinking of selling? <Help id="sell-check" /></h2>
      <div className="filters sell-form">
        <label>
          Stock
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
                {h.symbol}, {h.name}
              </option>
            ))}
          </select>
        </label>
        <label>
          Shares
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
                    <th scope="col">Shares</th>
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
              {s.all_long_on && s.short && s.short.gain > 0 && (
                <li>
                  In the US, gains on shares held for more than a year are usually taxed less. All of these pass that on{" "}
                  {day(s.all_long_on)}.
                </li>
              )}
              {s.loss && (
                <li>
                  {s.bought_lately
                    ? `You bought some on ${day(s.bought_lately)}. In the US, a loss usually cannot lower this year’s tax if you buy the same stock within 30 days before or after selling.`
                    : "In the US, a loss can lower your tax, but usually not if you buy the same stock again within 30 days."}
                </li>
              )}
              {data.spun_off && (
                <li>
                  It split off part of its business on {day(data.spun_off)}, which changes what counts as your cost. Your broker has
                  the right figure.
                </li>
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
              <p>You have not written a reason for {symbol}. Try to say in one sentence what changed since you bought it.</p>
            )}
          </div>
        </div>
      )}
      <p className="fine">
        {data && `At ${money(data.price)} a share. `}The oldest shares count as sold first, as most brokers do unless you choose
        others. General US rules, not tax advice.
      </p>
    </section>
  );
}
