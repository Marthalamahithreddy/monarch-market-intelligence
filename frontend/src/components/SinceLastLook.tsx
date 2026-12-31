import { useEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { type News, type NewsItem, useApi, type Watchlist } from "../lib/api";
import { day, moment } from "../lib/format";
import { markSeen, sinceLastLook } from "../lib/looked";
import { Failed, Loading } from "./Bits";
import { Help } from "./Help";

const FEW = 6;

/** One line per stock for its big moves, so that a restless stock cannot fill the list. */
function gathered(items: NewsItem[]): (NewsItem & { more: number })[] {
  const moves = new Map<string, NewsItem & { more: number }>();
  const out: (NewsItem & { more: number })[] = [];
  for (const item of items) {
    const first = item.kind === "move" && moves.get(item.symbol);
    if (first) {
      first.more += 1;
      continue;
    }
    const line = { ...item, more: 0 };
    if (item.kind === "move") moves.set(item.symbol, line);
    out.push(line);
  }
  return out;
}

function Line({ item }: { item: NewsItem & { more: number } }) {
  const tone = item.kind === "move" ? (item.text.startsWith("Rose") ? "change up" : "change down") : undefined;
  return (
    <li className={item.kind}>
      <Link to={`/company/${item.symbol}`}>
        <strong>{item.symbol}</strong>
      </Link>
      <span>
        {item.kind === "reason" && "Check your reason: "}
        {item.url ? (
          <a href={item.url} target="_blank" rel="noreferrer">
            {item.text}
          </a>
        ) : (
          <span className={tone}>{item.text}</span>
        )}
        {item.more > 0 && `, and ${item.more} more big move${item.more === 1 ? "" : "s"}`}
        {item.kind === "report" && (
          <>
            . <Link to={`/changes/${item.symbol}`}>See what changed</Link>
          </>
        )}
      </span>
      <time dateTime={item.at}>{item.at.length > 10 ? moment(item.at) : day(item.at)}</time>
    </li>
  );
}

/** Everything new since the last visit, in one list. `checked` changes each time the prices are read again. */
export function SinceLastLook({ checked }: { checked: Watchlist }) {
  const { data, error, reload } = useApi<News>("/watchlist/news", true);
  const [all, setAll] = useState(false);
  const [cleared, setCleared] = useState(0);
  const first = useRef(checked);
  useEffect(() => {
    if (first.current !== checked) reload();
    first.current = checked;
  }, [checked]);
  const found = useMemo(() => data && sinceLastLook(data.items, data.until), [data, cleared]);

  if (error) return <Failed message={`What is new could not be checked. ${error}`} retry={reload} />;
  if (!found) return checked.stocks.length ? <Loading>Checking what is new.</Loading> : null;
  const lines = gathered(found.fresh);
  if (!lines.length && !checked.stocks.length) return null;
  const when = found.since && moment(found.since / 1000);
  return (
    <section className="since" aria-label="Since you last looked">
      <div className="since-head">
        <h2>{found.since || !lines.length ? "Since you last looked" : "New in the last 7 days"} <Help id="since-last-look" /></h2>
        {lines.length > 0 && (
          <button
            type="button"
            className="link quiet"
            onClick={() => {
              markSeen();
              setCleared((n) => n + 1);
            }}
          >
            Mark as seen
          </button>
        )}
      </div>
      {lines.length ? (
        <ul>
          {lines.slice(0, all ? undefined : FEW).map((item) => (
            <Line key={item.id} item={item} />
          ))}
        </ul>
      ) : (
        <p>Nothing new{when ? ` since ${when}` : " in the last 7 days"}.</p>
      )}
      {lines.length > FEW && !all && (
        <button type="button" onClick={() => setAll(true)}>
          Show all {lines.length}
        </button>
      )}
      {!data!.complete && <p className="fine">Some SEC filings could not be checked, so this list may be missing something.</p>}
    </section>
  );
}
