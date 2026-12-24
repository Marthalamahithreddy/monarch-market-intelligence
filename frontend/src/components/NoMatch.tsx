import { useEffect, useState } from "react";
import type { Filters, Row } from "../lib/api";
import { active, matching } from "../lib/filters";

const SETTLE = 600; // so that it does not flash up while a number is being typed

/** Pops up when the filters leave nothing, and offers the ones whose removal helps most. */
export function NoMatch({ rows, filters, onChange }: { rows: Row[]; filters: Filters; onChange: (filters: Filters) => void }) {
  const [shown, setShown] = useState(false);
  useEffect(() => {
    const timer = setTimeout(() => setShown(true), SETTLE);
    return () => {
      clearTimeout(timer);
      setShown(false); // different filters that still match nothing are worth saying again
    };
  }, [filters]);

  const on = active(filters);
  const ways = on
    .map((filter) => ({ ...filter, count: matching(rows, filter.without).length }))
    .filter((way) => way.count > 0)
    .sort((a, b) => b.count - a.count)
    .slice(0, 2);
  return (
    <div className="toast-place" role="status">
      {shown && (
        <div className="toast">
          <div>
            <strong>No company matches {on.length === 1 ? "this filter" : `these ${on.length} filters`}</strong>
            <button type="button" className="link" onClick={() => setShown(false)}>
              Close
            </button>
          </div>
          <p>
            {ways.length > 0 ? "Remove one to see companies again:" : "Removing any one of them is not enough. Widen a range, or start again."}
          </p>
          <div>
            {ways.map((way) => (
              <button key={way.key} type="button" onClick={() => onChange(way.without)}>
                {way.label}: {way.value} <small>shows {way.count}</small>
              </button>
            ))}
            <button type="button" onClick={() => onChange({ ...filters, sectors: [], ranges: {} })}>
              Clear all
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
