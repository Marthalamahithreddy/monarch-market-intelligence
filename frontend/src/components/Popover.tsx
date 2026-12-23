import { type ReactNode, useId, useRef, useState } from "react";
import { createPortal } from "react-dom";

/** A button and the panel it opens. The browser closes the panel on Escape or a press elsewhere. */
export function Popover({
  className,
  label,
  name,
  disabled,
  apart = false,
  children,
}: {
  className: string;
  label: ReactNode;
  /** What the panel is for, read out by screen readers. */
  name: string;
  disabled?: boolean;
  /** Puts the panel at the end of the page, so that a button inside a heading does not make its panel part of it. */
  apart?: boolean;
  children: () => ReactNode;
}) {
  const id = useId();
  const button = useRef<HTMLButtonElement>(null);
  const panel = useRef<HTMLDivElement>(null);
  const [open, setOpen] = useState(false);

  function place() {
    const { left, bottom } = button.current!.getBoundingClientRect();
    const { clientWidth } = document.documentElement;
    const width = 23 * Number.parseFloat(getComputedStyle(document.documentElement).fontSize);
    panel.current!.style.left = `${Math.max(16, Math.min(left, clientWidth - width - 16)) + scrollX}px`;
    panel.current!.style.top = `${bottom + scrollY + 6}px`;
  }

  const inside = (
    <div
      ref={panel}
      id={id}
      popover="auto"
      className="filter-panel"
      role="dialog"
      aria-label={name}
      onBeforeToggle={(e) => {
        if (e.newState === "open") place();
        setOpen(e.newState === "open");
      }}
    >
      {open && children()}
      {open && (
        <button type="button" className="panel-close" popoverTarget={id} popoverTargetAction="hide">
          Done
        </button>
      )}
    </div>
  );
  return (
    <>
      <button
        ref={button}
        type="button"
        className={className}
        aria-label={apart ? name : undefined}
        popoverTarget={id}
        aria-expanded={open}
        disabled={disabled}
      >
        {label}
      </button>
      {apart ? createPortal(inside, document.body) : inside}
    </>
  );
}
