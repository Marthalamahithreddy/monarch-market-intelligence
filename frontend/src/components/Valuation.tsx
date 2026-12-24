import { useMemo } from "react";
import type { Financials } from "../lib/api";
import { number } from "../lib/format";
import { Help } from "./Help";
import { LineChart, type Series } from "./LineChart";

const times = (v: number) => `${number(v, 1)}x`;

/** What investors paid for its profit and its sales over the years. */
export function Valuation({ points }: { points: Financials["valuation"] }) {
  const [pe, sales] = useMemo(() => {
    const line = (name: string, key: "pe" | "ev_sales"): Series[] => [
      { name, color: "--main-line", points: points.map((v) => ({ date: v.date, value: v[key] })) },
    ];
    return [line("P/E", "pe"), line("EV/sales", "ev_sales")];
  }, [points]);
  const has = (s: Series[]) => s[0].points.some((p) => p.value != null);
  if (!has(pe) && !has(sales)) return null;
  return (
    <section>
      <h2 data-part="Valuation">What investors paid for it <Help id="valuation" /></h2>
      <div className="pair">
        {has(pe) && <LineChart label="Price to earnings" series={pe} format={times} height={200} />}
        {has(sales) && <LineChart label="Company value to sales" series={sales} format={times} height={200} />}
      </div>
      <p className="fine">
        Each point uses only reports already published on that date: the last four quarters for price to earnings, and the last full
        year for sales. Company value here means shares plus debt minus cash.
      </p>
    </section>
  );
}
