import { type CSSProperties, useEffect, useState } from "react";
import { NavLink, useSearchParams } from "react-router-dom";
import { Failed, Loading } from "../components/Bits";
import { Falls } from "../components/Falls";
import { Income } from "../components/Income";
import { Curve, dollars, Gain, Holdings, Kinds, Spread, Trades } from "../components/Owned";
import { ReallyOwned } from "../components/ReallyOwned";
import { Reason } from "../components/Reason";
import { SellCheck } from "../components/SellCheck";
import { Waiting } from "../components/Skeleton";
import { type Import, type Portfolio as Data, request, useApi } from "../lib/api";
import { percent } from "../lib/format";

function Summary({ data }: { data: Data }) {
  const { total, market } = data;
  if (!total) return null;
  const ahead = market?.value != null ? total.value - market.value : null;
  return (
    <>
      <section className="standing">
        <div>
          <span className="fine">Value</span>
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
          There is no comparison with {market.name}: you took out more than it would have held, so it stops making sense.
        </p>
      )}
    </>
  );
}

function AddTrade({ done }: { done: () => void }) {
  const [problem, setProblem] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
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
              symbol: f.symbol.trim(),
              shares: Number(f.shares),
              price: Number(f.price),
              fee: Number(f.fee || 0),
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
      <label>
        Ticker
        <input name="symbol" required pattern="[A-Za-z][A-Za-z0-9.\-]{0,9}" autoComplete="off" spellCheck={false} />
      </label>
      <label>
        Date
        <input name="day" type="date" required max={new Date().toISOString().slice(0, 10)} />
      </label>
      <label>
        Shares
        <input name="shares" type="number" required min="0" step="any" />
      </label>
      <label>
        Price per share, $
        <input name="price" type="number" required min="0" step="any" />
      </label>
      <label>
        Fee, $
        <input name="fee" type="number" min="0" step="any" placeholder="0" />
      </label>
      <button className="primary" disabled={busy}>
        Add trade
      </button>
      {problem && <Failed message={problem} />}
    </form>
  );
}

function ImportFile({ done }: { done: () => void }) {
  const [file, setFile] = useState<{ name: string; text: string; found: Import } | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [over, setOver] = useState(false);
  const [busy, setBusy] = useState(false);

  async function send(text: string, save: boolean) {
    setBusy(true);
    setProblem(null);
    try {
      return await request<Import>("/portfolio/import", { method: "POST", body: JSON.stringify({ text, save }) });
    } catch (e) {
      setProblem((e as Error).message);
      return null;
    } finally {
      setBusy(false);
    }
  }

  async function open(chosen?: File) {
    if (!chosen || busy) return;
    setFile(null);
    if (!/\.csv$/i.test(chosen.name) && chosen.type !== "text/csv") {
      setProblem(`${chosen.name} is not a CSV file. Download your trade history from your broker as CSV.`);
      return;
    }
    const text = await chosen.text();
    const found = await send(text, false);
    if (found) setFile({ name: chosen.name, text, found });
  }

  // A file dropped beside the box would otherwise replace the app with the file.
  useEffect(() => {
    const stop = (e: DragEvent) => e.dataTransfer?.types.includes("Files") && e.preventDefault();
    addEventListener("dragover", stop);
    addEventListener("drop", stop);
    return () => {
      removeEventListener("dragover", stop);
      removeEventListener("drop", stop);
    };
  }, []);

  const trades = file?.found.trades ?? [];
  return (
    <div className="import">
      <div
        className={over ? "drop over" : "drop"}
        onDragOver={() => setOver(true)}
        onDragLeave={(e) => !e.currentTarget.contains(e.relatedTarget as Node | null) && setOver(false)}
        onDrop={(e) => {
          setOver(false);
          open(e.dataTransfer.files[0]);
        }}
      >
        <label>
          {over ? "Let go to read this file" : "Drop a CSV file from your broker here, or choose one"}
          <input
            type="file"
            accept=".csv,text/csv"
            disabled={busy}
            onChange={(e) => {
              open(e.target.files?.[0]);
              e.target.value = "";
            }}
          />
        </label>
        <p className="fine">
          It needs columns named date, symbol, side, shares and price. You see what was read before anything is saved.
          Importing the same file again adds only what is new.
        </p>
      </div>
      {busy && <Loading>Reading the file and checking the tickers.</Loading>}
      {problem && <Failed message={problem} />}
      {file && (
        <div className="preview" role="status">
          <p>
            <strong>
              {trades.length} new {trades.length === 1 ? "trade" : "trades"} in {file.name}.
            </strong>{" "}
            {file.found.already > 0 && `${file.found.already} already saved. `}
            {trades.length > 0 && "Check that the dates and prices look right."}
          </p>
          {file.found.problems.length > 0 && (
            <ul>
              {file.found.problems.slice(0, 10).map((p) => (
                <li key={p}>{p}</li>
              ))}
              {file.found.problems.length > 10 && <li>And {file.found.problems.length - 10} more.</li>}
            </ul>
          )}
          {trades.length > 0 && <Trades trades={trades.slice(0, 8)} />}
          {trades.length > 8 && <p className="fine">The first 8 are shown.</p>}
          <p className="actions">
            {trades.length > 0 && (
              <button
                type="button"
                className="primary"
                disabled={busy}
                onClick={async () => {
                  if (await send(file.text, true)) {
                    setFile(null);
                    done();
                  }
                }}
              >
                Add {trades.length} {trades.length === 1 ? "trade" : "trades"}
              </button>
            )}
            <button type="button" onClick={() => setFile(null)}>
              Cancel
            </button>
          </p>
        </div>
      )}
    </div>
  );
}

const VIEWS = { overview: "Overview", risk: "Risk", dividends: "Dividends", selling: "Selling", trades: "Trades" };
type View = keyof typeof VIEWS;

function Views({ view }: { view: View }) {
  const keys = Object.keys(VIEWS) as View[];
  return (
    <nav
      className="segments views"
      aria-label="Parts of your portfolio"
      style={{ "--n": keys.length, "--i": keys.indexOf(view) } as CSSProperties}
    >
      {keys.map((k) => (
        <NavLink key={k} to={k === "overview" ? "/portfolio" : `/portfolio?view=${k}`} aria-current={k === view ? "page" : undefined}>
          {VIEWS[k]}
        </NavLink>
      ))}
    </nav>
  );
}

export function Portfolio() {
  const { data: fresh, error, reload } = useApi<Data>("/portfolio");
  // Keep showing the last result while a change is being worked out.
  const [data, setData] = useState<Data>();
  const [problem, setProblem] = useState<string | null>(null);
  const asked = useSearchParams()[0].get("view");
  const view = asked && asked in VIEWS ? (asked as View) : "overview";
  useEffect(() => {
    if (fresh) setData(fresh);
  }, [fresh]);
  useEffect(() => {
    document.title = "Portfolio | MMI";
  }, []);
  if (!data) {
    return error ? (
      <Failed message={error} retry={reload} />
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
  const empty = data.trades.length === 0;
  const on = (part: View) => (empty ? part === "trades" : part === view);
  return (
    <>
      <header className="page-head">
        <div className="chart-head">
          <h1>Portfolio</h1>
          <Kinds />
        </div>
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
      {!empty && <Views view={view} />}
      {on("overview") && !empty && (
        <>
          <Summary data={data} />
          <Curve curve={data.curve} name={data.market?.name} />
          <Holdings rows={data.holdings} />
          <Holdings rows={data.sold} sold />
          <p className="fine">
            Dividends count on the day the price drops for them, before tax. The average cost is a plain average, which may
            differ from the figure your broker uses for tax. Cash in your account is not included.
          </p>
        </>
      )}
      {on("risk") && (
        <>
          <Falls holdings={data.holdings} />
          <ReallyOwned path="/portfolio/inside" holdings={data.holdings} />
          <Spread data={data} />
        </>
      )}
      {on("dividends") && <Income holdings={data.holdings} />}
      {on("selling") && data.holdings.length > 0 && (
        <>
          <SellCheck holdings={data.holdings} />
          <section>
            <h2>Why you own them</h2>
            <p className="fine">
              Write down your reason, and what would prove you wrong. It is easier to decide now than when the price is
              moving.
            </p>
            {data.holdings.map((h) => (
              <Reason key={h.symbol} symbol={h.symbol} heading={<h3>{h.symbol}</h3>} />
            ))}
          </section>
        </>
      )}
      {!empty && !data.holdings.length && view !== "overview" && view !== "trades" && (
        <p>You own no shares now, so there is nothing to show here.</p>
      )}
      {on("trades") && (
        <section>
          <div className="chart-head">
            <h2>{empty ? "Add your trades" : "Trades"}</h2>
            {!empty && (
              <a href="/api/portfolio/copy" download>
                Save a copy
              </a>
            )}
          </div>
          <AddTrade done={reload} />
          <ImportFile done={reload} />
          {problem && <Failed message={problem} />}
          {!empty && (
            <details>
              <summary>
                All {data.trades.length} {data.trades.length === 1 ? "trade" : "trades"}
              </summary>
              <Trades trades={data.trades} remove={(t) => remove(`/portfolio/trades/${t.id}`)} />
              <p className="actions">
                <button
                  type="button"
                  onClick={() => {
                    if (confirm("Delete every trade? Your notes are kept. This cannot be undone.")) remove("/portfolio");
                  }}
                >
                  Delete all trades
                </button>
              </p>
            </details>
          )}
        </section>
      )}
    </>
  );
}
