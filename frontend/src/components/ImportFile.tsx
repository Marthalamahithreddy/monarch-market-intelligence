import { useEffect, useState } from "react";
import { type Found, type Import, request } from "../lib/api";
import { type Into, PickAccount } from "./Accounts";
import { Failed, Loading } from "./Bits";
import { called } from "../lib/assets";
import { day, money } from "../lib/format";
import { count } from "./Owned";

const FEW = 8;
export const trades = (n: number) => `${n} ${n === 1 ? "trade" : "trades"}`;

type Choice = { chosen: Set<number>; choose: (lines: number[], add: boolean) => void };

/** One group of trades from the file, each with a tick box. */
export function Group({ name, rows, chosen, choose }: { name: string; rows: Found[] } & Choice) {
  const [all, setAll] = useState(false);
  const ticked = rows.filter((t) => chosen.has(t.line)).length;
  return (
    <>
      <div className="scroll" tabIndex={0} role="region" aria-label={name}>
        <table className="ledger narrow ticks">
          <thead>
            <tr>
              <th scope="col">
                <input
                  type="checkbox"
                  aria-label={`Add all: ${name}`}
                  checked={ticked === rows.length}
                  ref={(box) => {
                    if (box) box.indeterminate = ticked > 0 && ticked < rows.length;
                  }}
                  onChange={(e) =>
                    choose(
                      rows.map((t) => t.line),
                      e.target.checked,
                    )
                  }
                />
              </th>
              <th scope="col">Date</th>
              <th scope="col">Trade</th>
              <th scope="col">Shares</th>
              <th scope="col">Price</th>
              <th scope="col">Fee</th>
            </tr>
          </thead>
          <tbody>
            {(all ? rows : rows.slice(0, FEW)).map((t) => (
              <tr key={t.line}>
                <td>
                  <input
                    type="checkbox"
                    aria-label={`Add ${called(t.symbol)} of ${day(t.day)}, line ${t.line}`}
                    checked={chosen.has(t.line)}
                    onChange={(e) => choose([t.line], e.target.checked)}
                  />
                </td>
                <td>{day(t.day)}</td>
                <td>
                  {t.side === "buy" ? "Bought" : "Sold"} <strong>{called(t.symbol)}</strong>
                  {t.why && <small>{t.why}</small>}
                </td>
                <td>{count(t.shares)}</td>
                <td>{money(t.price)}</td>
                <td>{money(t.fee)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {!all && rows.length > FEW && (
        <button type="button" className="link" onClick={() => setAll(true)}>
          Show all {rows.length}
        </button>
      )}
    </>
  );
}

type Opened = { file: File; found: Import; account: number; chosen: Set<number> };

export function ImportFile({ done, accounts, into, setInto }: { done: () => void } & Into) {
  const [opened, setOpened] = useState<Opened | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [over, setOver] = useState(false);
  const [busy, setBusy] = useState<string | null>(null);

  async function run(what: string, work: () => Promise<void>) {
    if (busy) return;
    setBusy(what);
    setProblem(null);
    try {
      await work();
    } catch (e) {
      setProblem((e as Error).message);
    } finally {
      setBusy(null);
    }
  }

  const look = (file: File, account: number, sheet?: string | null) =>
    run("Reading the file and checking the tickers.", async () => {
      const query = new URLSearchParams({ account: String(account), ...(sheet ? { sheet } : {}) });
      const found = await request<Import>(`/portfolio/file?${query}`, { method: "PUT", body: file });
      setOpened({ file, found, account, chosen: new Set(found.trades.filter((t) => t.add).map((t) => t.line)) });
    });

  const open = (file?: File) => {
    if (!file || busy) return;
    setOpened(null);
    look(file, into);
  };

  const save = ({ found, account, chosen }: Opened) =>
    run("Saving the trades.", async () => {
      const body = JSON.stringify({ trades: found.trades.filter((t) => chosen.has(t.line)), account });
      await request("/portfolio/import", { method: "POST", body });
      setInto(account);
      setOpened(null);
      done();
    });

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
          {over ? "Let go to read this file" : "Drop an Excel or CSV file from your broker here, or choose one"}
          <input
            type="file"
            accept=".xlsx,.xlsm,.csv,.tsv,.txt,.xls,text/csv"
            disabled={busy != null}
            onChange={(e) => {
              open(e.target.files?.[0]);
              e.target.value = "";
            }}
          />
        </label>
        <p className="fine">
          It needs columns named date, symbol, side, shares and price. It is read on this computer, and you choose what
          to add before anything is saved.
        </p>
      </div>
      {busy && <Loading>{busy}</Loading>}
      {opened && (
        <Review
          key={`${opened.found.sheet} ${opened.account}`}
          opened={opened}
          accounts={accounts}
          busy={busy != null}
          choose={(lines, add) => {
            const chosen = new Set(opened.chosen);
            for (const line of lines) add ? chosen.add(line) : chosen.delete(line);
            setOpened({ ...opened, chosen });
          }}
          look={(account, sheet) => look(opened.file, account, sheet)}
          save={() => save(opened)}
          cancel={() => {
            setOpened(null);
            setProblem(null);
          }}
        />
      )}
      {problem && <Failed message={problem} />}
    </div>
  );
}

function Review({
  opened: { file, found, account, chosen },
  accounts,
  busy,
  choose,
  look,
  save,
  cancel,
}: {
  opened: Opened;
  accounts: Into["accounts"];
  busy: boolean;
  look: (account: number, sheet: string | null) => void;
  save: () => void;
  cancel: () => void;
} & Pick<Choice, "choose">) {
  const saved = found.trades.filter((t) => t.kind === "same");
  const check = found.trades.filter((t) => t.why);
  const fresh = found.trades.filter((t) => t.kind !== "same" && !t.why);
  return (
    <div className="preview">
      {(accounts.length > 1 || found.sheets.length > 1) && (
        <div className="filters">
          {found.sheets.length > 1 && (
            <label>
              Sheet
              <select value={found.sheet ?? ""} disabled={busy} onChange={(e) => look(account, e.target.value)}>
                {found.sheets.map((s) => (
                  <option key={s}>{s}</option>
                ))}
              </select>
            </label>
          )}
          {accounts.length > 1 && (
            <PickAccount
              label="Add them to"
              accounts={accounts}
              value={account}
              onChange={(id) => look(id, found.sheet)}
            />
          )}
        </div>
      )}
      <p role="status">
        <strong>
          {trades(found.trades.length)} in {file.name}.
        </strong>{" "}
        Only the ticked ones are added.
      </p>
      {found.elsewhere > 0 && (
        <p>
          <strong>Is this the right account?</strong> {found.elsewhere} of these are already in another one.
        </p>
      )}
      {found.problems.length > 0 && (
        <ul>
          {found.problems.slice(0, 10).map((p) => (
            <li key={p}>{p}</li>
          ))}
          {found.problems.length > 10 && <li>And {found.problems.length - 10} more.</li>}
        </ul>
      )}
      {check.length > 0 && (
        <>
          <h3>Please check {check.length === 1 ? "this one" : `these ${check.length}`}</h3>
          <Group name="Please check" rows={check} chosen={chosen} choose={choose} />
        </>
      )}
      {fresh.length > 0 && (
        <>
          <h3>New: {trades(fresh.length)}</h3>
          <Group name="New" rows={fresh} chosen={chosen} choose={choose} />
        </>
      )}
      {saved.length > 0 && (
        <details>
          <summary>Already saved: {trades(saved.length)}</summary>
          <Group name="Already saved" rows={saved} chosen={chosen} choose={choose} />
        </details>
      )}
      <p className="actions">
        <button type="button" className="primary" disabled={busy || !chosen.size} onClick={save}>
          Add {trades(chosen.size)}
        </button>
        <button type="button" disabled={busy} onClick={cancel}>
          Cancel
        </button>
      </p>
    </div>
  );
}
