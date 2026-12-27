import { useState } from "react";
import { Link } from "react-router-dom";
import { type Against, type Sold as Data } from "../lib/api";
import { called, isShare } from "../lib/assets";
import { day } from "../lib/format";
import { useLast } from "../lib/typing";
import { Change, Failed, Loading } from "./Bits";
import { Help } from "./Help";
import { count, dollars } from "./Owned";

const FEW = 8;
const MOST = 0.5; // of the gap. One sale that makes up this much is named
const LITTLE = 0.02; // of the money. Below this, the shares and the money are about level
const list = new Intl.ListFormat("en-US");

function Result({ of, fund, sales }: { of: NonNullable<Data["total"]>; fund: string | null; sales: Data["sales"] }) {
  const gap = of.kept - of.got;
  const level = Math.abs(gap) < LITTLE * of.got;
  const alone = sales.find((s) => (s.kept - s.got) / gap > MOST);
  return (
    <>
      <h3>
        {level
          ? "If you had kept what you sold, you would have about as much as you got for it."
          : `If you had kept what you sold, you would have ${dollars(Math.abs(gap))} ${gap > 0 ? "more" : "less"} than you got for it.`}
      </h3>
      <p className="prose">
        {sales.length > 1 && `After ${of.rose} of your ${sales.length} sales, the shares became worth more than the money. `}
        {sales.length > 2 && !level && alone && `Your sale of ${called(alone.symbol)} on ${day(alone.day)} alone makes a difference of ${dollars(Math.abs(alone.kept - alone.got))}. `}
        {of.fund != null && `In ${fund}, bought on the same days, the money would be ${dollars(of.fund)} now.`}
      </p>
      <dl className="facts">
        <div>
          <dt>You got</dt>
          <dd>{dollars(of.got)}</dd>
        </div>
        <div>
          <dt>Worth now if you had kept them</dt>
          <dd>{dollars(of.kept)}</dd>
        </div>
        {of.fund != null && (
          <div>
            <dt>The same money in {fund}</dt>
            <dd>{dollars(of.fund)}</dd>
          </div>
        )}
      </dl>
    </>
  );
}

/** What the shares the user sold did afterwards. It looks back, and never says whether a sale was right. */
export function Sold({ scope, against }: { scope: string; against: Against }) {
  const { last: data, error, reload } = useLast<Data>(`/portfolio/sold?in=${encodeURIComponent(scope)}&against=${against}`);
  const [all, setAll] = useState(false);
  return (
    <section>
      <h2>
        Did selling help? <Help id="did-selling-help" />
      </h2>
      {error ? (
        <Failed message={error} retry={reload} />
      ) : !data ? (
        <Loading>Looking at what you sold.</Loading>
      ) : (
        <>
          {data.total && (
            <div className="looking-back">
              <Result of={data.total} fund={data.fund} sales={data.sales} />
              <div className="scroll" tabIndex={0} role="region" aria-label="What you sold, and what it did afterwards">
                <table className="ledger narrow">
                  <thead>
                    <tr>
                      <th scope="col">Date</th>
                      <th scope="col">Sold</th>
                      <th scope="col">Since then</th>
                      <th scope="col">You got</th>
                      <th scope="col">If kept</th>
                      {data.fund && <th scope="col">In {data.fund}</th>}
                      <th scope="col">Shares</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.sales.slice(0, all ? undefined : FEW).map((s) => (
                      <tr key={s.symbol + s.day}>
                        <th scope="row">{day(s.day)}</th>
                        <td title={s.name}>
                          <strong>{isShare(s.symbol) ? <Link to={`/company/${s.symbol}`}>{s.symbol}</Link> : s.name}</strong>
                        </td>
                        <td>
                          <Change value={100 * (s.kept / s.got - 1)} digits={1} />
                        </td>
                        <td>{dollars(s.got)}</td>
                        <td>{dollars(s.kept)}</td>
                        {data.fund && <td>{dollars(s.fund!)}</td>}
                        <td>{count(s.shares)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              {data.sales.length > FEW && (
                <p className="actions more-moves">
                  <button type="button" className="link" onClick={() => setAll(!all)}>
                    {all ? "Show fewer" : `Show all ${data.sales.length}`}
                  </button>
                </p>
              )}
              <p className="fine">Dividends are put back in, and tax is not counted. A rise after a sale does not make it a mistake. Look at the pattern over years.</p>
            </div>
          )}
          {data.no_price.length > 0 && <p className="fine">Left out, because there is no price for them now: {list.format(data.no_price)}.</p>}
          {data.odd_price.length > 0 && (
            <p className="fine">
              Left out, because the price you typed is far from the market price that day: a sale of {list.format(data.odd_price)}. Check it under Trades.
            </p>
          )}
        </>
      )}
    </section>
  );
}
