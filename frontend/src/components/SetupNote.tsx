import { useState } from "react";
import { Link, useLocation } from "react-router-dom";
import { type Status, useApi } from "../lib/api";

const KEY = "mmi-setup-later";
const putOff = () => {
  try {
    return localStorage.getItem(KEY) === "yes";
  } catch {
    return false;
  }
};

/** The one thing a new copy still needs. Gone once it is done, or put off. */
export function SetupNote() {
  const { data } = useApi<Status>("/status");
  const [later, setLater] = useState(putOff);
  const { pathname } = useLocation();
  if (!data || data.sec || later || pathname === "/settings") return null;
  return (
    <p className="setup-note">
      <span>
        <strong>One step left.</strong> Add your name and email to read company filings from the SEC.
      </span>
      <Link to="/settings" state={{ part: "SEC filings" }}>
        Add them
      </Link>
      <button
        type="button"
        className="link"
        onClick={() => {
          setLater(true);
          try {
            localStorage.setItem(KEY, "yes");
          } catch {
            // Storage is blocked, so the note comes back with the next page load.
          }
        }}
      >
        Not now
      </button>
    </p>
  );
}
