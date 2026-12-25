import { type FundCosts as Data, type Holding, useApi } from "../lib/api";
import { money, number, percent } from "../lib/format";
import { Help } from "./Help";
import { dollars } from "./Owned";

const list = new Intl.ListFormat("en-US");
/** Fees are small, so 0.015% must not become 0.02%. */
const fee = (value: number) => `${number(value, 3).replace(/0$/, "")}%`;

/** The yearly fees of the funds someone owns, and what they add up to. */
export function FundCosts({ holdings, scope }: { holdings: Holding[]; scope: string }) {
  const funds = holdings.filter((h) => h.group === "fund");
  const key = funds.map((h) => `${h.symbol} ${h.shares}`).join();
  const { data } = useApi<Data | null>(
    funds.length ? `/portfolio/costs?in=${encodeURIComponent(scope)}&of=${encodeURIComponent(key)}` : null,
  );
  if (!data) return null;
  const { alike, unknown, later } = data;
  return (
    <section>
      <h2>
        What your funds cost <span className="sure not">estimate</span> <Help id="fund-costs" />
      </h2>
      {data.funds.length > 0 && (
        <>
          <p className="prose">
            Your funds take about <strong>{money(data.yearly)} a year</strong>, or {fee(data.fee!)} of the money in them. No bill comes for
            it: the fee is taken out of the fund’s price, a little every day.
          </p>
          <div className="scroll" tabIndex={0} role="region" aria-label="Yearly fee of each fund">
            <table className="ledger narrow">
              <thead>
                <tr>
                  <th scope="col">Fund</th>
                  <th scope="col">You have</th>
                  <th scope="col">Yearly fee</th>
                  <th scope="col">A year</th>
                  {later.map((l) => (
                    <th scope="col" key={l.years}>
                      Over {l.years} years
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {data.funds.map((f) => (
                  <tr key={f.symbol}>
                    <th scope="row">
                      <strong>{f.symbol}</strong> {f.name}
                    </th>
                    <td>{dollars(f.value)}</td>
                    <td>{fee(f.fee)}</td>
                    <td>{money(f.yearly)}</td>
                    {f.later.map((amount, i) => (
                      <td key={later[i].years}>{dollars(amount)}</td>
                    ))}
                  </tr>
                ))}
              </tbody>
              {data.funds.length > 1 && (
                <tfoot>
                  <tr>
                    <th scope="row">Together</th>
                    <td />
                    <td />
                    <td>{money(data.yearly)}</td>
                    {later.map((l) => (
                      <td key={l.years}>{dollars(l.amount)}</td>
                    ))}
                  </tr>
                </tfoot>
              )}
            </table>
          </div>
        </>
      )}
      {alike.length > 0 && (
        <ul className="marks">
          {alike.map(({ funds: [a, b], same }) => (
            <li key={`${a} ${b}`}>
              {same >= 95 ? `${a} and ${b} are almost the same fund` : `${a} and ${b} overlap`}: {percent(same, 0)} of what they hold is
              alike.
            </li>
          ))}
          <li>Owning funds like these together spreads your money less than it seems.</li>
        </ul>
      )}
      <p className="fine">
        {data.funds.length > 0 && (
          <>
            The last two columns say how much less you would have because of the fee, if the fund grew by {percent(data.growth, 0)} a year
            and you added nothing. Fees come from Yahoo Finance and can change.
          </>
        )}
        {unknown.length > 0 && ` The fee of ${list.format(unknown)} is not known.`}
      </p>
    </section>
  );
}
