import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Failed, Loading } from "../components/Bits";
import { GoalCheck } from "../components/GoalCheck";
import { Help } from "../components/Help";
import { RealSwitch, TakenOff } from "../components/Inflation";
import { count, dollars, Gain } from "../components/Owned";
import { useApi, type YearReport as Data } from "../lib/api";
import { isShare } from "../lib/assets";
import { day } from "../lib/format";

type Full = Extract<Data, { gain: number }>;

function Sales({ data }: { data: Full }) {
  const { sales, realised, retirement, inflation } = data;
  if (!sales.length) return null;
  const several = new Set(sales.map((s) => s.account)).size > 1;
  return (
    <section>
      <h2>What you sold</h2>
      <dl className="facts">
        <div>
          <dt>Gain on shares held over a year</dt>
          <dd>
            <Gain value={realised.long} />
          </dd>
        </div>
        <div>
          <dt>Gain on shares held a year or less</dt>
          <dd>
            <Gain value={realised.short} />
          </dd>
        </div>
        {retirement != null && (
          <div>
            <dt>In retirement accounts, apart</dt>
            <dd>
              <Gain value={retirement} />
            </dd>
          </div>
        )}
      </dl>
      <div className="scroll" tabIndex={0} role="region" aria-label="Sales">
        <table className="ledger narrow">
          <thead>
            <tr>
              <th scope="col">Date</th>
              <th scope="col">Sold</th>
              {several && <th scope="col">Account</th>}
              <th scope="col">Shares</th>
              <th scope="col">You got</th>
              <th scope="col">Over a year</th>
              <th scope="col">A year or less</th>
            </tr>
          </thead>
          <tbody>
            {sales.map((s, i) => (
              <tr key={i}>
                <th scope="row">{day(s.day)}</th>
                <td>
                  <strong>{isShare(s.symbol) ? s.symbol : s.name}</strong>
                </td>
                {several && <td>{s.account}</td>}
                <td>{count(s.shares)}</td>
                <td>{dollars(s.value)}</td>
                <td>{s.long ? <Gain value={s.long} /> : ""}</td>
                <td>{s.short ? <Gain value={s.short} /> : ""}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="fine">The oldest shares count as sold first, in each account by itself. Fees are taken off.{inflation && " Sales are in plain dollars, because tax takes no notice of inflation."}</p>
    </section>
  );
}

function Report({ data, goals }: { data: Full; goals: boolean }) {
  const { market, year, inflation } = data;
  const when = data.over ? `in ${year}` : `so far in ${year}`;
  const facts: [string, number][] = [
    [`Value when ${year} began`, data.start],
    ["You bought for", data.bought],
    ["You sold for", data.sold],
    ["Dividends, included in the gain", data.dividends],
    ["Trading fees, taken off", data.fees],
    [data.over ? `Value when ${year} ended` : "Value now", data.end],
  ];
  return (
    <>
      <section>
        <h2 className="verdict">
          {inflation ? "After inflation, you" : "You"} {data.gain < 0 ? "lost" : "gained"} {dollars(Math.abs(data.gain))} {when}.
        </h2>
        {market?.gain != null && (
          <p className="prose">
            The same money, on the same days, would have {market.gain < 0 ? "lost" : "gained"} {dollars(Math.abs(market.gain))} in{" "}
            {market.name}{inflation && ", also after inflation"}.
          </p>
        )}
        {inflation && (
          <TakenOff by={inflation} during={when} money={data.over ? `the money of ${day(data.until)}` : "today's money"} />
        )}
        {data.note && <p className="notice">{data.note}</p>}
        <dl className="facts year-facts">
          {facts.map(([name, value]) => (
            <div key={name}>
              <dt>{name}</dt>
              <dd>{dollars(value)}</dd>
            </div>
          ))}
        </dl>
      </section>
      <section>
        <h2>What it came from</h2>
        <div className="scroll" tabIndex={0} role="region" aria-label="Gain of each holding">
          <table className="ledger narrow">
            <thead>
              <tr>
                <th scope="col">Name</th>
                <th scope="col">Start</th>
                <th scope="col">End</th>
                <th scope="col">Dividends</th>
                <th scope="col">{inflation ? "Gain after inflation" : "Gain"}</th>
              </tr>
            </thead>
            <tbody>
              {data.holdings.map((h) => (
                <tr key={h.symbol}>
                  <th scope="row">
                    {isShare(h.symbol) ? (
                      <Link to={`/company/${h.symbol}`}>
                        <strong>{h.symbol}</strong> {h.name}
                      </Link>
                    ) : (
                      <strong>{h.name}</strong>
                    )}
                  </th>
                  <td>{dollars(h.start)}</td>
                  <td>{dollars(h.end)}</td>
                  <td>{dollars(h.dividends)}</td>
                  <td>
                    <Gain value={h.gain} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
      <Sales data={data} />
      {goals && <GoalCheck />}
      <p className="fine">
        {!data.over && `Up to ${day(data.until)}. `}Worked out from the trades you entered, before tax. This is not a tax form: a broker can count a dividend in another year, and use
        another cost for your shares. For your tax return, use the forms your broker sends. Cash and other things you typed in are left out.
      </p>
    </>
  );
}

/** One calendar year, made to be printed on a page of its own. */
export function Year({ real, setReal }: { real: boolean; setReal: (to: boolean) => void }) {
  const [search, setSearch] = useSearchParams();
  const scope = search.get("in") ?? "all";
  const of = search.get("of");
  const { data: fresh, error, reload } = useApi<Data>(
    `/portfolio/year?in=${encodeURIComponent(scope)}${of ? `&of=${encodeURIComponent(of)}` : ""}${real ? "&real=true" : ""}`,
  );
  const [data, setData] = useState<Data>();
  useEffect(() => {
    if (fresh) setData(fresh);
  }, [fresh]);
  const shown = data?.year;
  useEffect(() => {
    document.title = shown ? `Your ${shown} | MMI` : "Your year | MMI";
  }, [shown]);
  return (
    <div className="year-paper">
      <h2 className="year-title">
        Your {shown ?? "year"} <Help id="your-year" />
      </h2>
      {error ? (
        <Failed message={error} retry={reload} />
      ) : !data ? (
        <Loading>Adding up your year.</Loading>
      ) : !("gain" in data) ? (
        <p>
          There are no trades to add up yet. <Link to="/portfolio?view=trades">Add your trades</Link>
        </p>
      ) : (
        <>
          <div className="against year-tools">
            <label className="showing">
              Year
              <select
                value={data.year}
                onChange={(e) => {
                  const to = new URLSearchParams(search);
                  to.set("of", e.target.value);
                  setSearch(to, { replace: true });
                }}
              >
                {data.years.map((y) => (
                  <option key={y}>{y}</option>
                ))}
              </select>
            </label>
            <RealSwitch real={real} onChange={setReal} />
            <button type="button" onClick={() => print()}>
              Print or save as PDF
            </button>
          </div>
          <Report data={data} goals={!data.over && scope === "all"} />
        </>
      )}
    </div>
  );
}
