import { useState } from "react";
import { type ListedSoon as Data, useApi } from "../lib/api";
import { day, money } from "../lib/format";
import { Failed, Loading } from "./Bits";
import { Help } from "./Help";

const FEW = 5;

/** Companies that asked to join the market and are not on it yet. The closest ones come first. */
export function ListedSoon() {
  const { data, error, reload } = useApi<Data>("/soon", true);
  const [all, setAll] = useState(false);
  if (error)
    return (
      <section>
        <Title />
        <Failed message={error} retry={reload} />
      </section>
    );
  if (!data)
    return (
      <section>
        <Title />
        <Loading>Reading what companies asked the SEC for. The first time can take a minute.</Loading>
      </section>
    );
  const { items, near, unread } = data;
  const rest = items.length - near;
  return (
    <section>
      <Title />
      <p className="prose">
        {near
          ? `${near} ${near === 1 ? "company has" : "companies have"} registered with a US exchange and ${near === 1 ? "is" : "are"} not trading yet as far as MMI can tell.`
          : "No company has registered with a US exchange and is still waiting to trade."}
        {rest > 0 && ` ${rest} more first asked the SEC in the last ${data.days} days.`}
      </p>
      {items.length > 0 && (
        <div className="scroll" tabIndex={0} role="region" aria-label="Companies that want to join the market">
          <table className="ledger">
            <thead>
              <tr>
                <th scope="col">Company</th>
                <th scope="col">Wants to join</th>
                <th scope="col">Price it expects</th>
                <th scope="col">First asked</th>
                <th scope="col">Newest document</th>
                <th scope="col">With the exchange</th>
              </tr>
            </thead>
            <tbody>
              {items.slice(0, all ? undefined : FEW).map((c) => (
                <tr key={c.url}>
                  <th scope="row" className="full-name">
                    <strong>{c.name}</strong>
                    {c.industry && <small>{c.industry}</small>}
                  </th>
                  <td>{c.symbol ? `${c.exchange} as ${c.symbol}` : c.exchange}</td>
                  <td>{c.low != null && c.high != null ? `${money(c.low)} to ${money(c.high)}` : "Not said"}</td>
                  <td>{day(c.first)}</td>
                  <td>
                    <a href={c.url} target="_blank" rel="noreferrer">
                      {day(c.newest)}
                    </a>
                  </td>
                  <td>{c.registered ? day(c.registered) : "Not yet"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {items.length > FEW && !all && (
        <p className="actions">
          <button type="button" onClick={() => setAll(true)}>
            Show all {items.length} companies
          </button>
        </p>
      )}
      <p className="fine">
        Once a company registers with an exchange, trading mostly starts within days. The others can take months, and many never get there.
        {unread > 0 && ` ${unread} could not be read.`}
      </p>
    </section>
  );
}

const Title = () => (
  <h2>
    Listed soon <Help id="listed-soon" />
  </h2>
);
