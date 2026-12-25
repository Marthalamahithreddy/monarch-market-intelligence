import { useState } from "react";
import { Failed } from "../components/Bits";
import { type Reminders, request, useApi } from "../lib/api";
import { Switch } from "./Setting";

/** Saved in the app's database, not in the browser, because messages are also sent when no page is open. */
export function ReminderSettings() {
  const { data, error, reload } = useApi<Reminders>("/reminders");
  const [problem, setProblem] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  async function save(next: Partial<Reminders>) {
    if (!data) return;
    setBusy(true);
    try {
      const { remind, reason, fed } = { ...data, ...next };
      await request("/reminders", { method: "PUT", body: JSON.stringify({ remind, reason, fed }) });
      setProblem(null);
    } catch (e) {
      setProblem((e as Error).message);
    }
    reload();
    setBusy(false);
  }
  const by = data?.channels.join(" and ");
  return (
    <section>
      <h2 data-part="Reminders">Reminders</h2>
      {error && <Failed message={error} retry={reload} />}
      {problem && <Failed message={`That was not saved. ${problem}`} />}
      {data && (
        <>
          <Switch
            title="Remind me before results"
            hint={
              by
                ? `One message by ${by} on the last trading day before a company you own reports, and one more if the date changes.`
                : "Telegram or email is not set up yet, so nothing can be sent. The README shows how."
            }
            on={data.remind}
            disabled={busy || (!by && !data.remind)}
            onChange={(remind) => save({ remind, reason: remind && data.reason })}
          />
          <Switch
            title="Include my reasons"
            hint="Adds why you own the stock and what would prove you wrong. Your words then leave this computer, through Telegram or your email provider."
            on={data.reason}
            disabled={busy || !data.remind}
            onChange={(reason) => save({ reason })}
          />
          <Switch
            title="Remind me before a Fed decision"
            hint={`One message on the last trading day before the Fed decides on interest rates, in your notifications${by ? ` and by ${by}` : ""}.`}
            on={data.fed}
            disabled={busy}
            onChange={(fed) => save({ fed })}
          />
          <p className="fine">These choices are kept with the app on this computer, not in this browser.</p>
        </>
      )}
    </section>
  );
}
