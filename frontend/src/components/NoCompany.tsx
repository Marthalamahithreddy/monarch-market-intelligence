import { useEffect } from "react";
import { Link } from "react-router-dom";
import { useApi } from "../lib/api";
import type { Company } from "../lib/recent";

/** An address with a ticker that does not exist, with the ones that may be meant. */
export function NoCompany({ symbol }: { symbol: string }) {
  const { data } = useApi<Company[]>(`/search?q=${encodeURIComponent(symbol)}`);
  const close = data?.filter((c) => c.symbol !== symbol).slice(0, 5) ?? [];
  useEffect(() => {
    document.title = "No such ticker | MMI";
  }, []);
  return (
    <>
      <header className="page-head">
        <h1>No stock or fund has the ticker {symbol}</h1>
        <p>It may be mistyped, or no longer be traded. Search by name at the top left, or go to the <Link to="/">market map</Link>.</p>
      </header>
      {close.length > 0 && (
        <section>
          <h2>Did you mean one of these?</h2>
          <ul className="plain">
            {close.map((c) => (
              <li key={c.symbol}>
                <Link to={`/company/${c.symbol}`}>
                  <strong>{c.symbol}</strong> {c.name}
                </Link>
              </li>
            ))}
          </ul>
        </section>
      )}
    </>
  );
}
