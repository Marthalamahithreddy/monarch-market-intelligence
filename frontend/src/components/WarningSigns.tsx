import { useState } from "react";
import { type Signs, useApi } from "../lib/api";
import { day } from "../lib/format";
import { Failed, Loading } from "./Bits";
import { Help } from "./Help";

export function Sign({ sign }: { sign: Signs["signs"][number] }) {
  return (
    <li className={sign.good || sign.settled ? "settled" : undefined}>
      <time dateTime={sign.filed}>{day(sign.filed)}</time>
      <div>
        <h3>
          <a href={sign.url} target="_blank" rel="noreferrer">
            {sign.title}
          </a>
        </h3>
        {sign.words && <blockquote>{sign.words}</blockquote>}
        {sign.settled && (
          <p>
            <a href={sign.settled.url} target="_blank" rel="noreferrer">
              {sign.settled.text}
            </a>{" "}
            on {day(sign.settled.date)}.
          </p>
        )}
      </div>
    </li>
  );
}

/** Serious events a company had to disclose. It must never suggest that a company without any is safe. */
export function WarningSigns({ symbol }: { symbol: string }) {
  const { data, error, reload } = useApi<Signs>(`/company/${symbol}/signs`);
  const [older, setOlder] = useState(false);
  const recent = data?.signs.filter((s) => s.filed >= data.year!) ?? [];
  const rest = (data?.signs.length ?? 0) - recent.length;
  const shown = older ? data!.signs : recent;
  return (
    <section>
      <h2 data-part="Warning signs">Warning signs <Help id="warning-signs" /></h2>
      {error ? (
        <Failed message={error} retry={reload} />
      ) : !data ? (
        <Loading>Checking its SEC filings.</Loading>
      ) : !data.covered ? (
        <p className="prose">These signs come from reports that US companies file. {symbol} does not file them, so it could not be checked.</p>
      ) : (
        <>
          {recent.length === 0 && <p className="prose">None of these five signs found in the last 12 months.</p>}
          {shown.length > 0 && (
            <ul className="signs">
              {shown.map((s) => (
                <Sign key={s.id} sign={s} />
              ))}
            </ul>
          )}
          {rest > 0 && !older && (
            <p className="actions">
              <button type="button" onClick={() => setOlder(true)}>
                Show {rest} older sign{rest === 1 ? "" : "s"}
              </button>
            </p>
          )}
          <p className="fine">
            MMI looks for five: past results withdrawn, a late report, a stock exchange problem, an auditor resigning, and an auditor's doubt
            that the company can stay in business. Finding none does not make a stock safe.
            {!data.complete && " Its latest annual report could not be read, so that last sign was not checked."}
          </p>
        </>
      )}
    </section>
  );
}
