import { useEffect } from "react";
import { Link } from "react-router-dom";
import { Failed, Loading } from "../components/Bits";
import { type Status as Data, useApi } from "../lib/api";
import { moment } from "../lib/format";

export function Status() {
  const { data, error, reload } = useApi<Data>("/status");
  useEffect(() => {
    document.title = "Data status | MMI";
  }, []);
  if (error) return <Failed message={error} retry={reload} />;
  if (!data) return <Loading>Checking the data sources.</Loading>;
  return (
    <>
      <header className="page-head">
        <h1>Data status</h1>
        <p>Where the numbers come from, and when each source last answered. If one fails, the app shows its last saved copy.</p>
      </header>
      {data.feeds.length === 0 ? (
        <p className="notice">No source has been used yet. Open the market page, then come back.</p>
      ) : (
        <div className="scroll" tabIndex={0} role="region" aria-label="Data sources">
          <table className="ledger">
            <thead>
              <tr>
                <th scope="col">Source</th>
                <th scope="col">Now</th>
                <th scope="col">Last worked</th>
                <th scope="col">Last problem</th>
              </tr>
            </thead>
            <tbody>
              {data.feeds.map((f) => (
                <tr key={f.name}>
                  <th scope="row">{f.name}</th>
                  <td>{f.working ? "Working" : <strong className="error">Failing</strong>}</td>
                  <td>{f.ok_at ? moment(f.ok_at) : "Never"}</td>
                  <td>{f.failed_at ? `${moment(f.failed_at)}: ${f.error}` : "None"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <section>
        <h2>Optional extras</h2>
        <ul className="plain">
          <li>
            Backup prices: {data.backup ? "on, from Alpha Vantage." : "off. Add a free Alpha Vantage key to .env to turn them on."}
          </li>
          <li>
            Alerts outside the browser:{" "}
            {data.alerts.length ? `on, by ${data.alerts.join(" and ")}.` : "off. Add Telegram or email settings to .env to turn them on."}
          </li>
          <li>
            SEC filings:{" "}
            {data.sec ? (
              "on."
            ) : (
              <>
                off.{" "}
                <Link to="/settings" state={{ part: "SEC filings" }}>
                  Add your name and email
                </Link>{" "}
                to turn them on.
              </>
            )}
          </li>
        </ul>
      </section>
    </>
  );
}
