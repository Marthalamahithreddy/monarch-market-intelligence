import { type KeyboardEvent, type PointerEvent, useEffect, useRef, useState } from "react";
import { fromHsv, type Hsv, readHex, toHsv } from "../theme/color";

const clamp = (v: number) => Math.min(1, Math.max(0, v));

/** Hue around the wheel, strength from the middle outwards. It knows nothing about themes: a colour in, a colour out. */
export function ColorWheel({ value, onChange }: { value: string; onChange: (hex: string) => void }) {
  // Kept as hue, strength and brightness, because a grey has lost its hue and would send the thumb to red.
  const [hsv, setHsv] = useState<Hsv>(() => toHsv(value));
  const [text, setText] = useState(value);
  const wheel = useRef<HTMLDivElement>(null);
  const frame = useRef(0);
  const own = useRef(value);

  useEffect(() => {
    if (value === own.current) return; // it came from here
    own.current = value;
    setHsv(toHsv(value));
    setText(value);
  }, [value]);
  useEffect(() => () => cancelAnimationFrame(frame.current), []);

  function pick(next: Hsv) {
    const hex = fromHsv(next);
    setHsv(next);
    setText(hex);
    own.current = hex;
    // A pointer can report more often than the screen draws.
    cancelAnimationFrame(frame.current);
    frame.current = requestAnimationFrame(() => onChange(hex));
  }
  function point(e: PointerEvent) {
    const { left, top, width } = wheel.current!.getBoundingClientRect();
    const [x, y] = [(e.clientX - left) / (width / 2) - 1, 1 - (e.clientY - top) / (width / 2)];
    // A colour picked from the default ink or from black should be visible at once.
    pick({ h: ((Math.atan2(y, x) * 180) / Math.PI + 360) % 360, s: clamp(Math.hypot(x, y)), v: hsv.v < 0.25 ? 0.8 : hsv.v });
  }
  function press(e: KeyboardEvent) {
    const by = e.shiftKey ? 5 : 1;
    const moves: Record<string, Partial<Hsv>> = {
      ArrowRight: { h: (hsv.h + 2 * by) % 360 },
      ArrowLeft: { h: (hsv.h - 2 * by + 360) % 360 },
      ArrowUp: { s: clamp(hsv.s + 0.02 * by) },
      ArrowDown: { s: clamp(hsv.s - 0.02 * by) },
    };
    if (!moves[e.key]) return;
    e.preventDefault();
    pick({ ...hsv, ...moves[e.key] });
  }

  const angle = (hsv.h * Math.PI) / 180;
  const typed = readHex(text);
  return (
    <>
      <div
        ref={wheel}
        className="wheel"
        onPointerDown={(e) => {
          e.currentTarget.setPointerCapture(e.pointerId);
          point(e);
        }}
        onPointerMove={(e) => e.currentTarget.hasPointerCapture(e.pointerId) && point(e)}
      >
        <div
          className="wheel-thumb"
          tabIndex={0}
          role="slider"
          aria-label="Colour wheel. Left and right change the hue, up and down its strength"
          aria-valuemin={0}
          aria-valuemax={360}
          aria-valuenow={Math.round(hsv.h)}
          aria-valuetext={`Hue ${Math.round(hsv.h)} degrees, strength ${Math.round(hsv.s * 100)}%`}
          onKeyDown={press}
          style={{
            left: `${50 + 50 * hsv.s * Math.cos(angle)}%`,
            top: `${50 - 50 * hsv.s * Math.sin(angle)}%`,
            background: fromHsv(hsv),
          }}
        />
      </div>
      <div className="picker-side">
        <label>
          Brightness
          <input
            type="range"
            min={5}
            max={100}
            value={Math.round(hsv.v * 100)}
            onChange={(e) => pick({ ...hsv, v: Number(e.target.value) / 100 })}
          />
        </label>
        <label>
          HEX code
          <input
            type="text"
            value={text}
            maxLength={7}
            spellCheck={false}
            autoComplete="off"
            aria-invalid={!typed}
            onChange={(e) => {
              setText(e.target.value);
              const hex = readHex(e.target.value);
              // Three digits may be the start of six, so they only count once the field is left.
              if (hex && e.target.value.replace("#", "").length === 6) {
                own.current = hex;
                setHsv(toHsv(hex));
                onChange(hex);
              }
            }}
            onBlur={() => {
              if (!typed) return;
              own.current = typed;
              setText(typed);
              setHsv(toHsv(typed));
              if (typed !== value) onChange(typed);
            }}
          />
        </label>
        {!typed && (
          <p className="error" role="alert">
            Enter six letters or digits from 0 to F, such as #1b64be.
          </p>
        )}
      </div>
    </>
  );
}
