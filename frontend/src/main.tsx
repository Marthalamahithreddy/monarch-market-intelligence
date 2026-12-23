import "@fontsource-variable/archivo/wdth.css";
import "./styles.css";
import { StrictMode, useEffect } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, HashRouter, Link, NavLink, Route, Routes, useLocation, useNavigate } from "react-router-dom";
import { Search } from "./components/Search";
import { DEMO } from "./lib/api";
import { useWatchlist, WatchProvider } from "./lib/watch";
import { Changes } from "./pages/Changes";
import { Company } from "./pages/Company";
import { Compare } from "./pages/Compare";
import { Market } from "./pages/Market";
import { Status } from "./pages/Status";
import { Tester } from "./pages/Tester";
import { Watchlist } from "./pages/Watchlist";

// A static host cannot answer addresses like /company/AAPL, so the demo keeps the page after a #.
const Router = DEMO ? HashRouter : BrowserRouter;
const CODE = "https://github.com/Marthalamahithreddy/monarch-market-intelligence";

function App() {
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const moving = useWatchlist().data?.stocks.filter((s) => s.big).length ?? 0;
  useEffect(() => {
    // Braces matter: newer browsers return a promise here, which React would call as a cleanup.
    window.scrollTo(0, 0);
  }, [pathname]);
  return (
    <>
      <a
        className="skip"
        href="#main"
        onClick={(e) => {
          e.preventDefault();
          document.getElementById("main")?.focus();
        }}
      >
        Skip to content
      </a>
      {DEMO && (
        <p className="demo-note">
          <strong>Demo: all prices are simulated, not real.</strong> Company financials are real, from SEC filings.{" "}
          <a href={CODE}>See the code</a>
        </p>
      )}
      <div className="top">
        <Link to="/" className="brand" aria-label="Monarch Market Intelligence, home">
          <span className="brand-full">Monarch Market Intelligence</span>
          <span className="brand-short">MMI</span>
        </Link>
        <nav aria-label="Main">
          <NavLink to="/" end>
            Market
          </NavLink>
          <NavLink to="/watchlist">
            Watchlist
            {moving > 0 && (
              <span className="count">
                {moving}
                <span className="hidden"> with a big move</span>
              </span>
            )}
          </NavLink>
          <NavLink to="/changes">What changed</NavLink>
          <NavLink to="/compare">Compare</NavLink>
          <NavLink to="/test">Strategy tester</NavLink>
        </nav>
        <Search label="Find a company" placeholder="Company or ticker" onPick={(s) => navigate(`/company/${s}`)} />
      </div>
      <main id="main" tabIndex={-1}>
        <Routes>
          <Route path="/" element={<Market />} />
          <Route path="/company/:symbol" element={<Company />} />
          <Route path="/watchlist" element={<Watchlist />} />
          <Route path="/changes" element={<Changes />} />
          <Route path="/changes/:symbol" element={<Changes />} />
          {!DEMO && <Route path="/status" element={<Status />} />}
          <Route path="/compare" element={<Compare />} />
          <Route path="/test" element={<Tester />} />
          <Route
            path="*"
            element={
              <p className="notice">
                There is no page here. <Link to="/">Go to the market map</Link>
              </p>
            }
          />
        </Routes>
      </main>
      <footer>
        For research and learning only, not investment advice.{" "}
        {DEMO
          ? "Prices, returns and valuations in this demo are simulated and say nothing about the real companies' shares."
          : "Prices come from Yahoo Finance and can be delayed or wrong."}{" "}
        This app cannot place trades. {!DEMO && <Link to="/status">Data status</Link>}
      </footer>
    </>
  );
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <Router>
      <WatchProvider>
        <App />
      </WatchProvider>
    </Router>
  </StrictMode>,
);
