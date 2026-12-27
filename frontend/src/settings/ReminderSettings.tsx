import { useState } from "react";
import { Failed } from "../components/Bits";
import { type MonthMessage, type Reminders, request, useApi } from "../lib/api";
import { hideIn } from "../lib/hide";
import { Switch } from "./Setting";

/** What the message says, so that nobody has to wait for the next month, or send it unseen. */
function LastMonth() {
  const [shown, setShown] = useState<{ busy?: boolean; message?: MonthMessage; problem?: string }>({});
  return (
    <>
      <p className="actions">
        <button
          type="button"
          className="link"
          disabled={shown.busy}
          onClick={() => {
            setShown({ busy: true });
            request<MonthMessage>("/reminders/month")
              .then((message) => setShown({ message }))
              .catch((e: Error) => setShown({ problem: e.message }));
          }}
        >
          {shown.busy ? "Adding up last month" : "Show me last month's"}
        </button>
      </p>
      <div role="status">
        {shown.problem && <p className="notice">{shown.problem}</p>}
        {shown.message && (
          <p className="notice lines last-month">
            <strong>{shown.message.title}</strong>
            {`\n${hideIn(shown.message.text)}`}
          </p>
        )}
      </div>
    </>
  );
}

/** Saved in the app's database, not in the browser, because messages are also sent when no page is open. */
export function ReminderSettings() {
  const { data, error, reload } = useApi<Reminders>("/reminders");
  const [problem, setProblem] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  async function save(next: Partial<Reminders>) {
    if (!data) return;
    setBusy(true);
    try {
      const { remind, reason, fed, month, month_sent } = { ...data, ...next };
      await request("/reminders", { method: "PUT", body: JSON.stringify({ remind, reason, fed, month, month_sent }) });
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
          <Switch
            title="My month in one message"
            hint="On the first day of each month, your notifications say what you gained, how an S&P 500 fund did, and how your goals stand."
            on={data.month}
            disabled={busy}
            onChange={(month) => save({ month, month_sent: month && data.month_sent })}
          />
          <Switch
            title={`Send my month by ${by || "Telegram or email"} too`}
            hint={
              by
                ? "The amounts and the names of your goals then leave this computer, through Telegram or your email provider."
                : "Telegram or email is not set up yet, so the message stays in your notifications."
            }
            on={data.month_sent}
            disabled={busy || !data.month || (!by && !data.month_sent)}
            onChange={(month_sent) => save({ month_sent })}
          />
          <LastMonth />
          <p className="fine">These choices are kept with the app on this computer, not in this browser.</p>
        </>
      )}
    </section>
  );
}
