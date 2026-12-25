import { useState } from "react";
import { type Newer, useApi } from "../lib/api";
import { UpdateButton } from "./UpdateButton";

const KEY = "mmi-seen-version";
const RELEASES = "https://github.com/Marthalamahithreddy/monarch-market-intelligence/releases/latest";
const seen = () => {
  try {
    return localStorage.getItem(KEY);
  } catch {
    return null;
  }
};

/** Says once that a newer version is out. Later puts it away until the next one. */
export function NewVersion() {
  const { data } = useApi<Newer>("/newer");
  const [put, setPut] = useState(seen);
  if (!data?.newer || data.newer === put) return null;
  const { newer } = data;
  return (
    <p className="setup-note">
      <span>
        <strong>MMI {newer} is out.</strong> You have {data.version}. Your trades and notes stay.
      </span>
      <UpdateButton from={data.version} to={newer} />
      <a href={RELEASES} target="_blank" rel="noreferrer">
        See what is new
      </a>
      <button
        type="button"
        className="link"
        onClick={() => {
          setPut(newer);
          try {
            localStorage.setItem(KEY, newer);
          } catch {
            // Storage is blocked, so the note comes back with the next page load.
          }
        }}
      >
        Later
      </button>
    </p>
  );
}
