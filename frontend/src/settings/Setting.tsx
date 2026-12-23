import { type ReactNode, useId } from "react";
import { Segments } from "../components/Segments";
import type { Preferences } from "../theme/preferences";
import { update, useTheme } from "../theme/theme";

/** One line of the settings page: what it is, and the control. */
export function Setting({ title, hint, wide, children }: { title: string; hint?: string; wide?: boolean; children: ReactNode }) {
  return (
    <div className={wide ? "setting wide" : "setting"}>
      <div>
        <h3>{title}</h3>
        {hint && <p className="fine">{hint}</p>}
      </div>
      {children}
    </div>
  );
}

type Choice = { [K in keyof Preferences]: Preferences[K] extends string ? K : never }[keyof Preferences];

/** A preference with a few answers. The type makes sure that every answer has a label. */
export function Choose<K extends Choice>({
  of,
  title,
  hint,
  options,
}: {
  of: K;
  title: string;
  hint?: string;
  options: Record<Preferences[K] & string, string>;
}) {
  const value = useTheme().preferences[of] as Preferences[K] & string;
  return (
    <Setting title={title} hint={hint}>
      <Segments label={title} options={options} value={value} onChange={(next) => update({ [of]: next })} />
    </Setting>
  );
}

export function Switch({
  title,
  hint,
  on,
  disabled,
  onChange,
}: {
  title: string;
  hint?: string;
  on: boolean;
  disabled?: boolean;
  onChange: (on: boolean) => void;
}) {
  const id = useId();
  return (
    <div className="setting">
      <label htmlFor={id}>
        <h3>{title}</h3>
        {hint && <p className="fine">{hint}</p>}
      </label>
      <input
        id={id}
        type="checkbox"
        role="switch"
        className="switch"
        checked={on}
        disabled={disabled}
        onChange={(e) => onChange(e.target.checked)}
      />
    </div>
  );
}
