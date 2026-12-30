import { useEffect, useId, useRef, useState } from "react";
import type { Action } from "../lib/actions";
import { request } from "../lib/api";
import { isTaken } from "../lib/keys";
import { Icon } from "./Icons";
import { type Company, forget, recent } from "../lib/recent";
import { useTheme } from "../theme/theme";

type Page = { to: string; full: string; words?: string[]; kind?: string };
type Item = { key: string; company?: Company; page?: Page; action?: Action };
const find = (text: string, signal?: AbortSignal) =>
  request<Company[]>(`/search?q=${encodeURIComponent(text)}`, { signal });
const EXPLAINED = 3;
const TICKER = /^([A-Z]{1,5}|[A-Z0-9]{1,8}[.-][A-Z]{1,4})$/;
const SHORTCUT = /Mac|iPhone|iPad/.test(navigator.platform) ? "⌘K" : "Ctrl K";

export function Search({
  label,
  placeholder,
  pages,
  guide = [],
  actions,
  onPick,
  onPage,
  onAction,
}: {
  label: string;
  placeholder: string;
  /** Makes this the app's main search: it also finds pages, lists recent companies and has a shortcut. */
  pages?: readonly Page[];
  /** Parts of the guide. They come last, so that they never stand between a ticker and its company. */
  guide?: readonly Page[];
  /** What can be done from here, for what was typed. */
  actions?: (typed: string) => Action[];
  onPick: (symbol: string) => void;
  onPage?: (to: string) => void;
  onAction?: (action: Action) => void;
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
  const slashes = useTheme().preferences.keys === "on";

  useEffect(() => {
    if (!main) return;
    const jump = (e: KeyboardEvent) => {
      const command = (e.metaKey || e.ctrlKey) && !e.altKey && e.key.toLowerCase() === "k";
      const slash = slashes && e.key === "/" && !isTaken(e);
      if (!command && !slash) return;
      e.preventDefault();
      input.current?.focus();
      input.current?.select();
    };
    document.addEventListener("keydown", jump);
    return () => document.removeEventListener("keydown", jump);
  }, [main, slashes]);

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
  const possible = actions?.(typed) ?? [];
  /** Some symbols are words, such as HIDE and DISK. In small letters, one means what can be done. */
  const meant = possible.some((a) => a.full.toLowerCase().split(" ")[0] === typed);
  /** Otherwise a symbol typed in full means its company. What can be done comes before what only sounds alike. */
  function order(companies: Company[]): Item[] {
    const exact = companies[0]?.symbol === typed.toUpperCase() && !meant ? 1 : 0;
    const found = companies.map((company) => ({ key: company.symbol, company }));
    return [
      ...matching.map((page) => ({ key: page.to, page })),
      ...found.slice(0, exact),
      ...possible.map((action) => ({ key: `do ${action.id}`, action })),
      ...found.slice(exact),
    ];
  }
  // Some tickers are in no list, such as those of other countries. Only what looks like one is offered.
  const ticker = typed.toUpperCase();
  const asTicker = found.for === typed && (!found.companies.length || found.companies[0].alike) && TICKER.test(ticker);
  const items: Item[] = [
    ...order(typed ? found.companies : lately),
    ...(asTicker ? [{ key: ticker, company: { symbol: ticker, name: "Look for this ticker" } }] : []),
    ...explained.map((page) => ({ key: page.to, page: { ...page, kind: "Guide" } })),
  ];

  function choose(item: Item) {
    setText("");
    setFound({ for: "", companies: [] });
    setOpen(false);
    if (item.action) onAction?.(item.action);
    else if (item.page) onPage?.(item.page.to);
    else onPick(item.company!.symbol);
    if (main) input.current?.blur();
  }

  async function submit() {
    if (!typed || found.for === typed || matching.length) {
      const item = items[active];
      if (item && open) return choose(item);
    } else {
      // Enter was pressed before the results for this text arrived.
      const [first] = order(await find(typed).catch(() => []));
      if (input.current?.value.trim() !== typed) return;
      if (first) return choose(first);
      setOpen(true);
    }
  }

  /** The answer has arrived, and no company fits. */
  const nothing = typed !== "" && found.for === typed && !found.companies.length;
  const guesses = found.for === typed && !!found.companies[0]?.alike;
  const showing = open && (items.length > 0 || nothing);
  return (
    <form
      className="search"
      role="search"
      aria-label={label}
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
          if (e.key === "Escape") {
            setOpen(false);
            // A second Escape leaves the box, so the shortcuts work again
            if (main && !showing) {
              setText("");
              e.currentTarget.blur();
            }
          }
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
          {guesses && <p>Nothing called {typed}. Did you mean:</p>}
          {nothing && <p>No US company or fund is called {typed}. Try another part of its name.</p>}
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
                {item.page || item.action ? (
                  <>
                    <strong>{(item.page ?? item.action)!.full}</strong> <span>{(item.page ?? item.action)!.kind ?? "Page"}</span>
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
