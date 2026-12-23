import { useState } from "react";
import type { Insiders } from "../lib/api";
import { compact, day, money, number } from "../lib/format";
import { Failed, Loading } from "./Bits";
import { Help } from "./Help";

const FEW = 5;
const people = (n: number) => `${n} insider${n === 1 ? "" : "s"}`;

/** Shares executives and directors bought themselves. The wording must not suggest that others should buy. */
export function InsiderBuying({ data, error, reload }: { data?: Insiders; error?: string; reload: () => void }) {
  const [all, setAll] = useState(false);
  return (
    <section>
      <h2 data-part="Insider buying">Insider buying <Help id="insiders" /></h2>
      {error ? (
        <Failed message={error} retry={reload} />
      ) : !data ? (
        <Loading>Reading insider filings. The first time can take half a minute.</Loading>
      ) : (
        <>
          <p className="prose">
            {data.buys.length
              ? `${people(data.buyers)} bought ${compact(data.bought, "$")} of its shares in the last 12 months.`
              : "No executive or director reported buying its shares in the last 12 months."}
          </p>
          {data.buys.length > 0 && (
            <div className="scroll" tabIndex={0} role="region" aria-label="Insider purchases">
              <table className="ledger narrow">
                <thead>
                  <tr>
                    <th scope="col">Who</th>
                    <th scope="col">Bought on</th>
                    <th scope="col">Amount</th>
                    <th scope="col">Shares</th>
                    <th scope="col">Average price</th>
                  </tr>
                </thead>
                <tbody>
                  {data.buys.slice(0, all ? undefined : FEW).map((b) => (
                    <tr key={b.id}>
                      <th scope="row" title={b.role}>
                        {b.name}
                        <small>{b.role}</small>
                      </th>
                      <td>
                        {day(b.days.at(-1)!)}
                        {b.days.length > 1 && ` and ${b.days.length - 1} earlier`}
                        {b.planned && ", planned ahead"}
                      </td>
                      <td>
                        <a href={b.url} target="_blank" rel="noreferrer">
                          {compact(b.value, "$")}
                        </a>
                      </td>
                      <td>{number(b.shares, 0)}</td>
                      <td>{money(b.price)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {data.buys.length > FEW && !all && (
            <p className="actions">
              <button type="button" onClick={() => setAll(true)}>
                Show all {data.buys.length} purchases
              </button>
            </p>
          )}
          <p className="fine">
            {data.buys.length > 0 && "Each amount opens its SEC filing. "}
            {data.sellers > 0 &&
              `${people(data.sellers)} sold ${compact(data.sold, "$")} without a plan set in advance. People sell for many ordinary reasons. `}
            {data.left_out > 0 &&
              `${data.left_out} reported purchase${data.left_out === 1 ? " is" : "s are"} left out, because the price is missing or far from the market's. That can mean another currency, another class of share or a typing mistake. `}
            {data.unread > 0 && `${data.unread} filing${data.unread === 1 ? "" : "s"} could not be read. `}
            Share awards, gifts and sales to cover tax are not counted.
          </p>
        </>
      )}
    </section>
  );
}
