import { Fragment } from "react";
import { Link } from "react-router-dom";
import { type Holding, type Inside, useApi } from "../lib/api";
import { day, percent } from "../lib/format";
import { Help } from "./Help";

const SHOWN = 8;
const list = new Intl.ListFormat("en-US");

/** Opens up the funds, and adds what is inside them to the shares owned directly. */
export function ReallyOwned({
  path,
  holdings,
  of = "your money",
}: {
  path: string;
  holdings: Holding[];
  /** What the percentages are parts of */
  of?: string;
}) {
  // Asked for again when a holding is added, sold or changed, but not on every new price.
  const key = holdings.map((h) => `${h.symbol} ${h.shares}`).join();
  const { data } = useApi<Inside>(holdings.length ? `${path}${path.includes("?") ? "&" : "?"}of=${encodeURIComponent(key)}` : null);
  if (!data?.funds.length || !data.companies.length) return null;

  const { companies, funds, unread } = data;
  const filed = funds.filter((f) => f.url && f.date);
  const part = funds.filter((f) => !f.url || !f.date).map((f) => f.symbol);
  const top = companies.slice(0, SHOWN);
  const most = top[0].weight;
  const rest = data.rest + companies.slice(SHOWN).reduce((sum, c) => sum + c.weight, 0);
  const least = data.full ? "" : "at least ";
  const twice = companies.find((c) => c.direct > 0 && c.through.length > 0);
  const inside = (c: (typeof companies)[number]) => list.format(c.through.map((t) => t.symbol));
  const size = (weight: number) => ({ width: `${(100 * weight) / most}%` });
  const others = [
    [`${data.count - top.length} other companies`, data.count > top.length ? rest : 0],
    ["Bonds", data.bonds],
    ["Everything else", data.other],
  ] as const;
  return (
    <section>
      <h2>What you really own <span className="sure not">estimate</span> <Help id="really-own" /></h2>
      <p className="prose">
        {twice ? (
          <>
            {twice.name} is really{" "}
            <strong>
              {least}
              {percent(twice.weight)} of {of}
            </strong>
            : {percent(twice.direct)} directly, and {percent(twice.weight - twice.direct)} inside {inside(twice)}.
          </>
        ) : (
          <>
            Your largest company is {top[0].name}, at{" "}
            <strong>
              {least}
              {percent(most)} of {of}
            </strong>
            {top[0].through.length > 0 && `, inside ${inside(top[0])}`}.
          </>
        )}
      </p>
      <p className="keys">
        <span className="key">
          <i style={{ background: "var(--main-line)" }} />
          Owned directly
        </span>
        <span className="key">
          <i style={{ background: "var(--second)" }} />
          Inside your funds
        </span>
      </p>
      <ul className="shares double">
        {top.map((c) => (
          <li key={c.symbol || c.name}>
            {c.symbol ? <Link to={`/company/${c.symbol}`}>{c.name}</Link> : <span>{c.name}</span>}
            <span
              className="pair"
              title={[
                c.direct > 0 && `${percent(c.direct)} directly`,
                ...c.through.map((t) => `${percent(t.weight)} inside ${t.symbol}`),
              ]
                .filter(Boolean)
                .join(", ")}
            >
              {c.direct > 0 && <i style={size(c.direct)} />}
              {c.weight > c.direct && <i className="fund" style={size(c.weight - c.direct)} />}
            </span>
            <span>{percent(c.weight)}</span>
          </li>
        ))}
        {others.map(
          ([name, weight]) =>
            weight >= 0.05 && (
              <li key={name}>
                <span>{name}</span>
                <span />
                <span>{percent(weight)}</span>
              </li>
            ),
        )}
      </ul>
      <p className="fine">
        {filed.length > 0 && "From the lists of holdings that "}
        {filed.map((f, i) => (
          <Fragment key={f.symbol}>
            {i > 0 && (i === filed.length - 1 ? " and " : ", ")}
            <a href={f.url!} target="_blank" rel="noreferrer">
              {f.symbol}
            </a>{" "}
            ({day(f.date!)})
          </Fragment>
        ))}
        {filed.length > 0 && " gave the SEC, brought up to today with price moves since."}
        {part.length > 0 && ` Only the ten largest companies are known for ${list.format(part)}, from Yahoo Finance.`}
        {unread.length > 0 && ` No list could be read for ${list.format(unread)}.`}
      </p>
    </section>
  );
}
