import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { type Lessons as Data, useApi, type Why } from "../lib/api";
import { day, percent } from "../lib/format";
import { Change } from "./Bits";
import { Help } from "./Help";
import { dollars } from "./Owned";

export const WHY: Record<Why, string> = {
  report: "Its reports look good",
  fell: "The price had fallen",
  rose: "The price was rising",
  news: "Something in the news",
  tip: "Someone recommended it",
  years: "To own it for years",
};
const said = (why: Why | null) => (why ? WHY[why] : "No reason given");

/** What the purchases in Practice have in common. Asked for again after each trade. */
export function Lessons({ trades }: { trades: number }) {
  const { data: fresh } = useApi<Data>(trades ? `/practice/lessons?after=${trades}` : null);
  // Keep showing the last result while a new one is worked out.
  const [data, setData] = useState<Data>();
  useEffect(() => {
    if (fresh) setData(fresh);
  }, [fresh]);
  if (!data || !trades) return null;
  const { purchases, lessons, reasons, missing, few } = data;
  if (!purchases.length) return null;
  const fund = purchases.some((p) => p.fund_pct != null);
  return (
    <section>
      <h2>
        What your trades teach you <Help id="lessons" />
      </h2>
      <ul className="points">
        {lessons.map((l) => (
          <li key={l}>{l}</li>
        ))}
      </ul>
      {few && <p className="fine">{purchases.length} purchases are few. Luck can still explain all of this.</p>}
      {reasons.length > 0 && (
        <div className="scroll" tabIndex={0} role="region" aria-label="How each reason to buy did">
          <table className="ledger">
            <thead>
              <tr>
                <th scope="col">Why you bought</th>
                <th scope="col">Purchases</th>
                <th scope="col">Gain</th>
                {fund && <th scope="col">Same money in the fund</th>}
              </tr>
            </thead>
            <tbody>
              {reasons.map((r) => (
                <tr key={r.why ?? "none"}>
                  <th scope="row" className="full-name">
                    {said(r.why)}
                  </th>
                  <td>{r.count}</td>
                  <td>
                    <Change value={r.gain_pct} digits={1} />
                  </td>
                  {fund && <td>{r.fund_pct == null ? "-" : percent(r.fund_pct, 1, true)}</td>}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <details>
        <summary>Every purchase next to the fund</summary>
        <div className="scroll" tabIndex={0} role="region" aria-label="Every purchase">
          <table className="ledger">
            <thead>
              <tr>
                <th scope="col">Bought</th>
                <th scope="col">Day</th>
                <th scope="col">Paid</th>
                <th scope="col">Gain</th>
                {fund && <th scope="col">Same money in the fund</th>}
                <th scope="col">Why</th>
              </tr>
            </thead>
            <tbody>
              {purchases.map((p) => (
                <tr key={p.id}>
                  <th scope="row">
                    <Link to={`/company/${p.symbol}`}>
                      <strong>{p.symbol}</strong>
                    </Link>{" "}
                    {p.held ? "" : "sold"}
                  </th>
                  <td>{day(p.day)}</td>
                  <td>{dollars(p.paid)}</td>
                  <td>
                    <Change value={p.gain_pct} digits={1} />
                  </td>
                  {fund && <td>{p.fund_pct == null ? "-" : percent(p.fund_pct, 1, true)}</td>}
                  <td>{said(p.why)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
      {missing.length > 0 && <p className="fine">Left out, because there are no prices: {missing.join(", ")}.</p>}
    </section>
  );
}
