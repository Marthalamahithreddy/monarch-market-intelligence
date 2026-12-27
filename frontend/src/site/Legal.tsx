import { type ReactNode, useEffect } from "react";
import { Link } from "react-router-dom";

const HOME = "https://github.com/Marthalamahithreddy/monarch-market-intelligence";

function Page({ title, about, children }: { title: string; about: string; children: ReactNode }) {
  useEffect(() => {
    document.title = `${title} | MMI`;
  }, [title]);
  return (
    <>
      <header className="page-head">
        <h1>{title}</h1>
        <p>{about}</p>
      </header>
      {children}
      <p className="fine">
        Last changed on December 27, 2026. Questions go to <a href={`${HOME}/issues`}>the project's page on GitHub</a>, where everyone can read them.
      </p>
    </>
  );
}

/** Whoever adds something that stores or sends data on the website changes this page. */
export function Privacy() {
  return (
    <Page title="Privacy" about="This website does not ask who you are, and does not follow what you do.">
      <section className="paper">
        <h2>This website</h2>
        <ul className="points">
          <li>It has no accounts, no advertising, no cookies and no visitor counting.</li>
          <li>Your choices, such as the theme and the last companies you opened, are kept in your own browser. They are never sent anywhere. Clearing this site's data in your browser removes them.</li>
          <li>
            GitHub hosts the website. Like every web host, it sees your internet address, and it can keep it to protect its service. See{" "}
            <a href="https://docs.github.com/en/site-policy/privacy-policies/github-general-privacy-statement">GitHub's privacy statement</a>.
          </li>
          <li>Links to other websites, such as the SEC, lead to pages with rules of their own.</li>
        </ul>
      </section>
      <section className="paper">
        <h2>The app</h2>
        <p>
          The app runs on your computer. Your trades, notes and watchlist stay there, and MMI has no server that could receive them. To get prices
          and filings, it asks sources such as Yahoo Finance and the SEC. The SEC also wants a name and an email address from everyone who
          reads its filings by program, so the app sends it the ones you type in. The app lists every source, and what each one learns, in Settings under Privacy.
        </p>
      </section>
    </Page>
  );
}

export function Terms() {
  return (
    <Page title="Terms" about="What you can expect from MMI, and what you cannot. They cover this website and the app.">
      <section className="paper">
        <h2>Not investment advice</h2>
        <p>
          MMI shows information and does sums. It does not know your situation, and nothing in it tells you to buy or sell. What you do with your money
          is your own decision. If you need advice, ask a licensed adviser.
        </p>
      </section>
      <section className="paper">
        <h2>Figures can be wrong</h2>
        <p>
          Prices and company accounts come from others and can be late, incomplete or wrong. Estimates rest on the past, which says little about what comes
          next. Before a large decision, check the figure at its source.
        </p>
      </section>
      <section className="paper">
        <h2>Free, and as it is</h2>
        <p>
          The software is free under the <a href={`${HOME}/blob/main/LICENSE`}>MIT License</a>. You may use, copy and change it. It comes without any
          warranty, and its author is not liable for losses from using it, as far as the law allows.
        </p>
      </section>
      <section className="paper">
        <h2>Other names</h2>
        <p>
          MMI is an independent project. It is not connected to the SEC, Yahoo, GitHub or any company it shows. Their names and data belong to them, and
          their own terms apply to that data. <Link to="/privacy">Read about privacy</Link>
        </p>
      </section>
    </Page>
  );
}
