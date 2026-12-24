import { type ReactNode, useState } from "react";

/** The technical part, closed at first. Charts cannot be drawn while hidden, so it is only made when opened. */
export function More({ children }: { children: ReactNode }) {
  const [open, setOpen] = useState(false);
  return (
    <details className="more" onToggle={(e) => e.target === e.currentTarget && setOpen(e.currentTarget.open)}>
      <summary>Details</summary>
      {open && children}
    </details>
  );
}
