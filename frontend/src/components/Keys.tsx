import { useEffect, useRef } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { SITE } from "../lib/api";
import { GO, isTaken, onShowKeys } from "../lib/keys";
import { useTheme } from "../theme/theme";

const SOON = 1500; // milliseconds between G and the letter
const MAC = /Mac|iPhone|iPad/.test(navigator.platform);

/** Listens for shortcuts on every page, and shows them all on ?. */
export function Keys() {
  const box = useRef<HTMLDialogElement>(null);
  const on = useTheme().preferences.keys === "on";
  const navigate = useNavigate();
  const { pathname, search } = useLocation();
  // Kept outside the listener, so that a page that arrives between two key presses loses neither.
  const here = useRef("");
  here.current = pathname + search;
  const since = useRef(-SOON);

  useEffect(() => onShowKeys(() => box.current?.open || box.current?.showModal()), []);
  useEffect(() => {
    if (!on) return;
    const press = (e: KeyboardEvent) => {
      if (isTaken(e) || e.repeat) return;
      if (e.key === "?") {
        if (box.current?.open) box.current.close();
        else if (!document.querySelector("dialog[open]")) box.current?.showModal();
        return;
      }
      if (document.querySelector("dialog[open]")) return;
      const key = e.key.toLowerCase();
      const place = e.timeStamp - since.current < SOON && GO.find((p) => p.key === key);
      since.current = !place && key === "g" ? e.timeStamp : -SOON;
      if (place) {
        if (here.current !== place.to) navigate(place.to);
        e.preventDefault();
      } else if (/^[1-9]$/.test(key)) {
        document.querySelectorAll<HTMLElement>("[data-numbers] > :is(a, button)")[Number(key) - 1]?.click();
      }
    };
    document.addEventListener("keydown", press);
    return () => document.removeEventListener("keydown", press);
  }, [on, navigate]);

  return (
    <dialog ref={box} className="leaving shortcuts" aria-labelledby="shortcuts" onClick={(e) => e.target === box.current && box.current.close()}>
      <div>
        <div className="chart-head">
          <h2 id="shortcuts">Keyboard shortcuts</h2>
          <button type="button" onClick={() => box.current?.close()}>
            Close
          </button>
        </div>
        {!on && <p>They are turned off. Turn them on in Settings, under Accessibility. The first one always works.</p>}
        <dl>
          <div>
            <dt>
              <kbd>{MAC ? "⌘" : "Ctrl"}</kbd> <kbd>K</kbd>
            </dt>
            <dd>Find a company, a page or something to do</dd>
          </div>
          <div>
            <dt>
              <kbd>/</kbd>
            </dt>
            <dd>The same</dd>
          </div>
          {!SITE && (
            <div>
              <dt>
                <kbd>1</kbd> to <kbd>9</kbd>
              </dt>
              <dd>Another range on a price chart, or another part of Portfolio and Practice</dd>
            </div>
          )}
          <div>
            <dt>
              <kbd>?</kbd>
            </dt>
            <dd>This list</dd>
          </div>
        </dl>
        <h3>Go to a page: press G, then a letter</h3>
        <dl className="places-to-go">
          {GO.map((p) => (
            <div key={p.key}>
              <dt>
                <kbd>G</kbd> <kbd>{p.key.toUpperCase()}</kbd>
              </dt>
              <dd>{p.name}</dd>
            </div>
          ))}
        </dl>
      </div>
    </dialog>
  );
}
