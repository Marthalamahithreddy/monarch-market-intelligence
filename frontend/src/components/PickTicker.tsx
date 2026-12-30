import { type KeyboardEvent, useEffect, useId, useRef, useState } from "react";
import { request } from "../lib/api";
import type { Company } from "../lib/recent";

type Found = { for: string; items: Company[]; more: boolean };
const STEP = 50;
const ask = (text: string, limit: number, signal?: AbortSignal) =>
  request<Omit<Found, "for">>(`/tickers?q=${encodeURIComponent(text)}&limit=${limit}`, { signal });
const plain = (text: string) => text.trim().toUpperCase().replace(".", "-");

/** A box for one ticker. Opened, it lists every US stock and fund; typing a name or ticker narrows it down. */
export function PickTicker({ value, onChange }: { value: string; onChange: (symbol: string) => void }) {
  const [open, setOpen] = useState(false);
  /** What was typed since the box was opened. Null means nothing yet, so the whole list is shown. */
  const [typed, setTyped] = useState<string | null>(null);
  const [limit, setLimit] = useState(STEP);
  const [found, setFound] = useState<Found>();
  const [active, setActive] = useState(-1);
  /** The text in the box now, for an answer that comes later. */
  const latest = useRef(value);
  const list = useRef<HTMLUListElement>(null);
  const id = useId();
  const asked = typed?.trim() ?? "";
  const current = found?.for === asked ? found : undefined;
  const items = found?.items ?? [];

  useEffect(() => {
    if (!open) return;
    const abort = new AbortController();
    const timer = setTimeout(
      () =>
        ask(asked, limit, abort.signal)
          .then((answer) => setFound({ for: asked, ...answer }))
          .catch(() => {}), // the box still takes a ticker typed in full
      asked ? 150 : 0,
    );
    return () => {
      clearTimeout(timer);
      abort.abort();
    };
  }, [open, asked, limit]);

  function start() {
    setTyped(null);
    setLimit(STEP);
    setActive(-1);
    setOpen(true);
  }
  function choose(symbol: string) {
    onChange(symbol);
    setOpen(false);
  }
  /** Leaving the box after typing a name takes the best match, unless a whole ticker was typed. */
  function leave() {
    if (open && asked && current?.items.length && !current.items[0].alike && !current.items.some((c) => c.symbol === plain(asked))) {
      onChange(current.items[0].symbol);
    }
    setOpen(false);
  }
  /** Enter chooses, and the next Enter sends the form. A whole ticker needs only one. */
  function enter(e: KeyboardEvent) {
    const pick = current?.items[active]?.symbol;
    if (pick) {
      if (pick !== plain(value)) e.preventDefault();
      return choose(pick);
    }
    if (!asked || current) return setOpen(false);
    // The matches for this text have not arrived yet.
    e.preventDefault();
    latest.current = value;
    ask(asked, 1)
      .then(({ items: [best] }) => best && latest.current === value && choose(best.symbol))
      .catch(() => {});
  }
  function move(by: number) {
    if (!items.length) return;
    const next = (active + by + items.length) % items.length;
    setActive(next);
    list.current?.children[next]?.scrollIntoView({ block: "nearest" });
  }

  return (
    <div className="search pick">
      <label htmlFor={id}>Ticker</label>
      <input
        id={id}
        type="text"
        role="combobox"
        aria-expanded={open}
        aria-controls={`${id}-list`}
        aria-activedescendant={open && active >= 0 ? `${id}-${active}` : undefined}
        aria-autocomplete="list"
        value={value}
        placeholder="Name or ticker"
        required
        autoComplete="off"
        autoCapitalize="characters"
        spellCheck={false}
        onFocus={(e) => {
          e.target.select();
          start();
        }}
        onClick={() => !open && start()}
        onChange={(e) => {
          latest.current = e.target.value;
          onChange(e.target.value);
          setTyped(e.target.value);
          setLimit(STEP);
          setActive(e.target.value.trim() ? 0 : -1);
          setOpen(true);
        }}
        onBlur={leave}
        onKeyDown={(e) => {
          if (e.key === "Escape") setOpen(false);
          if (e.key === "ArrowDown" || e.key === "ArrowUp") {
            e.preventDefault();
            if (open) move(e.key === "ArrowDown" ? 1 : -1);
            else start();
          }
          if (e.key === "Enter" && open) enter(e);
        }}
      />
      {open && found && (
        <div className="hits" onMouseDown={(e) => e.preventDefault()}>
          {items[0]?.alike && <p>Nothing called {found.for}. Did you mean:</p>}
          {items.length ? (
            <ul
              ref={list}
              role="listbox"
              id={`${id}-list`}
              aria-label="Stocks and funds"
              onScroll={({ currentTarget: box }) => {
                const near = box.scrollHeight - box.scrollTop - box.clientHeight < 300;
                if (near && current?.more && items.length === limit) setLimit(limit + 2 * STEP);
              }}
            >
              {items.map((c, i) => (
                <li
                  key={c.symbol}
                  id={`${id}-${i}`}
                  role="option"
                  aria-selected={i === active}
                  onMouseMove={() => i !== active && setActive(i)}
                  onClick={() => choose(c.symbol)}
                >
                  <strong>{c.symbol}</strong> <span>{c.name}</span>
                </li>
              ))}
            </ul>
          ) : (
            <p>No US stock or fund by that name.</p>
          )}
        </div>
      )}
    </div>
  );
}
