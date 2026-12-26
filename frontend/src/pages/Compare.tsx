import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Change, Failed, Loading } from "../components/Bits";
import { Search } from "../components/Search";
import { AllYears, YearBars, yearsOf } from "../components/YearBars";
import { type Compared, type Line, SITE, useApi } from "../lib/api";
import { compact, day, LINES, lineValue, money, number } from "../lib/format";
import { Help } from "../components/Help";

const MAX = 5;
const LATEST: Line[] = [
  "revenue",
  "revenue_growth",
  "gross_margin",
  "operating_margin",
  "net_margin",
  "free_cash_flow",
  "return_on_equity",
  "debt",
];

export function Compare() {
  const [params, setParams] = useSearchParams();
  const tickers = (params.get("tickers") ?? "").split(",").filter(Boolean).slice(0, MAX);
  const path = tickers.length ? `/compare?${tickers.map((t) => `tickers=${encodeURIComponent(t)}`).join("&")}` : null;
  const { data, error, loading, reload } = useApi<Compared[]>(path);
  const show = (list: string[]) => setParams(list.length ? { tickers: list.join(",") } : {});
  useEffect(() => {
    document.title = "Compare companies | MMI";
  }, []);
  const [all, setAll] = useState(true);
  const good = data?.filter((c) => !c.error) ?? [];

  return (
    <>
      <header className="page-head">
        <h1>Compare companies <Help id="compare" /></h1>
        <p>Put up to five side by side, using each one's latest annual report.</p>
      </header>
      <div className="picker">
        {tickers.map((t) => (
          <button key={t} type="button" aria-label={`Remove ${t}`} onClick={() => show(tickers.filter((x) => x !== t))}>
            {t} <span aria-hidden="true">×</span>
          </button>
        ))}
        {tickers.length < MAX && (
          <Search
            label="Add a company"
            placeholder="Add a company"
            onPick={(s) => !tickers.includes(s) && show([...tickers, s])}
          />
        )}
      </div>
      {!tickers.length && (
        <p className="notice">
          Add a company above, or{" "}
          <button type="button" className="link" onClick={() => show(["NVDA", "MSFT", "AAPL", "AMZN", "META"])}>
            compare five big tech companies
          </button>
          .
        </p>
      )}
      {error && <Failed message={error} retry={reload} />}
      {loading && <Loading>Reading annual reports for {tickers.join(", ")}.</Loading>}
      {data
        ?.filter((c) => c.error)
        .map((c) => (
          <Failed key={c.symbol} message={c.error!} />
        ))}
      {good.length > 0 && (
        <>
          <div className="scroll" tabIndex={0} role="region" aria-label="Comparison">
            <table className="ledger">
              <thead>
                <tr>
                  <th scope="col">Company</th>
                  {good.map((c) => (
                    <th key={c.symbol} scope="col">
                      <Link to={`/company/${c.symbol}`}>{c.symbol}</Link>
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {!SITE && (
                  <>
                    <tr>
                      <th scope="row">Price</th>
                      {good.map((c) => (
                        <td key={c.symbol}>{money(c.price)}</td>
                      ))}
                    </tr>
                    <tr>
                      <th scope="row">Today</th>
                      {good.map((c) => (
                        <td key={c.symbol}>
                          <Change value={c.change_pct} />
                        </td>
                      ))}
                    </tr>
                    <tr>
                      <th scope="row">Company value</th>
                      {good.map((c) => (
                        <td key={c.symbol}>{compact(c.market_cap, "$")}</td>
                      ))}
                    </tr>
                    <tr>
                      <th scope="row">Price to earnings</th>
                      {good.map((c) => (
                        <td key={c.symbol}>{number(c.pe, 1)}</td>
                      ))}
                    </tr>
                  </>
                )}
                <tr>
                  <th scope="row">Year ending</th>
                  {good.map((c) => (
                    <td key={c.symbol}>{day(c.annual.at(-1)!.period_end, "month")}</td>
                  ))}
                </tr>
                {LATEST.map((line) => (
                  <tr key={line}>
                    <th scope="row">{LINES[line].label}</th>
                    {good.map((c) => {
                      const year = c.annual.at(-1)!;
                      const url = year.sources[line];
                      const text = lineValue(line, year[line]);
                      return (
                        <td key={c.symbol}>
                          {url && year[line] != null ? (
                            <a href={url} target="_blank" rel="noreferrer">
                              {text}
                            </a>
                          ) : (
                            text
                          )}
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="fine">Statement figures are in each company's reporting currency.</p>
          <AllYears
            all={all}
            most={Math.max(...good.map((c) => yearsOf(c, true).length))}
            shown={Math.max(...good.map((c) => c.annual.length))}
            onChange={setAll}
          />
          {(["revenue", "operating_margin"] as Line[]).map((line) => (
            <section key={line}>
              <h2>{LINES[line].label} by year</h2>
              <div className="bar-grid">
                {good.map((c) => (
                  <div key={c.symbol}>
                    <h3>{c.name}</h3>
                    <YearBars line={line} years={yearsOf(c, all)} />
                  </div>
                ))}
              </div>
              <p className="fine">Each chart has its own scale.</p>
            </section>
          ))}
        </>
      )}
    </>
  );
}
