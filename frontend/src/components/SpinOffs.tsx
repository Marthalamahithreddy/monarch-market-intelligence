import { useState } from "react";
import { type Account, request, type SpinOff, useApi } from "../lib/api";
import { day } from "../lib/format";
import { Form } from "./Accounts";
import { whole } from "./GoalCheck";
import { Help } from "./Help";
import { count } from "./Owned";

function One({ of, account, done }: { of: SpinOff; account?: string; done: () => void }) {
  const [shares, setShares] = useState(of.shares == null ? "" : String(of.shares));
  const over = Number(shares) % 1 > 1e-6;
  const lost = `${of.from} split off ${of.symbol ?? "part of its business"} on ${day(of.day)}`;
  const held = `You had ${count(of.held)} ${of.held === 1 ? "share" : "shares"}${account ? ` in ${account}` : ""}`;
  if (of.gone) {
    return (
      <li>
        <p className="prose">
          <strong>{lost}.</strong> {held}, so you got about {count(of.shares!)} of {of.symbol}. MMI has no prices for {of.symbol} any more, so it
          cannot be added, and your gain leaves it out.
        </p>
      </li>
    );
  }
  return (
    <li>
      <p className="prose">
        <strong>{lost}.</strong> {held}
        {of.symbol
          ? `, so you should have received ${count(of.shares!)} of ${of.symbol}, worth about ${whole(of.worth)} then.`
          : `. What was split off was worth about ${whole(of.worth)} then. Your broker's statement names the new company and your shares.`}
        {of.typed && ` You typed in a purchase of ${count(of.typed.shares)} on ${day(of.typed.day)}. This takes its place.`}
      </p>
      <Form
        send={async (f) => {
          await request("/portfolio/spin-offs", {
            method: "POST",
            body: JSON.stringify({
              source: of.from,
              day: of.day,
              account: of.account,
              symbol: of.symbol ?? f.symbol.trim(),
              shares: Number(shares),
              cash: over && f.cash === "on",
            }),
          });
          done();
        }}
      >
        {!of.symbol && (
          <label>
            Ticker of the new company
            <input name="symbol" required maxLength={10} autoComplete="off" />
          </label>
        )}
        <label>
          Shares you received
          <input name="shares" type="number" required min="0" step="any" value={shares} onChange={(e) => setShares(e.target.value)} />
        </label>
        {over && (
          <label className="tick">
            <input name="cash" type="checkbox" defaultChecked={!of.typed} />
            My broker paid cash for the {count(Number((Number(shares) % 1).toFixed(6)))} of a share
          </label>
        )}
        <button className="primary">Add {of.symbol ?? "these shares"}</button>
      </Form>
    </li>
  );
}

/** Shares from spin-offs that are not in the portfolio yet. Nothing is shown when there are none. */
export function SpinOffs({ scope, accounts, done }: { scope: string; accounts: Account[]; done: () => void }) {
  const { data, reload } = useApi<SpinOff[]>(`/portfolio/spin-offs?in=${encodeURIComponent(scope)}`);
  if (!data?.length) return null;
  return (
    <section>
      <h2>
        Did you receive these shares? <Help id="spin-off" />
      </h2>
      <ul className="spin-offs">
        {data.map((s) => (
          <One
            key={`${s.from} ${s.day} ${s.account} ${s.symbol}`}
            of={s}
            account={accounts.length > 1 ? accounts.find((a) => a.id === s.account)?.name : undefined}
            done={() => {
              reload();
              done();
            }}
          />
        ))}
      </ul>
    </section>
  );
}
