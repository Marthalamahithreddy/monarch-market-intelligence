import { useRef, useState } from "react";
import { Failed } from "../components/Bits";
import { request, useApi } from "../lib/api";
import { Setting } from "./Setting";

type Counts = { trades: number; notes: number; orders: number; stocks: number; screens: number; own: number; rules?: number; price_alerts?: number; goals?: number };
type Copy = { name: string; made: string; why: string; counts: Counts };

const NAMES: Record<keyof Counts, [string, string]> = {
  trades: ["trade", "trades"],
  own: ["other thing you own", "other things you own"],
  notes: ["note", "notes"],
  orders: ["practice order", "practice orders"],
  rules: ["rule you practise", "rules you practise"],
  price_alerts: ["price alert", "price alerts"],
  goals: ["goal", "goals"],
  stocks: ["followed stock", "followed stocks"],
  screens: ["saved screen", "saved screens"],
};
const holds = (c: Counts) =>
  (Object.keys(NAMES) as (keyof Counts)[])
    .filter((k) => c[k])
    .map((k) => `${c[k]} ${NAMES[k][c[k] === 1 ? 0 : 1]}`)
    .join(", ") || "nothing";
const when = (made: string) => new Date(made).toLocaleString("en-US", { dateStyle: "medium", timeStyle: "short" });
const ask = (counts: Counts) =>
  confirm(`This replaces what is in MMI now with: ${holds(counts)}.\n\nWhat you have now is backed up first, so you can go back.`);

/** Copies of the user's own data, which the app makes by itself. */
export function BackupSettings() {
  const { data, error, reload } = useApi<{ folder: string; copies: Copy[] }>("/backups");
  const [problem, setProblem] = useState<string | null>(null);
  const [done, setDone] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const picker = useRef<HTMLInputElement>(null);
  async function run(work: () => Promise<string | null>) {
    setBusy(true);
    setProblem(null);
    setDone(null);
    try {
      setDone(await work());
    } catch (e) {
      setProblem((e as Error).message);
    }
    reload();
    setBusy(false);
  }
  /** Always a new one, because the last may be from before a change. */
  const make = (save: boolean) =>
    run(async () => {
      const { name } = await request<{ name: string | null }>("/backups", { method: "POST" });
      if (!name) return "There is nothing to back up yet.";
      if (!save) return "Backup made.";
      const link = document.createElement("a");
      link.href = `/api/backups/${name}`;
      link.download = name;
      link.click();
      return "Backup made and saved to your downloads. Move it to the USB drive.";
    });
  const restore = (copy: Copy) =>
    ask(copy.counts) &&
    run(async () => {
      await request(`/backups/${copy.name}/restore`, { method: "POST" });
      return `Restored the backup from ${when(copy.made)}.`;
    });
  const fromFile = (file: File) =>
    run(async () => {
      const { counts } = await request<{ counts: Counts }>("/backups/file", { method: "PUT", body: file });
      if (!ask(counts)) return null;
      await request("/backups/file?save=true", { method: "PUT", body: file });
      return `Restored ${file.name}.`;
    });
  const copies = data?.copies ?? [];
  return (
    <section>
      <h2 data-part="Backups">Backups</h2>
      {error && <Failed message={error} retry={reload} />}
      {data && (
        <>
          <Setting
            title={copies.length ? `Last backup: ${when(copies[0].made)}` : "No backup yet"}
            hint="MMI makes one each day it runs, and one before anything is imported, deleted or restored. It keeps the last 10 of each."
          >
            <button type="button" onClick={() => make(false)} disabled={busy}>
              Back up now
            </button>
          </Setting>
          <Setting
            title="Keep one somewhere else"
            hint="If this computer is lost, so are its backups. Now and then, save one to a USB drive. Anyone who has the file can read your trades."
          >
            <button type="button" onClick={() => make(true)} disabled={busy}>
              Save a backup
            </button>
          </Setting>
          <Setting title="Restore from a file" hint="Choose a backup you saved somewhere else. You see what is in it first.">
            <button type="button" onClick={() => picker.current?.click()} disabled={busy}>
              Choose a file
            </button>
            <input
              ref={picker}
              type="file"
              accept=".zip"
              aria-label="Backup file"
              hidden
              onChange={(e) => {
                const file = e.target.files?.[0];
                if (file) fromFile(file);
                e.target.value = "";
              }}
            />
          </Setting>
          <p role="status">{done}</p>
          {problem && <Failed message={problem} />}
          {copies.length > 0 && (
            <details>
              <summary>
                All {copies.length} {copies.length === 1 ? "backup" : "backups"}
              </summary>
              <div className="scroll" tabIndex={0} role="region" aria-label="Backups">
                <table className="ledger narrow">
                  <thead>
                    <tr>
                      <th scope="col">Made</th>
                      <th scope="col">Why</th>
                      <th scope="col">Holds</th>
                      <th scope="col">
                        <span className="hidden">Restore</span>
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {copies.map((c) => (
                      <tr key={c.name}>
                        <th scope="row">{when(c.made)}</th>
                        <td>{c.why}</td>
                        <td>{holds(c.counts)}</td>
                        <td>
                          <button type="button" onClick={() => restore(c)} disabled={busy} aria-label={`Restore the backup from ${when(c.made)}`}>
                            Restore
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <p className="fine">Kept in {data.folder}</p>
            </details>
          )}
        </>
      )}
    </section>
  );
}
