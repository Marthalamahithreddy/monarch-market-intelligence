import { type CSSProperties, useEffect, useState } from "react";
import { Link, NavLink, useSearchParams } from "react-router-dom";
import { type Into, ManageAccounts, Parts, PickAccount, ShowAccounts, Ticker, TODAY } from "../components/Accounts";
import { Failed } from "../components/Bits";
import { EditThings, Things } from "../components/Things";
import { FundCosts } from "../components/FundCosts";
import { Falls } from "../components/Falls";
import { ImportFile } from "../components/ImportFile";
import { Income } from "../components/Income";
import { NewMoney } from "../components/NewMoney";
import { Curve, dollars, Gain, Holdings, Spread, Trades } from "../components/Owned";
import { ReallyOwned } from "../components/ReallyOwned";
import { Reason } from "../components/Reason";
import { ReportChanges } from "../components/ReportChanges";
import { Segments } from "../components/Segments";
import { SellCheck } from "../components/SellCheck";
import { Waiting } from "../components/Skeleton";
import { warning, Whole } from "../components/Whole";
import { type Against, type Portfolio as Data, request, useApi } from "../lib/api";
import { called, unit } from "../lib/assets";
import { percent } from "../lib/format";

const AGAINST: Record<Against, string> = { sp500: "S&P 500", nasdaq: "NASDAQ", dow: "Dow" };
const KEY = "mmi-against";
function lastAgainst(): Against {
  try {
    const saved = localStorage.getItem(KEY);
    return saved && saved in AGAINST ? (saved as Against) : "sp500";
  } catch {
    return "sp500";
  }
}

function Summary({ data, against, compare }: { data: Data; against: Against; compare: (to: Against) => void }) {
  const { total, market } = data;
  if (!total) return null;
  const ahead = market?.value != null ? total.value - market.value : null;
  return (
    <>
      <section className="standing">
        <div>
          <span className="fine">{data.own.length ? "Investments" : "Value"}</span>
          <p className="price flare">{dollars(total.value)}</p>
          <p>
            <Gain value={total.day_change} /> on the last day
          </p>
        </div>
        {ahead != null && market && (
          <div>
            <h2 className="verdict">
              {Math.abs(ahead) < 1
                ? `You are level with ${market.name}.`
                : `You are ${dollars(Math.abs(ahead))} ${ahead > 0 ? "ahead of" : "behind"} ${market.name}.`}
            </h2>
            <p className="prose">
              If every payment you made and took out had gone through {market.name} on the same days, you would have{" "}
              {dollars(market.value!)} now.
            </p>
          </div>
        )}
      </section>
      <div className="against">
        <span className="fine">Compare with</span>
        <Segments label="Compare with" options={AGAINST} value={against} onChange={compare} />
      </div>
      <dl className="facts">
        <div>
          <dt>Total gain</dt>
          <dd>
            <Gain value={total.gain} />
          </dd>
        </div>
        <div>
          <dt>Dividends, included</dt>
          <dd>{dollars(total.dividends)}</dd>
        </div>
        <div>
          <dt>Yearly return</dt>
          <dd>{total.yearly == null ? "After one year" : percent(total.yearly, 1, true)}</dd>
        </div>
        {market?.yearly != null && (
          <div>
            <dt>Yearly return of {market.name}</dt>
            <dd>{percent(market.yearly, 1, true)}</dd>
          </div>
        )}
      </dl>
      {market && market.value == null && (
        <p className="fine">
          {market.why === "late"
            ? `There is no comparison with ${market.name}: you started investing before it existed.`
            : `There is no comparison with ${market.name}: you took out more than it would have held, so it stops making sense.`}
        </p>
      )}
    </>
  );
}

function AddTrade({ done, accounts, into, setInto }: { done: () => void } & Into) {
  const [problem, setProblem] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [what, setWhat] = useState(""); // empty for a stock or fund
  return (
    <form
      className="filters trade-form"
      onSubmit={async (e) => {
        e.preventDefault();
        const form = e.currentTarget;
        const f = Object.fromEntries(new FormData(form)) as Record<string, string>;
        setBusy(true);
        try {
          await request("/portfolio/trades", {
            method: "POST",
            body: JSON.stringify({
              ...f,
              symbol: what || f.symbol.trim(),
              shares: Number(f.shares),
              price: Number(f.price),
              fee: Number(f.fee || 0),
              account: into,
            }),
          });
          setProblem(null);
          form.reset();
          done();
        } catch (error) {
          setProblem((error as Error).message);
        } finally {
          setBusy(false);
        }
      }}
    >
      <label>
        Bought or sold
        <select name="side">
          <option value="buy">Bought</option>
          <option value="sell">Sold</option>
        </select>
      </label>
      <Ticker value={what} onChange={setWhat} />
      <label>
        Date
        <input name="day" type="date" required max={TODAY()} />
      </label>
      <label>
        {unit(what)}
        <input name="shares" type="number" required min="0" step="any" />
      </label>
      <label>
        {what === "GC=F" ? "Price per ounce, $" : what ? "Price of a whole one, $" : "Price per share, $"}
        <input name="price" type="number" required min="0" step="any" />
      </label>
      <label>
        Fee, $
        <input name="fee" type="number" min="0" step="any" placeholder="0" />
      </label>
      {accounts.length > 1 && <PickAccount accounts={accounts} value={into} onChange={setInto} />}
      <button className="primary" disabled={busy}>
        Add trade
      </button>
      {problem && <Failed message={problem} />}
    </form>
  );
}

const VIEWS = { overview: "Overview", risk: "Risk", dividends: "Dividends", buying: "Buying", selling: "Selling", trades: "Trades" };
type View = keyof typeof VIEWS;

function Views({ view, link }: { view: View; link: (view: View) => string }) {
  const keys = Object.keys(VIEWS) as View[];
  const at = keys.indexOf(view);
  return (
    <nav
      className="segments views"
      aria-label="Parts of your portfolio"
      style={{ "--n": keys.length, "--i": at, "--col": at % 3, "--row": Math.floor(at / 3) } as CSSProperties}
    >
      {keys.map((k) => (
        <NavLink key={k} to={link(k)} aria-current={k === view ? "page" : undefined}>
          {VIEWS[k]}
        </NavLink>
      ))}
    </nav>
  );
}

export function Portfolio() {
  const [search, setSearch] = useSearchParams();
  const scope = search.get("in") ?? "all";
  const [against, setAgainst] = useState(lastAgainst);
  const { data: fresh, error, reload } = useApi<Data>(`/portfolio?in=${encodeURIComponent(scope)}&against=${against}`);
  // Keep showing the last result while a change is being worked out.
  const [data, setData] = useState<Data>();
  const [problem, setProblem] = useState<string | null>(null);
  const [into, setInto] = useState<number | null>(null);
  const asked = search.get("view");
  const view = asked && asked in VIEWS ? (asked as View) : "overview";
  useEffect(() => {
    if (fresh) setData(fresh);
  }, [fresh]);
  useEffect(() => {
    document.title = "Portfolio | MMI";
  }, []);
  if (!data) {
    return error ? (
      <Failed message={error} retry={scope === "all" ? reload : () => setSearch({})} />
    ) : (
      <Waiting heading="Portfolio" note="Working out your portfolio." />
    );
  }

  async function remove(path: string) {
    try {
      await request(path, { method: "DELETE" });
      setProblem(null);
      reload();
    } catch (e) {
      setProblem((e as Error).message);
    }
  }
  const { accounts } = data;
  const link = (view: View, of = scope) => {
    const to = new URLSearchParams();
    if (view !== "overview") to.set("view", view);
    if (of !== "all") to.set("in", of);
    return to.size ? `/portfolio?${to}` : "/portfolio";
  };
  const show = (of: string) => {
    const to = new URLSearchParams(search);
    if (of === "all") to.delete("in");
    else to.set("in", of);
    setInto(null);
    setSearch(to);
  };
  // What is on screen can still be the last choice while the new one is worked out.
  const shown = data.scope;
  const chosen = accounts.find((a) => a.id === into) ?? accounts.find((a) => String(a.id) === shown) ?? accounts[0];
  const adding = { accounts, into: chosen.id, setInto, done: reload };
  const untraded = data.trades.length === 0 && data.holdings.length === 0 && data.sold.length === 0;
  const empty = untraded && data.own.length === 0;
  const on = (part: View) => (empty ? part === "trades" : part === view);
  return (
    <>
      <header className="page-head">
        <h1>Portfolio</h1>
        <p>
          Your trades are saved only on this computer. Only the tickers are sent out, to look up prices and filings.
        </p>
      </header>
      {error && <Failed message={error} retry={reload} />}
      {data.notes.length > 0 && (
        <ul className="notice points">
          {data.notes.map((n) => (
            <li key={n}>{n}</li>
          ))}
        </ul>
      )}
      <div className="views-row">
        {!empty && <Views view={view} link={link} />}
        <ShowAccounts accounts={accounts} scope={scope} onChange={show} />
      </div>
      {on("overview") && !empty && (
        <>
          <Summary
            data={data}
            against={against}
            compare={(to) => {
              setAgainst(to);
              try {
                localStorage.setItem(KEY, to);
              } catch {
                // It still counts until the page is closed.
              }
            }}
          />
          <Curve curve={data.curve} name={data.market?.name} />
          {!untraded && (
            <p>
              <Link to={shown === "all" ? "/portfolio/year" : `/portfolio/year?in=${encodeURIComponent(shown)}`}>
                Your year on one page, to read or print
              </Link>
            </p>
          )}
          <Whole data={data} />
          <Parts data={data} link={(of) => link("overview", of)} />
          <Holdings rows={data.holdings} />
          <ReportChanges symbols={data.holdings.filter((h) => h.group === "stock").map((h) => h.symbol)} />
          <Things data={data} edit={link("trades")} />
          <Holdings rows={data.sold} sold />
          {!untraded && (
            <p className="fine">
              Dividends count on the day the price drops for them, before tax. The average cost is a plain average, which
              may differ from the figure your broker uses for tax.
              {data.holdings.some((h) => h.kind === "gold") &&
                " Gold uses the price of its main US futures contract, for an ounce. A dealer pays a little less."}
            </p>
          )}
        </>
      )}
      {on("risk") && (
        <>
          <Falls holdings={data.holdings} scope={shown} />
          <ReallyOwned path={`/portfolio/inside?in=${encodeURIComponent(shown)}`} holdings={data.holdings} of="your investments" />
          <FundCosts holdings={data.holdings} scope={shown} />
          <Spread data={data} warnings={data.large.map(warning)} />
        </>
      )}
      {on("dividends") && <Income holdings={data.holdings} scope={shown} />}
      {on("buying") && !empty && <NewMoney key={shown} scope={shown} />}
      {on("selling") && data.holdings.length > 0 && (
        <>
          <SellCheck key={shown} holdings={data.holdings} scope={shown} />
          <section>
            <h2>Why you own them</h2>
            <p className="fine">
              Write down your reason, and what would prove you wrong. It is easier to decide now than when the price is
              moving.
            </p>
            {data.holdings.map((h) => (
              <Reason key={h.symbol} symbol={h.symbol} heading={<h3>{called(h.symbol)}</h3>} />
            ))}
          </section>
        </>
      )}
      {!empty && !data.holdings.length && view !== "overview" && view !== "buying" && view !== "trades" && (
        <p>This is about shares and other things with a price, and you own none now.</p>
      )}
      {on("trades") && (
        <section>
          <div className="chart-head">
            <h2>{untraded ? "Add your trades" : "Trades"}</h2>
            {!untraded && (
              <a href={`/api/portfolio/copy?in=${encodeURIComponent(shown)}`} download>
                Save a copy
              </a>
            )}
          </div>
          <AddTrade {...adding} />
          <ImportFile {...adding} />
          {problem && <Failed message={problem} />}
          {!untraded && (
            <details>
              <summary>
                All {data.trades.length} {data.trades.length === 1 ? "trade" : "trades"}
              </summary>
              <Trades trades={data.trades} accounts={accounts} remove={(t) => remove(`/portfolio/trades/${t.id}`)} />
              <p className="actions">
                <button
                  type="button"
                  onClick={() => {
                    if (confirm(`Delete every trade${shown === "all" ? "" : " in what is shown"}? Your notes are kept. A backup is made first, which you can restore in Settings.`)) remove(`/portfolio?in=${encodeURIComponent(shown)}`);
                  }}
                >
                  Delete all trades
                </button>
              </p>
            </details>
          )}
        </section>
      )}
      {on("trades") && <EditThings data={data} {...adding} />}
      {on("trades") && (
        <ManageAccounts data={data} done={reload} gone={(id) => (scope === String(id) ? show("all") : reload())} />
      )}
    </>
  );
}
