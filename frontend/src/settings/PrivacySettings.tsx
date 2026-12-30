const SENT: [string, string][] = [
  ["Yahoo Finance", "Tickers you look at, follow or own, to get prices. Never how much you have."],
  ["The SEC", "Which companies' and investors' filings to read, and the name and email you gave under SEC filings. If you look for a phrase in a company's older reports, the phrase too."],
  ["The Federal Reserve", "Requests for its calendar and its statements. Nothing about you."],
  ["The Bureau of Labor Statistics", "Only if you choose After inflation or open Goals: a request for the US inflation figures. Nothing about you."],
  ["Dartmouth College", "Only if you open Goals: a request for a file of US returns since 1926. Nothing about you or your goals."],
  ["Wikipedia, GitHub and Nasdaq", "Requests for the lists of US companies and funds. Nothing about you."],
  ["GitHub, once a day", "A request for the number of the newest MMI, unless you turn it off under Updates. If you press Update, the new version is downloaded from there. Nothing about you."],
  ["Alpha Vantage", "Only if you added its key: the key, and a ticker when Yahoo's price is late."],
  ["Telegram or your email provider", "Only if you set up alerts: the messages. They name companies you follow or own, conditions and prices you set, and what your practice rules say and practice orders did. If you also turn on sending your month, they hold what you gained, what it is worth and how your goals stand."],
];

/** Whoever adds a source of data adds it here. */
export function PrivacySettings() {
  return (
    <section>
      <h2 data-part="Privacy">Privacy</h2>
      <p className="prose">
        MMI has no account and no server of its own. Your trades, notes, watchlist and backups are files on this computer, and MMI does not
        collect how you use it.
      </p>
      <details>
        <summary>What leaves this computer</summary>
        <dl className="sent">
          {SENT.map(([to, what]) => (
            <div key={to}>
              <dt>{to}</dt>
              <dd>{what}</dd>
            </div>
          ))}
        </dl>
        <p className="fine">Each of them also sees your internet address, as every website does.</p>
      </details>
      <p className="fine">
        The files have no password of their own. Whoever can sign in as you on this computer can open them. If iCloud or OneDrive copies the
        folder they are in, it copies them too.
      </p>
    </section>
  );
}
