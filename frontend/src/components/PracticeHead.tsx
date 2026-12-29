import type { CSSProperties, ReactNode } from "react";
import { Link, NavLink } from "react-router-dom";
import { useRulesWaiting } from "../lib/rules";
import { Help } from "./Help";

const PARTS = {
  account: { to: "/practice", name: "Your trades", help: "practice" },
  rules: { to: "/practice/rules", name: "Your rules", help: "rules" },
  test: { to: "/practice/test", name: "Test an idea", help: "tester" },
  replay: { to: "/practice/replay", name: "Replay", help: "replay" },
};
type Part = keyof typeof PARTS;

/** Testing one rule on one stock, or a whole mix. */
export function TestKinds({ kind }: { kind: "rule" | "mix" }) {
  return (
    <nav className="segments test-kinds" aria-label="What to test" style={{ "--n": 2, "--i": kind === "rule" ? 0 : 1 } as CSSProperties}>
      <NavLink to="/practice/test" end>
        A rule
      </NavLink>
      <NavLink to="/practice/mix">A mix</NavLink>
    </nav>
  );
}

/** The top of each part of the Practice page: own trades, practised rules, testing a rule, and replaying the past. */
export function PracticeHead({ part, help, children }: { part: Part; help?: string; children: ReactNode }) {
  const asking = useRulesWaiting();
  const money = <span className="sure not">pretend money</span>;
  return (
    <header className="page-head">
      <div className="chart-head">
        <h1>
          Practice {part !== "test" && money} <Help id={help ?? PARTS[part].help} />
          {/* A test uses no money at all. The room is kept, so that the parts beside it stay in one place. */}
          {part === "test" && <span style={{ visibility: "hidden" }}>{money}</span>}
        </h1>
        <nav className="segments" aria-label="Practice" data-numbers style={{ "--n": 4, "--i": Object.keys(PARTS).indexOf(part) } as CSSProperties}>
          {Object.entries(PARTS).map(([key, { to, name }]) => (
            <Link key={to} to={to} aria-current={key === part ? "page" : undefined}>
              {name}
            </Link>
          ))}
        </nav>
      </div>
      <p>{children}</p>
      {part !== "rules" && asking > 0 && (
        <p>
          <Link to="/practice/rules">{asking === 1 ? "One of your rules wants" : `${asking} of your rules want`} an answer</Link>
        </p>
      )}
    </header>
  );
}
