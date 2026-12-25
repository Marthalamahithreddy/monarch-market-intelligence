import { useState } from "react";
import { Failed } from "../components/Bits";
import { type Newer, request, useApi } from "../lib/api";
import { Switch } from "./Setting";

/** Saved by the app, not in the browser, because the app is what asks. */
export function UpdateSettings() {
  const { data, error, reload } = useApi<Newer>("/newer");
  const [problem, setProblem] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  async function save(ask: boolean) {
    setBusy(true);
    try {
      await request("/newer", { method: "PUT", body: JSON.stringify({ ask }) });
      setProblem(null);
    } catch (e) {
      setProblem((e as Error).message);
    }
    reload();
    setBusy(false);
  }
  return (
    <section>
      <h2 data-part="Updates">Updates</h2>
      {error && <Failed message={error} retry={reload} />}
      {problem && <Failed message={`That was not saved. ${problem}`} />}
      {data && (
        <>
          <Switch
            title="Tell me when a new version is out"
            hint="Once a day, MMI asks GitHub for the number of the newest version. Nothing about you is sent, and nothing is installed by itself."
            on={data.ask}
            disabled={busy}
            onChange={save}
          />
          <p className="fine">
            You have version {data.version}
            {data.newer ? `, and ${data.newer} is out.` : "."}
          </p>
        </>
      )}
    </section>
  );
}
