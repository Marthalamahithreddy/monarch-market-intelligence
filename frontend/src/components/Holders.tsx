import { type Holders as Data, useApi } from "../lib/api";
import { day, percent } from "../lib/format";
import { Failed, Loading } from "./Bits";
import { Help } from "./Help";
import { sharesChange } from "./BigInvestors";

/** The five largest institutions that hold a company. */
export function Holders({ symbol }: { symbol: string }) {
  const { data, error, reload } = useApi<Data>(`/company/${symbol}/holders`);
  return (
    <section>
      <h2 data-part="Biggest holders">Biggest holders <Help id="holders" /></h2>
      {error ? (
        <Failed message={error} retry={reload} />
      ) : !data ? (
        <Loading>Looking up who holds it.</Loading>
      ) : !data.holders.length ? (
        <p className="prose">Yahoo Finance lists no large holders for this company.</p>
      ) : (
        <>
          <div className="scroll" tabIndex={0} role="region" aria-label="Biggest holders">
            <table className="ledger narrow">
              <thead>
                <tr>
                  <th scope="col">Who</th>
                  <th scope="col">Part of the company</th>
                  <th scope="col">Shares since the quarter before</th>
                </tr>
              </thead>
              <tbody>
                {data.holders.map((h) => (
                  <tr key={h.name}>
                    <th scope="row" title={h.name}>{h.name}</th>
                    <td>{percent(h.part)}</td>
                    <td>{sharesChange(h.change)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="fine">
            Held on {day(data.date!)}, from Yahoo Finance. These reports come out up to 45 days after each quarter, so it may have changed
            since. Founders, families and governments are not in this list.
          </p>
        </>
      )}
    </section>
  );
}
