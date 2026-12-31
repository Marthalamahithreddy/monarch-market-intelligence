import { useState } from "react";
import { Link } from "react-router-dom";
import { type Investor, type InvestorReport, useApi } from "../lib/api";
import { compact, day, percent } from "../lib/format";
import { Failed, Loading } from "./Bits";
import { Help } from "./Help";

const list = new Intl.ListFormat("en-US");

/** How many more or fewer shares, in words. null means that it could not be told for certain. */
export function sharesChange(change: number | null): string {
  if (change == null) return "Not known";
  if (change === 0) return "No change";
  if (change >= 100) return `${(1 + change / 100).toFixed(1)} times as many`;
  return `${percent(Math.abs(change))} ${change > 0 ? "more" : "fewer"}`;
}

const small = (part: number) => (part < 0.05 ? "under 0.1%" : percent(part));

function Report({ id }: { id: string }) {
  const { data, error, reload } = useApi<InvestorReport>(`/investors/${id}`);
  if (error) return <Failed message={error} retry={reload} />;
  if (!data) return <Loading>Reading the report from the SEC. The first time takes a few seconds.</Loading>;
  const { yours, gone } = data;
  return (
    <>
      <p className="prose">
        {data.name}, known for {data.known_for}, held {compact(data.value, "$")} in {data.count} US-listed{" "}
        {data.count === 1 ? "stock" : "stocks and funds"} on <strong>{day(data.date)}</strong>.{" "}
        <a href={data.url} target="_blank" rel="noreferrer">
          Reported {day(data.filed)}
        </a>
        {data.late && <strong className="error"> No newer report has come since.</strong>}
      </p>
      {yours.length > 0 && (
        <p className="prose">
          Also in your portfolio:{" "}
          {yours.map((y, i) => (
            <span key={y.symbol}>
              {i > 0 && ", "}
              <Link to={`/company/${y.symbol}`}>{y.symbol}</Link> ({small(y.part)} of theirs)
            </span>
          ))}
        </p>
      )}
      <div className="scroll" tabIndex={0} role="region" aria-label={`Largest holdings of ${data.name}`}>
        <table className="ledger narrow">
          <thead>
            <tr>
              <th scope="col">Largest holdings</th>
              <th scope="col">Part of the total</th>
              <th scope="col">Value</th>
              {data.before && <th scope="col">Shares since {day(data.before)}</th>}
            </tr>
          </thead>
          <tbody>
            {data.top.map((r, i) => (
              <tr key={i}>
                <th scope="row" title={r.name}>
                  {r.symbol ? (
                    <Link to={`/company/${r.symbol}`}>
                      <strong>{r.symbol}</strong> {r.name}
                    </Link>
                  ) : (
                    r.name
                  )}
                </th>
                <td>{percent(r.part)}</td>
                <td>{compact(r.value, "$")}</td>
                {data.before && <td>{r.new ? "New" : sharesChange(r.change ?? null)}</td>}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="fine">
        {gone.length > 0 &&
          `No longer listed: ${list.format([
            ...gone.map((g) => g.name),
            ...(data.gone_count > gone.length ? [`${data.gone_count - gone.length} more`] : []),
          ])}. `}
        This is how it was on {day(data.date)}, and it may have been sold since. Cash, options, bonds, bets on falling prices and most
        foreign listings are not included. A large investor's reasons and risks are not yours, so this is not a list to copy.
      </p>
    </>
  );
}

/** Ten well-known investors. A report is only loaded once its name is pressed. */
export function BigInvestors() {
  const { data } = useApi<Investor[]>("/investors", true);
  const [open, setOpen] = useState<string | null>(null);
  if (!data) return null;
  return (
    <section className="investors">
      <h2>Big investors <Help id="big-investors" /></h2>
      <p className="prose">What ten well-known investors held at the end of the last quarter. Press a name.</p>
      <div className="names" role="group" aria-label="Investors">
        {data.map((i) => (
          <button
            key={i.id}
            type="button"
            aria-pressed={open === i.id}
            title={`Known for ${i.known_for}`}
            onClick={() => setOpen(open === i.id ? null : i.id)}
          >
            {i.name}
          </button>
        ))}
      </div>
      {open && <Report key={open} id={open} />}
    </section>
  );
}
