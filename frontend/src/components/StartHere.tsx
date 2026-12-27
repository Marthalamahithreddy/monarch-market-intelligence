import { Link } from "react-router-dom";
import { GoalCheck } from "./GoalCheck";

/** What each part of Portfolio holds, in the words of its headings. Shown until there is something to fill it with. */
const HOLDS = {
  overview: [
    ["Your gain", "What you made, and what the same money would be worth in the S&P 500, the NASDAQ or the Dow."],
    ["After inflation", "One press takes rising prices off your gain."],
    ["Spin-off help", "Adds the shares you received when a company you own split."],
  ],
  goals: [
    ["Your goals", "What you are saving for, and how your plan would have ended from every month since 1926."],
    ["Will your money last?", "How long your savings would have lasted while you live from them."],
  ],
  year: [["", "What you gained in one year, what it came from and what you sold. Made to be printed."]],
  risk: [
    ["What if it falls?", "Your shares in the falls of 2000, 2008, 2020 and 2022."],
    ["What you really own", "The companies inside your funds, added to your own shares."],
    ["What your funds cost", "The yearly fee of each fund in dollars, and over 10 and 20 years."],
    ["How spread out it is", "Your largest holding, and the kinds of business you own."],
  ],
  dividends: [["Dividend calendar", "What your shares should pay you over the next year, month by month."]],
  buying: [["Where should new money go?", "How to split new money to come closer to the mix you want, without selling."]],
  selling: [
    ["Sell check", "Your gain, how long you held the shares and the dates coming up, before you sell."],
    ["Did selling help?", "What the shares you sold did afterwards, next to the money you got."],
    ["Why you own them", "Your own reason for each stock, and what would prove you wrong."],
  ],
  trades: [
    ["Your trades", "Type them in, or drop in the file from your broker."],
    ["Regular purchases", "One line for an amount you put in every week or month. MMI fills in the rest."],
    ["Reinvested dividends", "The shares your broker bought with each dividend, filled in."],
    ["Match your broker", "Type how many shares it shows, and see what differs and why."],
    ["Cash and other things", "Savings, a home, or anything else you want to count."],
    ["Accounts", "Keep each broker, retirement account or family member apart."],
  ],
} as const;
type Part = keyof typeof HOLDS;

function Held({ part }: { part: Part }) {
  return HOLDS[part].map(([name, what]) => (
    <p key={what}>
      {name && <strong>{name}</strong>} {what}
    </p>
  ));
}

/** The overview of an empty portfolio: how to start, and everything there is. */
export function StartHere({ names, link }: { names: Record<Part, string>; link: (part: Part) => string }) {
  return (
    <>
      <section>
        <h2>Start with your trades</h2>
        <p className="prose">Most of this page is worked out from what you bought and sold. Goals work without any trades.</p>
        <p className="actions">
          <Link className="press main" to={link("trades")}>
            Add your trades
          </Link>
          <Link className="press" to={link("goals")}>
            Set a goal
          </Link>
        </p>
      </section>
      <GoalCheck />
      <section>
        <h2>What you find here</h2>
        <dl className="holds">
          {(Object.keys(HOLDS) as Part[]).map((part) => (
            <div key={part}>
              <dt>{part === "overview" ? names[part] : <Link to={link(part)}>{names[part]}</Link>}</dt>
              <dd>
                <Held part={part} />
              </dd>
            </div>
          ))}
        </dl>
      </section>
    </>
  );
}

/** One part that has nothing to show yet: what it will show, and what it needs. */
export function NotYet({ part, name, needs, add }: { part: Part; name: string; needs: string; add: string }) {
  return (
    <section>
      <h2>{name}</h2>
      <div className="holds">
        <Held part={part} />
      </div>
      <p>{needs}</p>
      <p className="actions">
        <Link className="press main" to={add}>
          Add your trades
        </Link>
      </p>
    </section>
  );
}
