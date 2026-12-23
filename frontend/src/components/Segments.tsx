import type { CSSProperties } from "react";

/** Pick one of a few options. `options` maps each value to its label. */
export function Segments<T extends string>({
  label,
  options,
  value,
  onChange,
}: {
  label: string;
  options: Record<T, string>;
  value: T;
  onChange: (value: T) => void;
}) {
  const keys = Object.keys(options) as T[];
  return (
    <div
      className="segments"
      role="group"
      aria-label={label}
      style={{ "--n": keys.length, "--i": keys.indexOf(value) } as CSSProperties}
    >
      {keys.map((key) => (
        <button key={key} type="button" aria-pressed={key === value} onClick={() => onChange(key)}>
          {options[key]}
        </button>
      ))}
    </div>
  );
}
