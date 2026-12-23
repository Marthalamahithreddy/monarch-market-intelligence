import { useApi, type Returns } from "../lib/api";
import { percent } from "../lib/format";
import { Help } from "./Help";

/** One period: two bars on the same scale, growing right for a gain and left for a loss. */
function Period({ label, bars, reach }: { label: string; bars: { name: string; value: number; main?: boolean }[]; reach: [number, number] }) {
  const [low, high] = reach;
  const place = (v: number) => ((v - low) / (high - low)) * 100;
  return (
    <div className="period">
      <h3>{label}</h3>
      {bars.map(({ name, value, main }) => (
        <div key={name} className="period-row">
          <span>{name}</span>
          <strong>{percent(value, 1, true)}</strong>
          <div className="period-track" aria-hidden="true">
            <i
              className={main ? (value < 0 ? "fell" : "rose") : undefined}
              style={{ left: `${place(Math.min(0, value))}%`, width: `${place(Math.max(0, value)) - place(Math.min(0, value))}%` }}
            />
          </div>
        </div>
      ))}
    </div>
  );
}

/** How the stock did next to simply owning the market. Left out when it cannot be worked out. */
export function AgainstMarket({ symbol }: { symbol: string }) {
  const { data } = useApi<Returns>(`/company/${symbol}/returns`);
  const rows = data?.rows ?? [];
  if (!rows.length) return null;
  return (
    <section>
      <h2 data-part="Against the market">Against the S&amp;P 500 <Help id="against-market" /></h2>
      <div className="periods">
        {rows.map((r) => (
          <Period
            key={r.label}
            label={r.label}
            // Each period has its own scale: five years would otherwise flatten this year to nothing.
            reach={[Math.min(0, r.stock, r.market), Math.max(0, r.stock, r.market) || 1]}
            bars={[
              { name: symbol, value: r.stock, main: true },
              { name: "S&P 500", value: r.market },
            ]}
          />
        ))}
      </div>
      <p className="fine">
        With dividends, over the same days. The S&amp;P 500 is measured by {data!.market}. Past returns do not predict future ones.
      </p>
    </section>
  );
}
