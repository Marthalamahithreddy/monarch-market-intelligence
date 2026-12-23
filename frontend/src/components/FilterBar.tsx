import { type ReactNode, useId, useRef, useState } from "react";
import type { Filters, Row } from "../lib/api";
import {
  active,
  describe,
  FIELDS,
  type Field,
  isEmpty,
  matching,
  type Range,
  rangeOf,
  sameRange,
  withRange,
} from "../lib/filters";

const companies = (n: number) => `${n} ${n === 1 ? "company" : "companies"}`;

/** A filter's button and the panel it opens. The browser closes the panel on Escape or a press elsewhere. */
function Chip({
  label,
  value,
  disabled,
  children,
}: {
  label: string;
  value: string | null;
  disabled?: boolean;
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

  return (
    <>
      <button
        ref={button}
        type="button"
        className={value ? "chip on" : "chip"}
        popoverTarget={id}
        aria-expanded={open}
        disabled={disabled}
      >
        {label}
        {value && <b>{value}</b>}
      </button>
      <div
        ref={panel}
        id={id}
        popover="auto"
        className="filter-panel"
        role="dialog"
        aria-label={`Filter by ${label.toLowerCase()}`}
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
    </>
  );
}

/** One answer, with how many companies it would leave. */
function Option({ label, on, count, onPress }: { label: string; on: boolean; count: number | null; onPress: () => void }) {
  return (
    <button type="button" className={count === 0 && !on ? "option none" : "option"} aria-pressed={on} onClick={onPress}>
      <span>{label}</span>
      {count !== null && (
        <small>
          {count}
          <span className="hidden"> {count === 1 ? "company" : "companies"}</span>
        </small>
      )}
    </button>
  );
}

type Draft = { min: string; max: string };

function RangePanel({
  field,
  filters,
  rows,
  onChange,
}: {
  field: Field;
  filters: Filters;
  rows: Row[] | null;
  onChange: (filters: Filters) => void;
}) {
  const range = rangeOf(field, filters);
  // What is being typed. It wins over the address, which follows a moment later, until an answer above is pressed.
  const [draft, setDraft] = useState<Draft | null>(null);
  const typed = draft ?? { min: `${range.min ?? ""}`, max: `${range.max ?? ""}` };
  const read = (text: string) => (text.trim() === "" || !Number.isFinite(Number(text)) ? null : Number(text));
  const crossed = (min: number | null, max: number | null) => min !== null && max !== null && min > max;
  const count = (next: Range) => rows && matching(rows, withRange(field, filters, next)).length;

  function type(change: Partial<Draft>) {
    const next = { ...typed, ...change };
    const wanted = { min: read(next.min), max: read(next.max) };
    setDraft(next);
    if (!crossed(wanted.min, wanted.max)) onChange(withRange(field, filters, wanted));
  }
  const input = (side: "min" | "max", name: string) => (
    <label>
      <span>{name}</span>
      <span className="unit">
        {field.before}
        <input
          type="number"
          step="any"
          inputMode={field.key === "change_pct" || field.key.startsWith("vs_") ? undefined : "decimal"}
          placeholder="Any"
          value={typed[side]}
          onChange={(e) => type({ [side]: e.target.value })}
        />
        {field.after}
      </span>
    </label>
  );
  const left = count(range);

  return (
    <>
      <p className="fine">{field.help}</p>
      <div className="options">
        {field.steps.map((s) => {
          const on = sameRange(s, range);
          return (
            <Option
              key={s.label}
              label={s.label}
              on={on}
              count={count(s)}
              onPress={() => {
                setDraft(null);
                onChange(withRange(field, filters, on ? { min: null, max: null } : { min: s.min, max: s.max }));
              }}
            />
          );
        })}
      </div>
      <div className="own-range" role="group" aria-label="Your own range">
        {input("min", "From")}
        {input("max", "To")}
      </div>
      <p className="fine" role="status">
        {crossed(read(typed.min), read(typed.max)) ? (
          <span className="error">"From" has to be smaller than "To".</span>
        ) : left === 0 ? (
          <span className="error">No company matches.</span>
        ) : (
          left !== null && `${companies(left)} ${left === 1 ? "matches" : "match"}`
        )}
      </p>
    </>
  );
}

export function FilterBar({
  rows,
  filters,
  onChange,
}: {
  /** null while prices load */
  rows: Row[] | null;
  filters: Filters;
  onChange: (filters: Filters) => void;
}) {
  const on = active(filters);
  const { sectors } = filters;
  const names = [...new Set(rows?.map((r) => r.sector))].sort();
  const found = rows && on.length > 0 ? matching(rows, filters).length : null;
  return (
    <div className="filter-bar" role="group" aria-label="Filters">
      <div className="chip-row">
        <Chip label="Sector" value={on.find((a) => a.key === "sector")?.value ?? null} disabled={!rows}>
          {() => (
            <>
              <p className="fine">Choose one or more.</p>
              <div className="options one">
                {names.map((name) => (
                  <Option
                    key={name}
                    label={name}
                    on={sectors.includes(name)}
                    count={rows && matching(rows, { ...filters, sectors: [name] }).length}
                    onPress={() =>
                      onChange({
                        ...filters,
                        sectors: sectors.includes(name) ? sectors.filter((s) => s !== name) : [...sectors, name],
                      })
                    }
                  />
                ))}
              </div>
            </>
          )}
        </Chip>
        {FIELDS.map((field) => {
          const range = rangeOf(field, filters);
          return (
            <Chip key={field.key} label={field.label} value={isEmpty(range) ? null : describe(field, range)}>
              {() => <RangePanel field={field} filters={filters} rows={rows} onChange={onChange} />}
            </Chip>
          );
        })}
      </div>
      <p role="status" className="found">
        {found !== null && (
          <>
            <strong>{found}</strong> of {rows!.length} companies
          </>
        )}
      </p>
      {on.length > 0 && (
        <button type="button" className="link" onClick={() => onChange({ sectors: [], ranges: {} })}>
          Clear filters
        </button>
      )}
    </div>
  );
}
