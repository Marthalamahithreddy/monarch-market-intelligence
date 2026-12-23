import { useEffect, useId, useRef, useState } from "react";
import { request } from "../lib/api";
import { Icon } from "./Icons";
import { type Company, forget, recent } from "../lib/recent";

type Page = { to: string; full: string; words?: string[] };
type Item = { key: string; company?: Company; page?: Page; kind?: string };
const find = (text: string, signal?: AbortSignal) =>
  request<Company[]>(`/search?q=${encodeURIComponent(text)}`, { signal });
const EXPLAINED = 3;
const SHORTCUT = /Mac|iPhone|iPad/.test(navigator.platform) ? "⌘K" : "Ctrl K";

export function Search({
  label,
  placeholder,
  pages,
  guide = [],
  onPick,
  onPage,
}: {
  label: string;
  placeholder: string;
  /** Makes this the app's main search: it also finds pages, lists recent companies and has a shortcut. */
  pages?: readonly Page[];
  /** Parts of the guide. They come last, so that they never stand between a ticker and its company. */
  guide?: readonly Page[];
  onPick: (symbol: string) => void;
  onPage?: (to: string) => void;
}) {
  const [text, setText] = useState("");
  /** `for` is the text these were found with, so old results are never taken for new ones. */
  const [found, setFound] = useState<{ for: string; companies: Company[] }>({ for: "", companies: [] });
  const [lately, setLately] = useState<Company[]>([]);
  const [active, setActive] = useState(0);
  const [open, setOpen] = useState(false);
  const id = useId();
  const input = useRef<HTMLInputElement>(null);
  const main = pages !== undefined;
  const typed = text.trim();

  useEffect(() => {
    if (!main) return;
    const jump = (e: KeyboardEvent) => {
      const command = (e.metaKey || e.ctrlKey) && !e.altKey && e.key.toLowerCase() === "k";
      const typing = (e.target as HTMLElement).closest?.("input, select, textarea");
      const slash = e.key === "/" && !typing && !e.metaKey && !e.ctrlKey && !e.altKey;
      if (!command && !slash) return;
      e.preventDefault();
      input.current?.focus();
      input.current?.select();
    };
    document.addEventListener("keydown", jump);
    return () => document.removeEventListener("keydown", jump);
  }, [main]);

  useEffect(() => {
    if (!typed) return;
    const abort = new AbortController();
    const timer = setTimeout(() => {
      find(typed, abort.signal)
        .then((companies) => {
          setFound({ for: typed, companies });
          setActive(0);
        })
        .catch(() => {});
    }, 150);
    return () => {
      clearTimeout(timer);
      abort.abort();
    };
  }, [typed]);

  const matching = typed.length > 1 ? (pages ?? []).filter((p) => p.full.toLowerCase().includes(typed.toLowerCase())) : [];
  const says = (text: string) => text.toLowerCase().includes(typed.toLowerCase());
  const explained = typed.length > 2 ? guide.filter((g) => says(g.full) || g.words?.some(says)).slice(0, EXPLAINED) : [];
  const companies = typed ? found.companies : lately;
  const items: Item[] = [
    ...matching.map((page) => ({ key: page.to, page })),
    ...companies.map((company) => ({ key: company.symbol, company })),
    ...explained.map((page) => ({ key: page.to, page, kind: "Guide" })),
  ];

  function choose(item: Item) {
    setText("");
    setFound({ for: "", companies: [] });
    setOpen(false);
    if (item.page) onPage?.(item.page.to);
    else onPick(item.company!.symbol);
    if (main) input.current?.blur();
  }

  async function submit() {
    if (!typed || found.for === typed || matching.length) {
      const item = items[active];
      if (item && open) return choose(item);
    } else {
      // Enter was pressed before the results for this text arrived.
      const [first] = await find(typed).catch(() => []);
      if (input.current?.value.trim() !== typed) return;
      if (first) return choose({ key: first.symbol, company: first });
    }
    const ticker = typed.toUpperCase();
    if (/^[A-Z][A-Z0-9.-]{0,9}$/.test(ticker)) choose({ key: ticker, company: { symbol: ticker, name: "" } });
  }

  const showing = open && items.length > 0;
  return (
    <form
      className="search"
      role="search"
      data-tip={main ? `${label} (${SHORTCUT})` : undefined}
      onSubmit={(e) => {
        e.preventDefault();
        submit();
      }}
    >
      <input
        ref={input}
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
          setActive(0);
          setOpen(true);
        }}
        onFocus={() => {
          if (main) setLately(recent());
          setActive(0);
          setOpen(true);
        }}
        onBlur={() => setOpen(false)}
        onKeyDown={(e) => {
          if (e.key === "Escape") setOpen(false);
          if ((e.key === "ArrowDown" || e.key === "ArrowUp") && items.length) {
            e.preventDefault();
            setOpen(true);
            setActive((i) => (i + (e.key === "ArrowDown" ? 1 : items.length - 1)) % items.length);
          }
        }}
      />
      {main && !text && <kbd aria-hidden="true">{SHORTCUT}</kbd>}
      {main && <Icon name="search" />}
      {showing && (
        <div className="hits" onMouseDown={(e) => e.preventDefault()}>
          {!typed && (
            <p>
              Opened lately
              <button
                type="button"
                className="link"
                tabIndex={-1}
                onClick={() => {
                  forget();
                  setLately([]);
                }}
              >
                Clear
              </button>
            </p>
          )}
          <ul role="listbox" id={id} aria-label={typed ? "Results" : "Opened lately"}>
            {items.map((item, i) => (
              <li
                key={item.key}
                id={`${id}-${i}`}
                role="option"
                aria-selected={i === active}
                onMouseEnter={() => setActive(i)}
                onClick={() => choose(item)}
              >
                {item.page ? (
                  <>
                    <strong>{item.page.full}</strong> <span>{item.kind ?? "Page"}</span>
                  </>
                ) : (
                  <>
                    <strong>{item.company!.symbol}</strong> <span>{item.company!.name}</span>
                  </>
                )}
              </li>
            ))}
          </ul>
        </div>
      )}
    </form>
  );
}
