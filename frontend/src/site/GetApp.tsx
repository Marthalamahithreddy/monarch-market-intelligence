import { useEffect, useState } from "react";
import { Link, useLocation } from "react-router-dom";
import company from "../../../docs/mmi-company.png";
import falls from "../../../docs/mmi-falls.png";
import outlook from "../../../docs/mmi-outlook.png";
import portfolio from "../../../docs/mmi-portfolio.png";
import practice from "../../../docs/mmi-practice.png";
import watchlist from "../../../docs/mmi-watchlist.png";

const DOWNLOAD = "https://github.com/Marthalamahithreddy/monarch-market-intelligence/releases/latest/download/MMI.zip";
const HOW = "https://github.com/Marthalamahithreddy/monarch-market-intelligence#get-the-live-app";

const LINE = "curl -fsSL https://marthalamahithreddy.github.io/monarch-market-intelligence/install.sh | sh";

/** How to install it. Both ways are always shown, because people also read this on another computer. */
function Install() {
  const [copied, setCopied] = useState(false);
  return (
    <div className="install">
      <section>
        <h2>On a Mac</h2>
        <p>Open Terminal: press ⌘ and Space, and type Terminal. Paste this line there and press Return. It asks for no password.</p>
        <div className="line">
          <code tabIndex={0}>{LINE}</code>
          <button
            type="button"
            onClick={() =>
              navigator.clipboard.writeText(LINE).then(
                () => setCopied(true),
                () => setCopied(false),
              )
            }
          >
            {copied ? "Copied" : "Copy"}
          </button>
        </div>
        <p className="fine">
          For a Mac with an Apple chip (M1 or newer). It gets about 130 MB, and MMI opens a few minutes later. <a href={HOW}>You can also install it without Terminal</a>.
        </p>
      </section>
      <section>
        <h2>On Windows</h2>
        <p>Download MMI, unzip it where it can stay, and double-click Start MMI. If Windows blocks it, choose More info, then Run anyway.</p>
        <p className="actions">
          <a className="button" href={DOWNLOAD}>
            Download MMI
          </a>
        </p>
      </section>
    </div>
  );
}

/** What the app has and this website cannot, because it needs prices of its own or a place to keep yours. */
const PARTS = [
  { picture: company, title: "Every US stock", text: "Its price, whether that is normal for it, and up to 20 years of accounts on one page." },
  { picture: outlook, title: "An outlook with reasons", text: "Bullish or bearish, how sure that is, and what could prove it wrong. Marked as an estimate." },
  { picture: portfolio, title: "Your own portfolio", text: "Add your trades and see how they did against an S&P 500 fund. They stay on your computer." },
  { picture: falls, title: "What if it falls", text: "What a crash like 2008 or 2020 could do to the shares you own." },
  { picture: practice, title: "Practice with pretend money", text: "Real prices, real fees and no risk, kept apart from your own trades." },
  { picture: watchlist, title: "A watchlist that tells you", text: "Big moves, new filings and coming results for the stocks you follow." },
];
/** Addresses of the app that lead here. */
const ASKED: Record<string, string> = {
  "/watchlist": "The watchlist",
  "/portfolio": "The portfolio",
  "/practice": "The practice portfolio",
  "/practice/rules": "Practising a rule",
  "/practice/test": "Testing an idea",
  "/practice/replay": "Replay the past",
  "/status": "Data status",
};

export function GetApp() {
  const asked = ASKED[useLocation().pathname];
  useEffect(() => {
    document.title = "Get the live app | MMI";
  }, []);
  return (
    <>
      <header className="page-head">
        <h1>Get the live app</h1>
        <p>
          {asked && `${asked} is in the app, not on this website. `}
          The app is free, runs on your own Mac or Windows computer, and needs no account.
        </p>
      </header>
      <Install />
      <p className="actions">
        <Link to="/guide">Read the guide</Link>
      </p>
      <div className="tour">
        {PARTS.map(({ picture, title, text }, i) => (
          <section key={title}>
            <h2>{title}</h2>
            <p>{text}</p>
            <a href={picture} target="_blank" rel="noreferrer" aria-label={`Open the picture of ${title.toLowerCase()}`}>
              <img src={picture} alt="" loading={i ? "lazy" : undefined} />
            </a>
          </section>
        ))}
      </div>
    </>
  );
}
