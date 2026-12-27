import type { CSSProperties } from "react";

/** Pick one of a few options. `options` maps each value to its label. */
export function Segments<T extends string>({
  label,
  options,
  value,
  onChange,
  names,
  numbers,
}: {
  label: string;
  options: Record<T, string>;
  value: T;
  onChange: (value: T) => void;
  /** In full, for labels that are shortened. */
  names?: Record<T, string>;
  /** The keys 1 to 9 choose here too. One place on a page at most. */
  numbers?: boolean;
}) {
  const keys = Object.keys(options) as T[];
  return (
    <div
      className="segments"
      role="group"
      aria-label={label}
      data-numbers={numbers}
      style={{ "--n": keys.length, "--i": keys.indexOf(value) } as CSSProperties}
    >
      {keys.map((key) => (
        <button key={key} type="button" aria-label={names?.[key]} title={names?.[key]} aria-pressed={key === value} onClick={() => onChange(key)}>
          {options[key]}
        </button>
      ))}
    </div>
  );
}
