import { useEffect } from "react";
import { Link, useParams } from "react-router-dom";
import { Change, Failed, Loading } from "../components/Bits";
import { CopyMoved } from "../components/CopyMoved";
import { Dividends } from "../components/Dividends";
import { InsiderBuying } from "../components/InsiderBuying";
import { Numbers } from "../components/Numbers";
import { SectionBar } from "../components/SectionBar";
import { WarningSigns } from "../components/WarningSigns";
import { type Dividends as Paid, type Financials, type Insiders, useApi } from "../lib/api";
import { compact, money } from "../lib/format";
import { remember } from "../lib/recent";
import type { Listed } from "../lib/site";
import { SalesAndProfit } from "./SalesAndProfit";

function PriceLink({ symbol }: { symbol: string }) {
  return (
    <a href={`https://finance.yahoo.com/quote/${encodeURIComponent(symbol)}/`} target="_blank" rel="noreferrer">
      See its price on Yahoo Finance
    </a>
  );
}

/** How the business did, in the place where the app shows the share price. */
function Business({ company: c }: { company: Listed }) {
  const { data, error, reload } = useApi<Financials>(`/company/${c.symbol}/financials`);
  const kept = (100 * c.profit) / c.sales;
  return (
    <section>
      <dl className="facts" data-part="Sales and profit">
        <div>
          <dt>Sales since the year before</dt>
          <dd>
            <Change value={c.sales_growth} digits={1} />
          </dd>
        </div>
        <div>
          <dt>Profit since the year before</dt>
          <dd>{c.profit_growth == null ? "After a loss" : <Change value={c.profit_growth} digits={1} />}</dd>
        </div>
        <div>
          <dt>{kept < 0 ? "Lost on" : "Kept from"} every $100 of sales</dt>
          <dd>{money(Math.abs(kept))}</dd>
        </div>
      </dl>
      {error ? <Failed message={error} retry={reload} /> : data ? <SalesAndProfit years={data.annual} /> : <Loading>Reading annual reports.</Loading>}
    </section>
  );
}

/** Without this, a company with a short record would look as if it paid nothing. */
function ShortRecord({ symbol }: { symbol: string }) {
  const { data } = useApi<Paid>(`/company/${symbol}/dividends`);
  const { data: accounts } = useApi<Financials>(`/company/${symbol}/financials`);
  const paid = accounts?.annual.at(-1)?.dividends_paid;
  if (!data || data.pays || !paid) return null;
  return (
    <section>
      <h2 data-part="Dividends">Dividends</h2>
      <p className="prose">
        It paid its owners {compact(paid, "$")} in dividends in its last financial year. Its filings give too few years in a row to show
        more here.
      </p>
    </section>
  );
}

/** Everything its SEC filings say. */
function Inside({ company }: { company: Listed }) {
  const { symbol, name } = company;
  const insiders = useApi<Insiders>(`/company/${symbol}/insiders`);
  const financials = useApi<Financials>(`/company/${symbol}/financials`);
  return (
    <>
      <Business company={company} />
      <WarningSigns symbol={symbol} />
      <Dividends symbol={symbol} profile={{ name }} />
      <ShortRecord symbol={symbol} />
      <InsiderBuying {...insiders} />
      <Numbers symbol={symbol} currency="USD" of={financials} />
    </>
  );
}

export function SiteCompany() {
  const symbol = (useParams().symbol ?? "").toUpperCase();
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
        <div className="company-name">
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
            <CopyMoved key={symbol} symbol={symbol} name={name} />
            <Link to={`/compare?tickers=${symbol}`}>Compare with others</Link>
            <PriceLink symbol={symbol} />
          </p>
          <SectionBar />
          <Inside key={symbol} company={company} />
        </>
      ) : (
        <>
          <p className="notice">
            {symbol} is not among the {data.length} companies on this website. <Link to="/get">The live app</Link> covers every US-listed
            company.
          </p>
          <p className="actions">
            <Link to="/">See the companies here</Link>
            <PriceLink symbol={symbol} />
          </p>
        </>
      )}
    </>
  );
}
