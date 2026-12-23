import type { ReactNode } from "react";
import { moment, percent } from "../lib/format";

export function Change({ value, digits = 2 }: { value: number | null | undefined; digits?: number }) {
  const side = value == null || Number(value.toFixed(digits)) === 0 ? "flat" : value > 0 ? "up" : "down";
  return <span className={`change ${side}`}>{percent(value, digits, true)}</span>;
}

/** When a price is from, and where. Says so plainly when it is out of date. */
export function PriceAge({ time, source, old }: { time?: number | null; source?: string | null; old?: boolean }) {
  if (!time) return null;
  return (
    <span className="fine">
      {old && <strong className="error">Out of date. </strong>}
      Price from {moment(time)}
      {source && `, ${source}`}
    </span>
  );
}

export function Loading({ children }: { children: ReactNode }) {
  return (
    <p className="waiting" role="status">
      <span className="spots" aria-hidden="true">
        <i />
        <i />
        <i />
      </span>
      {children}
    </p>
  );
}

export function Failed({ message, retry }: { message: string; retry?: () => void }) {
  return (
    <div className="notice failed" role="alert">
      <p>{message}</p>
      {retry && (
        <button type="button" onClick={retry}>
          Try again
        </button>
      )}
    </div>
  );
}
