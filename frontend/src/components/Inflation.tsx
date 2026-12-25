import { useState } from "react";
import type { Inflation } from "../lib/api";
import { monthName, percent } from "../lib/format";
import { Help } from "./Help";
import { dollars } from "./Owned";
import { Segments } from "./Segments";

const KEY = "mmi-after-inflation";
const CHOICES = { before: "Before inflation", after: "After inflation" };

/** Whether to show gains after inflation. The portfolio and the year share the choice. */
export function useReal(): [boolean, (real: boolean) => void] {
  const [real, setReal] = useState(() => {
    try {
      return localStorage.getItem(KEY) === "yes";
    } catch {
      return false;
    }
  });
  return [
    real,
    (to) => {
      setReal(to);
      try {
        if (to) localStorage.setItem(KEY, "yes");
        else localStorage.removeItem(KEY);
      } catch {
        // It still counts until the page is closed.
      }
    },
  ];
}

export function RealSwitch({ real, onChange }: { real: boolean; onChange: (real: boolean) => void }) {
  return (
    <>
      <span className="fine">
        Show gains <Help id="inflation" />
      </span>
      <Segments label="Show gains" options={CHOICES} value={real ? "after" : "before"} onChange={(to) => onChange(to === "after")} />
    </>
  );
}

/** What was taken off, and up to when. `during` completes "Prices rose 3% ...". */
export function TakenOff({ by, during, money }: { by: Inflation; during: string; money: string }) {
  if (by.rose == null) return <p className="prose">There is no inflation figure for this year yet, so nothing is taken off.</p>;
  const still = Math.abs(by.rose) < 0.05;
  return (
    <p className="prose">
      {still ? `Prices have hardly moved ${during}` : `Prices ${by.rose > 0 ? "rose" : "fell"} about ${percent(Math.abs(by.rose), 1)} ${during}`}
      {Math.abs(by.cost) >= 0.5 && `, which ${by.cost > 0 ? "takes" : "adds"} ${dollars(Math.abs(by.cost))} ${by.cost > 0 ? "off" : "to"} your result`}. Earlier
      amounts are in {money}. Inflation is counted up to {monthName(by.until)}.
    </p>
  );
}
