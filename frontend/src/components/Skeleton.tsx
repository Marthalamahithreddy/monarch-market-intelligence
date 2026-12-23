import type { ReactNode } from "react";

/** Stands in for text that is on its way. The words inside only give it the right size. */
export function Ghost({ children }: { children: ReactNode }) {
  return (
    <span className="ghost" aria-hidden="true">
      {children}
    </span>
  );
}

/** Rows of a list or table that is on its way. */
export function GhostRows({ count = 8 }: { count?: number }) {
  return (
    <div className="ghost-rows" aria-hidden="true">
      {Array.from({ length: count }, (_, i) => (
        <div key={i}>
          <i style={{ width: `${[62, 48, 74, 55, 40, 67][i % 6]}%` }} />
          <i />
          <i />
          <i />
        </div>
      ))}
    </div>
  );
}

/** A page whose heading is known before its data has loaded. */
export function Waiting({ heading, note, children }: { heading: string; note: string; children?: ReactNode }) {
  return (
    <>
      <header className="page-head">
        <h1>{heading}</h1>
        <p role="status">{note}</p>
      </header>
      {children ?? <GhostRows />}
    </>
  );
}
