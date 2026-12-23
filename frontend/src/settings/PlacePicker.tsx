import { useId, useState } from "react";
import { type Face, timeIn } from "../lib/clock";
import { findPlaces, type Place } from "../lib/places";

/** Finds a place by city, state, country or time zone. */
export function PlacePicker({ now, face, onPick }: { now: number; face: Face; onPick: (place: Place) => void }) {
  const [text, setText] = useState("");
  const [active, setActive] = useState(0);
  const [open, setOpen] = useState(false);
  const id = useId();
  const places = open ? findPlaces(text) : [];

  function choose(place: Place | undefined) {
    if (!place) return;
    setText("");
    setOpen(false);
    onPick(place);
  }

  return (
    <form
      className="search places"
      onSubmit={(e) => {
        e.preventDefault();
        choose(places[active]);
      }}
    >
      <input
        type="text"
        role="combobox"
        aria-label="Add a place"
        aria-expanded={places.length > 0}
        aria-controls={id}
        aria-activedescendant={places.length > 0 ? `${id}-${active}` : undefined}
        aria-autocomplete="list"
        autoComplete="off"
        spellCheck={false}
        placeholder="Add a city, state or country"
        value={text}
        onChange={(e) => {
          setText(e.target.value);
          setActive(0);
          setOpen(true);
        }}
        onFocus={() => {
          setActive(0);
          setOpen(true);
        }}
        onBlur={() => setOpen(false)}
        onKeyDown={(e) => {
          if (e.key === "Escape") setOpen(false);
          if ((e.key === "ArrowDown" || e.key === "ArrowUp") && places.length) {
            e.preventDefault();
            setActive((i) => (i + (e.key === "ArrowDown" ? 1 : places.length - 1)) % places.length);
          }
        }}
      />
      {open && (
        <div className="hits" onMouseDown={(e) => e.preventDefault()}>
          {places.length === 0 && <p>No place found. Try a nearby large city.</p>}
          <ul role="listbox" id={id} aria-label="Places">
            {places.map((p, i) => (
              <li
                key={`${p.zone} ${p.name}`}
                id={`${id}-${i}`}
                role="option"
                aria-selected={i === active}
                onMouseEnter={() => setActive(i)}
                onClick={() => choose(p)}
              >
                <span>
                  <strong>{p.name}</strong> {[p.country, p.time].filter(Boolean).join(", ")}
                </span>
                <time>{timeIn(p.zone, now, { ...face, seconds: false })}</time>
              </li>
            ))}
          </ul>
        </div>
      )}
    </form>
  );
}
