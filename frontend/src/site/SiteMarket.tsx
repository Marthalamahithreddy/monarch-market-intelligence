import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { Change, Failed, Loading } from "../components/Bits";
import { MarketMap, type Plan } from "../components/MarketMap";
import { useApi } from "../lib/api";
import { compact, day, percent } from "../lib/format";
import type { Listed } from "../lib/site";

/** Made from each company's latest annual report. Sales are called revenue there, and profit net income. */
const ACCOUNTS: Plan<Listed> = {
  bigger: "Bigger cells sell more in a year.",
  size: (c) => c.sales,
  views: {
    sales: {
      label: "Sales",
      means: "Colour is how sales changed in the latest financial year.",
      starts: [2, 8, 15],
      middle: "Little change",
      value: (c) => c.sales_growth,
    },
    profit: {
      label: "Profit",
      means: "Colour is how profit changed in the latest financial year.",
      starts: [5, 15, 30],
      middle: "Little change",
      value: (c) => c.profit_growth,
    },
  },
  tip: (c) => (
    <>
      <span>Year to {day(c.year, "month")}</span>
      <b>
        Sales {compact(c.sales, "$")} {percent(c.sales_growth, 1, true)}
      </b>
      <span>
        Profit {compact(c.profit, "$")} {percent(c.profit_growth, 1, true)}
      </span>
    </>
  ),
};

type Key = "name" | "sales" | "sales_growth" | "profit" | "profit_growth" | "year";
const COLUMNS: { key: Key; label: string; show: (c: Listed) => React.ReactNode }[] = [
  { key: "sales", label: "Sales", show: (c) => compact(c.sales, "$") },
  { key: "sales_growth", label: "Change", show: (c) => <Change value={c.sales_growth} digits={1} /> },
  { key: "profit", label: "Profit", show: (c) => compact(c.profit, "$") },
  { key: "profit_growth", label: "Change", show: (c) => <Change value={c.profit_growth} digits={1} /> },
  { key: "year", label: "Year to", show: (c) => day(c.year, "month") },
];

function Table({ rows }: { rows: Listed[] }) {
  const [sort, setSort] = useState<{ key: Key; down: boolean }>({ key: "sales", down: true });
  const sorted = useMemo(
    () =>
      [...rows].sort((a, b) => {
        const [x, y] = [a[sort.key], b[sort.key]];
        if (x == null || y == null) return x == null ? (y == null ? 0 : 1) : -1; // blanks always last
        const order = typeof x === "string" ? x.localeCompare(String(y)) : x - Number(y);
        return sort.down ? -order : order;
      }),
    [rows, sort],
  );
  const header = (key: Key, label: string) => (
    <th key={key} scope="col" aria-sort={sort.key === key ? (sort.down ? "descending" : "ascending") : "none"}>
      <button type="button" onClick={() => setSort({ key, down: sort.key === key ? !sort.down : key !== "name" })}>
        {label}
        {key.endsWith("growth") && <span className="hidden"> in {key.split("_")[0]}</span>}
      </button>
    </th>
  );
  return (
    <div className="scroll" tabIndex={0} role="region" aria-label="Companies">
      <table className="ledger">
        <thead>
          <tr>
            {header("name", "Company")}
            {COLUMNS.map((c) => header(c.key, c.label))}
          </tr>
        </thead>
        <tbody>
          {sorted.map((c) => (
            <tr key={c.symbol}>
              <th scope="row">
                <Link to={`/company/${c.symbol}`}>
                  <strong>{c.symbol}</strong> {c.name}
                </Link>
              </th>
              {COLUMNS.map((column) => (
                <td key={column.key}>{column.show(c)}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function SiteMarket() {
  const { data, error, reload } = useApi<Listed[]>("/companies");
  const [sector, setSector] = useState<string | null>(null);
  useEffect(() => {
    document.title = "Monarch Market Intelligence (MMI): free US stock research";
  }, []);
  if (error) return <Failed message={error} retry={reload} />;
  if (!data) return <Loading>Loading companies.</Loading>;
  const grew = (key: "sales_growth" | "profit_growth") => data.filter((c) => (c[key] ?? 0) > 0).length;
  return (
    <>
      <header className="page-head">
        <h1>
          {grew("sales_growth")} of {data.length} large US companies grew their sales
        </h1>
        <p>{grew("profit_growth")} grew their profit. From each one's latest annual report to the SEC.</p>
      </header>
      <MarketMap plan={ACCOUNTS} rows={data} matches={null} sector={sector} onSector={setSector} />
      <Table rows={sector ? data.filter((c) => c.sector === sector) : data} />
      <p className="fine">
        Sales are called revenue in a company's accounts, and profit is its net income. <a href="company/">See when each one's debt is due</a>
      </p>
    </>
  );
}
