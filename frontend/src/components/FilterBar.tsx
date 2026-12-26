import { type ReactNode, useState } from "react";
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
import { Popover } from "./Popover";
import { Segments } from "./Segments";

const SCOPES = { sp500: "S&P 500", all: "All US", every: "All sizes" };
const FULL = { sp500: "The S&P 500", all: "US-listed companies worth over $50 million", every: "All US-listed companies, also those under $50 million" };

const companies = (n: number) => `${n} ${n === 1 ? "company" : "companies"}`;

/** A filter's button and its panel. */
function Chip({ label, value, disabled, children }: { label: string; value: string | null; disabled?: boolean; children: () => ReactNode }) {
  return (
    <Popover
      className={value ? "chip on" : "chip"}
      name={`Filter by ${label.toLowerCase()}`}
      disabled={disabled}
      label={
        <>
          {label}
          {value && <b>{value}</b>}
        </>
      }
    >
      {children}
    </Popover>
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
      <Segments label="Companies" options={SCOPES} names={FULL} value={filters.scope ?? "sp500"} onChange={(scope) => onChange({ ...filters, scope })} />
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
            <strong>{found.toLocaleString("en-US")}</strong> of {rows!.length.toLocaleString("en-US")} companies
          </>
        )}
      </p>
      {on.length > 0 && (
        <button type="button" className="link" onClick={() => onChange({ ...filters, sectors: [], ranges: {} })}>
          Clear filters
        </button>
      )}
    </div>
  );
}
