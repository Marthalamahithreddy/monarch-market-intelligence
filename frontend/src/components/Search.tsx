import { useEffect, useId, useState } from "react";
import { request } from "../lib/api";

type Hit = { symbol: string; name: string };

export function Search({
  label,
  placeholder,
  onPick,
}: {
  label: string;
  placeholder: string;
  onPick: (symbol: string) => void;
}) {
  const [text, setText] = useState("");
  const [hits, setHits] = useState<Hit[]>([]);
  const [active, setActive] = useState(0);
  const [open, setOpen] = useState(false);
  const id = useId();

  useEffect(() => {
    if (!text.trim()) {
      setHits([]);
      return;
    }
    const abort = new AbortController();
    const timer = setTimeout(() => {
      request<Hit[]>(`/search?q=${encodeURIComponent(text.trim())}`, { signal: abort.signal })
        .then((found) => {
          setHits(found);
          setActive(0);
        })
        .catch(() => {});
    }, 150);
    return () => {
      clearTimeout(timer);
      abort.abort();
    };
  }, [text]);

  function pick(symbol: string) {
    setText("");
    setHits([]);
    setOpen(false);
    onPick(symbol);
  }

  const showing = open && hits.length > 0;
  return (
    <form
      className="search"
      role="search"
      onSubmit={(e) => {
        e.preventDefault();
        const typed = text.trim().toUpperCase();
        const choice = hits[active]?.symbol ?? (/^[A-Z][A-Z0-9.-]{0,9}$/.test(typed) ? typed : null);
        if (choice) pick(choice);
      }}
    >
      <input
        type="text"
        role="combobox"
        aria-label={label}
        aria-expanded={showing}
        aria-controls={id}
        aria-activedescendant={showing ? `${id}-${active}` : undefined}
        aria-autocomplete="list"
        autoComplete="off"
        spellCheck={false}
        placeholder={placeholder}
        value={text}
        onChange={(e) => {
          setText(e.target.value);
          setOpen(true);
        }}
        onFocus={() => setOpen(true)}
        onBlur={() => setOpen(false)}
        onKeyDown={(e) => {
          if (e.key === "Escape") setOpen(false);
          if ((e.key === "ArrowDown" || e.key === "ArrowUp") && hits.length) {
            e.preventDefault();
            setActive((i) => (i + (e.key === "ArrowDown" ? 1 : hits.length - 1)) % hits.length);
          }
        }}
      />
      {showing && (
        <ul role="listbox" id={id}>
          {hits.map((hit, i) => (
            <li
              key={hit.symbol}
              id={`${id}-${i}`}
              role="option"
              aria-selected={i === active}
              onMouseEnter={() => setActive(i)}
              onMouseDown={(e) => {
                e.preventDefault();
                pick(hit.symbol);
              }}
            >
              <strong>{hit.symbol}</strong> <span>{hit.name}</span>
            </li>
          ))}
        </ul>
      )}
    </form>
  );
}
