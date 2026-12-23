import "@fontsource-variable/commissioner/full.css";
import "./styles.css";
import { lazy, StrictMode, Suspense, useEffect } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, HashRouter, Link, Route, Routes, useLocation, useNavigate } from "react-router-dom";
import { Loading } from "./components/Bits";
import { Sidebar } from "./components/Sidebar";
import { DEMO } from "./lib/api";
import { WatchProvider } from "./lib/watch";
import { useTheme } from "./theme/theme";
import { Market } from "./pages/Market";

// Pages other than the market load when first opened, because the chart code is large.
const Changes = lazy(() => import("./pages/Changes").then((m) => ({ default: m.Changes })));
const Company = lazy(() => import("./pages/Company").then((m) => ({ default: m.Company })));
const Compare = lazy(() => import("./pages/Compare").then((m) => ({ default: m.Compare })));
const Portfolio = lazy(() => import("./pages/Portfolio").then((m) => ({ default: m.Portfolio })));
const Name = lazy(() => import("./pages/Name").then((m) => ({ default: m.Name })));
const Settings = lazy(() => import("./settings/Settings").then((m) => ({ default: m.Settings })));
const Status = lazy(() => import("./pages/Status").then((m) => ({ default: m.Status })));
const Tester = lazy(() => import("./pages/Tester").then((m) => ({ default: m.Tester })));
const Watchlist = lazy(() => import("./pages/Watchlist").then((m) => ({ default: m.Watchlist })));

// A static host cannot answer addresses like /company/AAPL, so the demo keeps the page after a #.
const Router = DEMO ? HashRouter : BrowserRouter;
const CODE = "https://github.com/Marthalamahithreddy/monarch-market-intelligence";

/** True once per tab. */
function firstOpen(): boolean {
  try {
    const first = !sessionStorage.getItem("mmi-open");
    sessionStorage.setItem("mmi-open", "yes");
    return first;
  } catch {
    return false;
  }
}

function App() {
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const { start } = useTheme().preferences;
  useEffect(() => {
    // Only when the app is opened. After that, Market means the market page.
    if (pathname === "/" && start !== "/" && firstOpen()) navigate(start, { replace: true });
  }, []);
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
        <Sidebar />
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
              <Route path="/settings" element={<Settings />} />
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
