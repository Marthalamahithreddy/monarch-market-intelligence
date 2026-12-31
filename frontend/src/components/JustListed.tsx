import { useState } from "react";
import { Link } from "react-router-dom";
import { type Listings, useApi } from "../lib/api";
import { compact, day, money } from "../lib/format";
import { Change, Failed, Loading } from "./Bits";
import { Help } from "./Help";

const FEW = 5;

/** Companies that joined the market in the last three months, newest first. */
export function JustListed() {
  const { data, error, reload } = useApi<Listings>("/listings", true);
  const [all, setAll] = useState(false);
  return (
    <section>
      <h2>Just listed <Help id="just-listed" /></h2>
      {error ? (
        <Failed message={error} retry={reload} />
      ) : !data ? (
        <Loading>Reading what new companies filed. The first time can take a minute.</Loading>
      ) : (
        <>
          <p className="prose">
            {data.items.length
              ? `${data.items.length} ${data.items.length === 1 ? "company" : "companies"} joined the US market in the last ${data.days} days.`
              : `No company was found that joined the US market in the last ${data.days} days.`}
          </p>
          {data.items.length > 0 && (
            <div className="scroll" tabIndex={0} role="region" aria-label="Companies that just joined the market">
              <table className="ledger">
                <thead>
                  <tr>
                    <th scope="col">Company</th>
                    <th scope="col">Joined</th>
                    <th scope="col">First price</th>
                    <th scope="col">Now</th>
                    <th scope="col">Since first price</th>
                    <th scope="col">Shares sold for</th>
                  </tr>
                </thead>
                <tbody>
                  {data.items.slice(0, all ? undefined : FEW).map((c) => (
                    <tr key={c.symbol}>
                      <th scope="row" title={c.name}>
                        <Link to={`/company/${c.symbol}`}>
                          <strong>{c.symbol}</strong> {c.name}
                        </Link>
                        {c.industry && <small>{c.industry}</small>}
                      </th>
                      <td>
                        <a href={c.url} target="_blank" rel="noreferrer">
                          {day(c.joined)}
                        </a>
                      </td>
                      <td>{money(c.price)}</td>
                      <td>{money(c.now)}</td>
                      <td>
                        <Change value={c.change} digits={1} />
                      </td>
                      <td>{compact(c.raised, "$")}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {data.items.length > FEW && !all && (
            <p className="actions">
              <button type="button" onClick={() => setAll(true)}>
                Show all {data.items.length} companies
              </button>
            </p>
          )}
          <p className="fine">
            {data.items.length > 0 &&
              "Each date opens the company's prospectus. The first price is what chosen buyers paid before trading began, and most people could only buy later, often at another price. New companies have a short record, and their prices can swing a lot. "}
            {data.shells > 0 &&
              `${data.shells} shell ${data.shells === 1 ? "company is" : "companies are"} left out, because they have no business of their own yet. `}
            {data.unread.length > 0 && `${data.unread.length} could not be read. `}
            {!data.priced && "Today's prices could not be loaded."}
          </p>
        </>
      )}
    </section>
  );
}
