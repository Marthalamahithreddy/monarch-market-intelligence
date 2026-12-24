import { useState } from "react";
import { Link } from "react-router-dom";
import { type Holding, type Income as Data, useApi } from "../lib/api";
import { day, money, percent } from "../lib/format";
import { Failed, Loading } from "./Bits";
import { dollars } from "./Owned";
import { Help } from "./Help";

const W = 640;
const H = 170;
const BOTTOM = 22;
const NEXT = 6;
const month = (m: string, style: "short" | "long" = "short") =>
  new Date(`${m}-15T12:00:00Z`).toLocaleDateString("en-US", { timeZone: "UTC", month: style, ...(style === "long" && { year: "numeric" }) });

function Months({ months }: { months: NonNullable<Data>["months"] }) {
  const [hover, setHover] = useState<number | null>(null);
  const top = Math.max(...months.map((m) => m.amount)) || 1;
  const step = W / months.length;
  const bar = Math.min(step - 6, 40);
  const now = hover == null ? null : months[hover];
  return (
    <figure className="bars payments" onPointerLeave={() => setHover(null)}>
      <figcaption>
        <strong>Expected by month</strong>
        <span>{now ? `${now.amount ? money(now.amount) : "Nothing"} in ${month(now.month, "long")}` : "\u00a0"}</span>
      </figcaption>
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Dividends expected each month">
        {months.map((m, i) => {
          const x = i * step + (step - bar) / 2;
          const tall = (m.amount / top) * (H - BOTTOM - 6);
          return (
            <g key={m.month} onPointerEnter={() => setHover(i)}>
              <title>{`${month(m.month, "long")}: ${money(m.amount)}`}</title>
              <rect x={i * step} y={0} width={step} height={H} fill="transparent" />
              {tall > 0 && (
                <rect className={hover == null || hover === i ? "bar" : "bar rest"} x={x} y={H - BOTTOM - tall} width={bar} height={tall} rx={3} />
              )}
              <text x={x + bar / 2} y={H - 5} textAnchor="middle">
                {month(m.month)}
              </text>
            </g>
          );
        })}
        <line x1={0} x2={W} y1={H - BOTTOM} y2={H - BOTTOM} />
      </svg>
    </figure>
  );
}

/** The dividends that the shares owned today should bring over the next year. */
export function Income({ holdings, scope }: { holdings: Holding[]; scope: string }) {
  const key = holdings.map((h) => `${h.symbol} ${h.shares}`).join();
  const { data, error, reload } = useApi<Data>(holdings.length ? `/portfolio/income?in=${encodeURIComponent(scope)}&of=${encodeURIComponent(key)}` : null);
  if (!holdings.length) return null;
  return (
    <section>
      <h2>Your dividends over the next year <span className="sure not">estimate</span> <Help id="income" /></h2>
      {error ? (
        <Failed message={error} retry={reload} />
      ) : !data ? (
        <Loading>Looking up what your shares pay.</Loading>
      ) : !data.payments.length ? (
        <p>{data.failed.length ? `Could not check ${data.failed.join(", ")}.` : "Nothing you own is expected to pay a dividend."}</p>
      ) : (
        <>
          <p className="prose">
            Your shares should bring about <strong>{dollars(data.total)}</strong>, or {dollars(data.total / 12)} a month on average.
            {data.yield != null && ` That is ${percent(data.yield)} of what they are worth.`}
          </p>
          <div className="payout">
            <Months months={data.months} />
            <div>
              <h3>Coming next</h3>
              <ul className="dates">
                {data.payments.slice(0, NEXT).map((p) => (
                  <li key={`${p.symbol} ${p.day}`}>
                    <Link to={`/company/${p.symbol}`}>{p.symbol}</Link>
                    <span>
                      {p.announced ? "" : "about "}
                      {day(p.day)} <span className={p.announced ? "sure" : "sure not"}>{p.announced ? "announced" : "expected"}</span>
                    </span>
                    <strong>{money(p.amount)}</strong>
                  </li>
                ))}
              </ul>
            </div>
          </div>
          <p className="fine">
            An estimate: it repeats the past year’s payments at the newest amount, and leaves out one-off extras. Companies can
            raise, cut or stop a dividend at any time. You must own the shares before the date shown, and the money usually comes a
            few weeks after it. Before tax.
            {data.none.length > 0 && ` No dividend expected from ${data.none.join(", ")}.`}
            {data.failed.length > 0 && ` Could not check ${data.failed.join(", ")}.`}
          </p>
        </>
      )}
    </section>
  );
}
