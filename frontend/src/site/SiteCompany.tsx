import { useEffect, useMemo } from "react";
import { Link, useParams } from "react-router-dom";
import { Failed, Loading } from "../components/Bits";
import { Dividends } from "../components/Dividends";
import { InsiderBuying } from "../components/InsiderBuying";
import { Numbers } from "../components/Numbers";
import { SectionBar } from "../components/SectionBar";
import { WarningSigns } from "../components/WarningSigns";
import { type Insiders, useApi } from "../lib/api";
import { remember } from "../lib/recent";
import { type Listed, readSymbol } from "../lib/site";
import { TradingView } from "./TradingView";

const HEIGHT = "clamp(20rem, calc(100dvh - 18rem), 28rem)";

function Chart({ symbol, chart }: { symbol: string; chart: string }) {
  const options = useMemo(
    () => ({
      symbols: [[symbol, `${chart}|12M`]],
      chartType: "area",
      lineWidth: 2,
      dateRanges: ["1d|1", "1m|30", "3m|60", "12m|1D", "60m|1W", "all|1M"],
      changeMode: "price-and-percent",
      scalePosition: "right",
      hideSymbolLogo: true,
      autosize: true,
      valuesTracking: "1",
    }),
    [symbol, chart],
  );
  return (
    <section data-part="Price">
      <TradingView
        kind="symbol-overview"
        options={options}
        height={HEIGHT}
        link={`https://www.tradingview.com/symbols/${encodeURIComponent(chart.replace(":", "-"))}/`}
        label={`${symbol} chart`}
        when="delayed"
      />
    </section>
  );
}

/** Everything its SEC filings say, under TradingView's price chart. */
function Inside({ symbol, name }: Listed) {
  const insiders = useApi<Insiders>(`/company/${symbol}/insiders`);
  return (
    <>
      <WarningSigns symbol={symbol} />
      <Dividends symbol={symbol} profile={{ name }} />
      <InsiderBuying {...insiders} />
      <Numbers symbol={symbol} currency="USD" />
    </>
  );
}

export function SiteCompany() {
  const { symbol, chart } = readSymbol(useParams().symbol ?? "");
  const { data, error, reload } = useApi<Listed[]>("/companies");
  const company = data?.find((c) => c.symbol === symbol);
  const name = company?.name ?? symbol;
  useEffect(() => {
    document.title = `${name} | MMI`;
    if (company) remember({ symbol, name });
  }, [company, name, symbol]);
  if (error) return <Failed message={error} retry={reload} />;
  if (!data) return <Loading>Loading the company.</Loading>;
  return (
    <>
      <header className="page-head company-head">
        <div>
          <h1>{name}</h1>
          {company && (
            <p className="ticker">
              {symbol}, {company.sector} <span className="exchange">{company.exchange}</span>
            </p>
          )}
        </div>
      </header>
      {company ? (
        <>
          <p className="actions">
            <Link to={`/changes/${symbol}`}>See what changed in its reports</Link>
            <Link to={`/compare?tickers=${symbol}`}>Compare with others</Link>
          </p>
          <SectionBar />
        </>
      ) : (
        <p className="notice">
          Only the price is here: this website holds the accounts of {data.length} companies. <Link to="/get">The live app</Link> covers
          every US-listed company.
        </p>
      )}
      <Chart symbol={symbol} chart={company ? `${company.exchange.toUpperCase()}:${symbol.replace("-", ".")}` : chart} />
      {company && <Inside key={symbol} {...company} />}
    </>
  );
}
