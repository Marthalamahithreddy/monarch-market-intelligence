import { useEffect, useMemo } from "react";
import { Link } from "react-router-dom";
import { Failed } from "../components/Bits";
import { useApi } from "../lib/api";
import type { Listed } from "../lib/site";
import { TradingView } from "./TradingView";

/** Low enough that the whole map shows without scrolling. */
const HEIGHT = "clamp(22rem, calc(100dvh - 13.5rem), 46rem)";

export function SiteMarket() {
  const { data, error, reload } = useApi<Listed[]>("/companies");
  const sectors = useMemo(() => {
    const out = new Map<string, Listed[]>();
    for (const c of data ?? []) out.set(c.sector, [...(out.get(c.sector) ?? []), c]);
    return [...out];
  }, [data]);
  // The map opens a company here, on this website.
  const map = useMemo(
    () => ({
      dataSource: "SPX500",
      grouping: "sector",
      blockSize: "market_cap_basic",
      blockColor: "change",
      hasTopBar: false,
      isZoomEnabled: true,
      hasSymbolTooltip: true,
      symbolUrl: `${location.origin}${location.pathname}#/company/{tvsymbol}`,
    }),
    [],
  );
  useEffect(() => {
    document.title = "Market map | MMI";
  }, []);
  return (
    <>
      <header className="page-head">
        <h1>The S&amp;P&nbsp;500 at the last close</h1>
        <p>A bigger block is a bigger company. Green rose and red fell on the last full trading day.</p>
      </header>
      <TradingView
        kind="stock-heatmap"
        options={map}
        height={HEIGHT}
        link="https://www.tradingview.com/heatmap/stock/"
        label="Stock heatmap"
        when="end of day"
      />
      <section>
        <h2>Look inside {data?.length ?? 48} companies</h2>
        {error && <Failed message={error} retry={reload} />}
        <div className="sectors">
          {sectors.map(([sector, companies]) => (
            <div key={sector}>
              <h3>{sector}</h3>
              <ul className="plain">
                {companies.map((c) => (
                  <li key={c.symbol}>
                    <Link to={`/company/${c.symbol}`}>{c.name}</Link> <span className="fine">{c.symbol}</span>
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </div>
      </section>
    </>
  );
}
