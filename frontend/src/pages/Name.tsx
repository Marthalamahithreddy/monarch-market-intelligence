import { useEffect } from "react";
import { Link } from "react-router-dom";
import { SITE } from "../lib/api";

/** Where the name comes from. Each part links to the feature it explains. */
export function Name() {
  useEffect(() => {
    document.title = "Why Monarch | MMI";
  }, []);
  return (
    <>
      <header className="page-head">
        <h1>Why Monarch</h1>
        <p>A monarch butterfly is a good picture of how markets work, and of what this app tries to do.</p>
      </header>
      <section>
        <h2>Small changes matter</h2>
        <p className="prose">
          The meteorologist Edward Lorenz asked whether a butterfly's wings in Brazil could set off a tornado in Texas. His point
          was that tiny changes can have large effects that nobody can predict. So MMI shows you the small changes: a reworded risk, a new
          debt, a director buying shares. Its one look ahead, the Outlook, is marked as an estimate and says how far off it could be. <Link to="/changes">See what changed at a company</Link>
        </p>
      </section>
      <section>
        <h2>The journey is longer than one life</h2>
        <p className="prose">
          Monarchs migrate up to 3,000 miles, and it takes several generations to complete the round trip. Investing rewards the
          same patience, so MMI shows up to 20 years of a company, not only today's price.{" "}
          <Link to="/compare">Compare companies over the years</Link>
        </p>
      </section>
      <section>
        <h2>Companies change form</h2>
        <p className="prose">
          A caterpillar becomes a butterfly out of sight. A company can change just as quietly, in the pages of its reports. Write
          down why you own it, and MMI checks each new report against your reason.{" "}
          <Link to="/portfolio">Go to your portfolio</Link>
        </p>
      </section>
      <section>
        <h2>The wing</h2>
        <p className="prose">
          The market map borrows the monarch's wing: cells of colour that shrink to small spots towards the edge. You can choose its colours.{" "}
          <Link to="/settings">Make MMI your own</Link>
        </p>
        {!SITE && (
          <p className="fine">
            Charts: TradingView Lightweight Charts™, Copyright (c) 2025 <a href="https://www.tradingview.com/">TradingView, Inc.</a>
          </p>
        )}
      </section>
    </>
  );
}
