import { type ReactNode, useEffect, useMemo, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { SITE } from "../lib/api";
import { CHAPTERS, ENTRIES, entry, find, GUIDE_VERSION, index, type Kind, type Numbered } from "../guide/content";
import { calm } from "../theme/theme";

const KINDS: Record<Kind, string> = { real: "Real data", estimate: "Estimate", practice: "Practice money" };

/** What the public website leaves out, because it needs prices of its own or a place to keep yours. */
const LIVE_ONLY = new Set(["market-map", "price-chart", "screener", "valuation", "your-reason", "watchlist", "since-last-look", "overview", "really-own", "spread", "tester", "outlook", "against-market", "drivers", "after-earnings", "price-alerts", "alerts", "add-trades", "falls", "income", "sell-check", "did-selling-help", "practice", "orders", "stop-loss", "starting", "replay", "terminal"]);

/** Marks the words that were searched for. */
function Marked({ children, words }: { children: string; words: string[] }): ReactNode {
  if (!words.length) return children;
  const safe = words.map((w) => w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
  // Splitting on a group keeps the matches, at the odd places.
  return children.split(new RegExp(`(${safe.join("|")})`, "gi")).map((part, i) => (i % 2 ? <mark key={i}>{part}</mark> : part));
}

function Part({ of: e, words }: { of: Numbered; words: string[] }) {
  const said = (text: string) => <Marked words={words}>{text}</Marked>;
  const lines = (list: string[] | undefined, title: string, steps = false) => {
    if (!list) return null;
    const List = steps && list.length > 1 ? "ol" : "ul";
    return (
      <>
        <h4>{title}</h4>
        <List>
          {list.map((line) => (
            <li key={line}>{said(line)}</li>
          ))}
        </List>
      </>
    );
  };
  const start = e.chapter.id === "start" || e.chapter.id === "words";
  const open = SITE && LIVE_ONLY.has(e.id) ? undefined : e.open;
  return (
    <article id={`guide-${e.id}`} tabIndex={-1}>
      <h3>
        <span className="guide-number">{e.number}</span> {said(e.title)}
        {e.kind && <span className={e.kind === "real" ? "sure" : "sure not"}>{KINDS[e.kind]}</span>}
      </h3>
      <p>{said(e.short)}</p>
      {SITE && LIVE_ONLY.has(e.id) && <p className="fine">In the live app, not on this website.</p>}
      {e.why && (
        <>
          <h4>Why it matters</h4>
          <p>{said(e.why)}</p>
        </>
      )}
      {lines(e.how, "How to use it", true)}
      {lines(e.read, start ? "Good to know" : "How to read it")}
      {open && (
        <p className="guide-open">
          <Link to={open.to}>{open.label}</Link>
        </p>
      )}
    </article>
  );
}

/** One long document, like a printed manual: contents, chapters and an index. It prints as a PDF. */
export function Guide() {
  const { id } = useParams();
  const [text, setText] = useState("");
  const box = useRef<HTMLInputElement>(null);
  const words = useMemo(() => text.trim().split(/\s+/).filter((w) => w.length > 1), [text]);
  const found = useMemo(() => (words.length ? find(words.join(" ")) : null), [words]);
  const letters = useMemo(() => {
    const out = new Map<string, ReturnType<typeof index>>();
    for (const line of index()) {
      const letter = /[A-Z]/i.test(line.word[0]) ? line.word[0].toUpperCase() : "0 to 9";
      out.set(letter, [...(out.get(letter) ?? []), line]);
    }
    return [...out];
  }, []);

  useEffect(() => {
    document.title = `${(id && entry(id)?.title) || "Guide"} | MMI`;
    if (!id) return;
    setText("");
    // After the app has moved a newly opened page to its top.
    const frame = requestAnimationFrame(() => {
      const part = document.getElementById(`guide-${id}`);
      part?.scrollIntoView({ behavior: "auto", block: "start" });
      part?.focus({ preventScroll: true });
    });
    return () => cancelAnimationFrame(frame);
  }, [id]);

  const jump = (to: string) => document.getElementById(to)?.scrollIntoView({ behavior: calm() ? "auto" : "smooth", block: "start" });
  const about = (
    <>
      <h1>The MMI guide</h1>
      <p>
        What every part of Monarch Market Intelligence does, why it matters, how to use it, and how to read it. For version{" "}
        {GUIDE_VERSION} and what has been added since.
      </p>
      <p>
        New to investing? Read chapter 1 first. Everywhere in the app, a small ? opens the part of this guide that explains what you
        are looking at.
      </p>
    </>
  );
  return (
    <div className="guide">
      {/* On paper the title comes before the contents. On screen the contents stand beside it. */}
      <div className="guide-cover">{about}</div>
      <div className="guide-tools">
        <input
          ref={box}
          type="search"
          aria-label="Search the guide"
          placeholder="Search the guide, such as dividend or crash"
          value={text}
          onChange={(e) => setText(e.target.value)}
        />
        <button type="button" onClick={() => print()}>
          Print or save as PDF
        </button>
      </div>
      <nav className="guide-contents" aria-label="Contents of the guide">
        <strong>Contents</strong>
        <ol>
          {CHAPTERS.map((c) => (
            <li key={c.id}>
              <button
                type="button"
                className="link"
                onClick={() => {
                  setText("");
                  requestAnimationFrame(() => jump(`chapter-${c.id}`));
                }}
              >
                {c.title}
              </button>
              <ol>
                {ENTRIES.filter((e) => e.chapter === c).map((e) => (
                  <li key={e.id}>
                    <Link to={`/guide/${e.id}`} aria-current={e.id === id ? "location" : undefined}>
                      {e.title}
                    </Link>
                  </li>
                ))}
              </ol>
            </li>
          ))}
          <li>
            <button
              type="button"
              className="link"
              onClick={() => {
                setText("");
                requestAnimationFrame(() => jump("guide-index"));
              }}
            >
              Index from A to Z
            </button>
          </li>
        </ol>
      </nav>
      <div className="guide-paper">
        {found ? (
          <>
            <p role="status" className="guide-found">
              {found.length
                ? `${found.length} ${found.length === 1 ? "part has" : "parts have"} “${text.trim()}”.`
                : `Nothing in the guide has “${text.trim()}”. Try one word, or look through the contents.`}
            </p>
            {found.map((e) => (
              <Part key={e.id} of={e} words={words} />
            ))}
          </>
        ) : (
          <>
            <header>{about}</header>
            {CHAPTERS.map((c, i) => (
              <section key={c.id} id={`chapter-${c.id}`} className="guide-chapter">
                <h2>
                  {i + 1}. {c.title}
                </h2>
                <p className="guide-about">{c.about}</p>
                {ENTRIES.filter((e) => e.chapter === c).map((e) => (
                  <Part key={e.id} of={e} words={[]} />
                ))}
              </section>
            ))}
            <section id="guide-index" className="guide-chapter">
              <h2>Index</h2>
              <div className="guide-index">
                {letters.map(([letter, items]) => (
                  <div key={letter}>
                    <h3>{letter}</h3>
                    <ul>
                      {items.map(({ word, at }) => (
                        <li key={word}>
                          {word}{" "}
                          {at.map((e, i) => (
                            <span key={e.id}>
                              {i > 0 && ", "}
                              <Link to={`/guide/${e.id}`} aria-label={`${word}, in ${e.title}`}>
                                {e.number}
                              </Link>
                            </span>
                          ))}
                        </li>
                      ))}
                    </ul>
                  </div>
                ))}
              </div>
            </section>
          </>
        )}
      </div>
    </div>
  );
}
