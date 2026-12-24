import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { Failed } from "../components/Bits";
import { More } from "../components/More";
import { count, Curve, dollars, Gain, orderWords, Trades } from "../components/Owned";
import { PracticeHead } from "../components/PracticeHead";
import { HowItGoes, SideBySide } from "../components/SideBySide";
import { GhostRows } from "../components/Skeleton";
import { type PractisedRule, type Progress, request, type Rules as Data, useApi } from "../lib/api";
import { day, money, moment } from "../lib/format";
import { useWhileOpen } from "../lib/open";
import { rulesChanged } from "../lib/rules";

const WEEK = 7 * 864e5;

/** "KO: buy after a 12% fall" */
function title(r: PractisedRule): string {
  if (r.strategy === "monthly") return `${r.symbol}: buy ${dollars(r.amount)} every month`;
  if (r.strategy === "fall") return `${r.symbol}: buy after a ${r.fall}% fall`;
  return `${r.symbol}: ${r.label.toLowerCase()}`;
}

function Says({ rule, send, busy }: { rule: PractisedRule; busy: boolean; send: (path: string, method: string, body?: object) => void }) {
  const { says, account } = rule;
  if (rule.error) return <p className="notice">{rule.error}</p>;
  const waiting = account.started ? account.waiting : [];
  if (waiting.length) {
    return (
      <ul className="plain orders">
        {waiting.map((o) => (
          <li key={o.id}>
            <strong>{orderWords(o)}</strong>
            <span className="fine">
              {account.started && account.open ? "Waits for the next price" : `Trades at the opening price${account.started ? `, ${moment(account.opens)}` : ""}`}
            </span>
            <button
              type="button"
              className="link"
              disabled={busy}
              aria-label={`Cancel: ${orderWords(o)}`}
              onClick={() => send(`/${rule.id}/orders/${o.id}`, "DELETE")}
            >
              Cancel
            </button>
          </li>
        ))}
      </ul>
    );
  }
  if (!says) return <p className="prose">{rule.note}</p>;
  const what = says.side === "buy" ? `buy ${dollars(says.dollars!)} of ${rule.symbol}` : `sell all ${count(says.shares!)} ${rule.symbol} shares`;
  const answer = (agree: boolean) => send(`/${rule.id}/answer`, "POST", { said: says.id, agree });
  return (
    <div className="notice says">
      <p>
        <strong>The rule says: {what}.</strong> {says.why}
      </p>
      <p className="actions">
        <button type="button" className="primary" disabled={busy} onClick={() => answer(true)}>
          {says.side === "buy" ? "Buy" : "Sell"} with pretend money
        </button>
        <button type="button" disabled={busy} onClick={() => answer(false)}>
          Not this time
        </button>
      </p>
      {account.started && !account.open && (
        <p className="fine">The market is closed. The order gets the opening price, {moment(account.opens)}.</p>
      )}
    </div>
  );
}

function One({ rule, progress, done }: { rule: PractisedRule; progress?: Progress; done: () => void }) {
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const account = rule.account.started ? rule.account : null;
  // The chart is drawn again only when a value in it has changed.
  const points = JSON.stringify(account?.curve ?? []);
  const curve = useMemo(() => JSON.parse(points) as NonNullable<typeof account>["curve"], [points]);

  async function send(path: string, method: string, body?: object) {
    setBusy(true);
    try {
      await request(`/practice/rules${path}`, { method, body: body && JSON.stringify(body) });
      setProblem(null);
    } catch (e) {
      setProblem((e as Error).message);
    }
    setBusy(false);
    rulesChanged();
    done();
  }
  const total = account?.total;
  const failed = account?.failed.filter((o) => Date.now() - Date.parse(o.at ?? o.placed) < WEEK) ?? [];
  const traded = !!account?.trades.length;
  return (
    <section className="practised">
      <h2>{title(rule)}</h2>
      <Says rule={rule} send={send} busy={busy} />
      <div role="status">{problem && <Failed message={problem} />}</div>
      {failed.map((o) => (
        <p key={o.id} className="fine">
          <strong className="error">Not done.</strong> {orderWords(o)}. {o.reason}
        </p>
      ))}
      {account?.notes.map((n) => (
        <p key={n} className="fine">
          {n}
        </p>
      ))}
      {account && total && (
        <dl className="facts">
          <div>
            <dt>Worth now</dt>
            <dd>{money(total.value)}</dd>
          </div>
          <div>
            <dt>Put in</dt>
            <dd>{money(account.start)}</dd>
          </div>
          <div>
            <dt>Gain</dt>
            <dd>
              <Gain value={total.gain} />
            </dd>
          </div>
          <div>
            <dt>Not invested yet</dt>
            <dd>{money(Math.max(0, account.cash))}</dd>
          </div>
          {account.market?.value != null && traded && (
            <div>
              <dt>Same money in {account.market.name}</dt>
              <dd>{money(account.market.value)}</dd>
            </div>
          )}
        </dl>
      )}
      {traded && progress && <HowItGoes of={progress} />}
      <More>
        {traded && <Curve curve={curve} mine="The rule" name={account?.market?.name} note="Both lines get the same money on the same days." />}
        {traded && <Trades trades={account!.trades} fees={false} />}
        <p className="fine">Practised since {day(rule.started)}, in an account of its own.</p>
        <p className="actions">
          <button
            type="button"
            disabled={busy}
            onClick={() => {
              if (confirm(`Stop practising "${title(rule)}"? Its trades are deleted. A backup is made first, which you can restore in Settings.`))
                send(`/${rule.id}`, "DELETE");
            }}
          >
            Stop this rule
          </button>
        </p>
      </More>
    </section>
  );
}

export function Rules() {
  const { data: fresh, error, reload: again } = useApi<Data>("/practice/rules");
  // Comes after the page, because the first look at a rule's past takes some seconds.
  const { data: newer, reload: follow } = useApi<Progress[]>("/practice/rules/progress");
  const [progress, setProgress] = useState<Progress[]>([]);
  const reload = () => {
    again();
    follow();
  };
  // Keep showing the last result while a new one is worked out.
  const [data, setData] = useState<Data>();
  useEffect(() => {
    if (fresh) setData(fresh);
  }, [fresh]);
  useEffect(() => {
    if (newer) setProgress(newer);
  }, [newer]);
  useEffect(() => {
    document.title = "Your rules | MMI";
  }, []);
  const hours = data?.rules.map((r) => r.account).find((a) => a.started);
  useWhileOpen(hours?.started ? hours : undefined, 60_000, reload);
  return (
    <>
      <PracticeHead part="rules">
        A rule says when to buy or sell, and you decide. Only pretend money moves, and nothing reaches a broker.
      </PracticeHead>
      {error && <Failed message={error} retry={reload} />}
      {!data && !error && <GhostRows />}
      {data?.rules.map((r) => <One key={r.id} rule={r} progress={progress.find((p) => p.id === r.id)} done={reload} />)}
      {data && <SideBySide rules={data.rules.map((rule) => ({ rule, title: title(rule) }))} progress={progress} />}
      {data && !data.rules.length && (
        <p className="notice">
          You practise no rule yet. <Link to="/practice/test">Test an idea</Link>, then press "Practise this rule" under its result.
        </p>
      )}
      {data && data.rules.length > 0 && (
        <p>
          {data.rules.length < data.most ? (
            <Link to="/practice/test">Test another idea</Link>
          ) : (
            <span className="fine">{data.most} rules is the most at once. Stop one to practise another.</span>
          )}
        </p>
      )}
    </>
  );
}
