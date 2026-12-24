import type { CSSProperties, ReactNode } from "react";
import { Link, NavLink } from "react-router-dom";
import { useRulesWaiting } from "../lib/rules";
import { Help } from "./Help";

const PARTS = {
  account: { to: "/practice", name: "Your trades", help: "practice" },
  rules: { to: "/practice/rules", name: "Your rules", help: "rules" },
  test: { to: "/practice/test", name: "Test an idea", help: "tester" },
};
type Part = keyof typeof PARTS;

/** The top of each part of the Practice page: own trades, practised rules, and testing a rule on the past. */
export function PracticeHead({ part, children }: { part: Part; children: ReactNode }) {
  const asking = useRulesWaiting();
  return (
    <header className="page-head">
      <div className="chart-head">
        <h1>
          Practice {part !== "test" && <span className="sure not">pretend money</span>} <Help id={PARTS[part].help} />
        </h1>
        <nav className="segments" aria-label="Practice" style={{ "--n": 3, "--i": Object.keys(PARTS).indexOf(part) } as CSSProperties}>
          {Object.values(PARTS).map(({ to, name }) => (
            <NavLink key={to} to={to} end>
              {name}
            </NavLink>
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
