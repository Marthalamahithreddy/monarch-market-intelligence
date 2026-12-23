import type { ReactNode } from "react";
import { percent } from "../lib/format";

export function Change({ value, digits = 2 }: { value: number | null | undefined; digits?: number }) {
  const side = value == null || Number(value.toFixed(digits)) === 0 ? "flat" : value > 0 ? "up" : "down";
  return <span className={`change ${side}`}>{percent(value, digits, true)}</span>;
}

export function Loading({ children }: { children: ReactNode }) {
  return (
    <p className="notice" role="status">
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
