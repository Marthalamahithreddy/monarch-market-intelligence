import "@fontsource-variable/commissioner/full.css";
import "./styles.css";
import { lazy, StrictMode, Suspense, useEffect } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, HashRouter, Link, NavLink, Route, Routes, useLocation, useNavigate } from "react-router-dom";
import { Loading } from "./components/Bits";
import { Icon, Mark } from "./components/Icons";
import { Search } from "./components/Search";
import { DEMO } from "./lib/api";
import { switchTheme, useTheme } from "./lib/theme";
import { useWatchlist, WatchProvider } from "./lib/watch";
import { Market } from "./pages/Market";

// Pages other than the market load when first opened, because the chart code is large.
const Changes = lazy(() => import("./pages/Changes").then((m) => ({ default: m.Changes })));
const Company = lazy(() => import("./pages/Company").then((m) => ({ default: m.Company })));
const Compare = lazy(() => import("./pages/Compare").then((m) => ({ default: m.Compare })));
const Portfolio = lazy(() => import("./pages/Portfolio").then((m) => ({ default: m.Portfolio })));
const Name = lazy(() => import("./pages/Name").then((m) => ({ default: m.Name })));
const Status = lazy(() => import("./pages/Status").then((m) => ({ default: m.Status })));
const Tester = lazy(() => import("./pages/Tester").then((m) => ({ default: m.Tester })));
const Watchlist = lazy(() => import("./pages/Watchlist").then((m) => ({ default: m.Watchlist })));

// A static host cannot answer addresses like /company/AAPL, so the demo keeps the page after a #.
const Router = DEMO ? HashRouter : BrowserRouter;
const CODE = "https://github.com/Marthalamahithreddy/monarch-market-intelligence";

const PAGES = [
  { to: "/", icon: "market", full: "Market", short: "Market" },
  { to: "/watchlist", icon: "watchlist", full: "Watchlist", short: "Watch" },
  { to: "/portfolio", icon: "portfolio", full: "Portfolio", short: "Portfolio" },
  { to: "/changes", icon: "changes", full: "What changed", short: "Changes" },
  { to: "/compare", icon: "compare", full: "Compare", short: "Compare" },
  { to: "/test", icon: "test", full: "Strategy tester", short: "Test" },
] as const;

function App() {
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const theme = useTheme();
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
      <div className={DEMO ? "shell demo" : "shell"}>
        <div className="rail">
          <Link to="/" className="brand flare" aria-label="Monarch Market Intelligence, home">
            <Mark />
            <span>Monarch Market Intelligence</span>
          </Link>
          <Search label="Find a company" placeholder="Find a company" pages={PAGES} onPick={(s) => navigate(`/company/${s}`)} onPage={navigate} />
          <nav aria-label="Main">
            {PAGES.map(({ to, icon, full, short }) => (
              <NavLink key={to} to={to} end={to === "/"}>
                <Icon name={icon} />
                <span className="full">{full}</span>
                <span className="short">{short}</span>
                {icon === "watchlist" && moving > 0 && (
                  <span className="count">
                    {moving}
                    <span className="hidden"> with a big move</span>
                  </span>
                )}
              </NavLink>
            ))}
          </nav>
          <button type="button" className="theme" onClick={(e) => switchTheme(e.currentTarget)}>
            <Icon name={theme === "dark" ? "light" : "dark"} />
            <span className="full">{theme === "dark" ? "Light mode" : "Dark mode"}</span>
            <span className="hidden short">{theme === "dark" ? "Light mode" : "Dark mode"}</span>
          </button>
        </div>
        <div>
          {DEMO && (
            <p className="demo-note">
              <strong>Demo: all prices are simulated, not real.</strong> Company financials are real, from SEC filings.{" "}
              <a href={CODE}>See the code</a>
            </p>
          )}
          <main id="main" tabIndex={-1}>
            <Suspense fallback={<Loading>Loading.</Loading>}>
<Routes>
              <Route path="/" element={<Market />} />
              <Route path="/company/:symbol" element={<Company />} />
              <Route path="/watchlist" element={<Watchlist />} />
              <Route path="/portfolio" element={<Portfolio />} />
              <Route path="/changes" element={<Changes />} />
              <Route path="/changes/:symbol" element={<Changes />} />
              {!DEMO && <Route path="/status" element={<Status />} />}
              <Route path="/name" element={<Name />} />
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
</Suspense>
          </main>
          <footer>
            <span>
              For research and learning only, not investment advice.{" "}
            {DEMO
              ? "Prices, returns and valuations in this demo are simulated and say nothing about the real companies' shares."
              : "Prices come from Yahoo Finance and can be delayed or wrong."}{" "}
            This app cannot place trades. <Link to="/name">Why Monarch?</Link> {!DEMO && <Link to="/status">Data status</Link>}
            </span>
            <span>
              Charts: TradingView Lightweight Charts, copyright 2025 <a href="https://www.tradingview.com/">TradingView, Inc.</a>
            </span>
          </footer>
        </div>
      </div>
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
