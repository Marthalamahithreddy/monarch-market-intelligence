import { Link } from "react-router-dom";
import { Help } from "./Help";

/** A way to what is new in each company's reports, from the lists the reader already has. Funds file no such reports. */
export function ReportChanges({ symbols }: { symbols: string[] }) {
  if (!symbols.length) return null;
  return (
    <section>
      <h2>
        What changed in their reports <Help id="changes" />
      </h2>
      <p className="fine">Pick a company to see only what is new in its latest annual and quarterly reports.</p>
      <p className="actions">
        {symbols.map((s) => (
          <Link key={s} to={`/changes/${s}`} aria-label={`What changed in the reports of ${s}`}>
            {s}
          </Link>
        ))}
      </p>
    </section>
  );
}
