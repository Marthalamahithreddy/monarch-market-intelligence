import { useEffect } from "react";
import { useLocation } from "react-router-dom";
import { SectionBar } from "../components/SectionBar";
import { SITE } from "../lib/api";
import { resetAll, useTheme } from "../theme/theme";
import { AccessibilitySettings } from "./AccessibilitySettings";
import { AppearanceSettings } from "./AppearanceSettings";
import { BackupSettings } from "./BackupSettings";
import { ClockSettings } from "./ClockSettings";
import { PersonalisationSettings } from "./PersonalisationSettings";
import { PrivacySettings } from "./PrivacySettings";
import { ReminderSettings } from "./ReminderSettings";
import { SecSettings } from "./SecSettings";
import { Setting } from "./Setting";
import { SharingSettings } from "./SharingSettings";
import { StartingSettings } from "./StartingSettings";
import { SpaceSettings } from "./SpaceSettings";
import { TerminalSettings } from "./TerminalSettings";
import { UpdateSettings } from "./UpdateSettings";

export function Settings() {
  const { kept } = useTheme();
  useEffect(() => {
    document.title = "Settings | MMI";
  }, []);
  const { state } = useLocation();
  useEffect(() => {
    if (!state?.part) return;
    // The parts above load at different times and push it down, so follow it until it rests or the reader moves.
    const show = () => document.querySelector(`[data-part="${state.part}"]`)?.scrollIntoView({ behavior: "instant" });
    const grown = new ResizeObserver(show); // also runs once now, after the app has moved a new page to its top
    grown.observe(document.getElementById("main")!);
    const stop = () => grown.disconnect();
    const timer = setTimeout(stop, 3000);
    const moves = ["wheel", "touchmove", "keydown", "pointerdown"] as const;
    for (const kind of moves) addEventListener(kind, stop, { passive: true });
    return () => {
      stop();
      clearTimeout(timer);
      for (const kind of moves) removeEventListener(kind, stop);
    };
  }, [state]);
  // Whoever comes from the setup note came for this one.
  const first = !SITE && state?.part === "SEC filings" ? <SecSettings /> : null;
  return (
    <>
      <header className="page-head">
        <h1>Settings</h1>
        <p>
          {kept
            ? "Changes show at once and are kept in this browser."
            : "Your browser is blocking storage, so these changes last only until you close the page."}
        </p>
      </header>
      <SectionBar />
      {first}
      <AppearanceSettings />
      <PersonalisationSettings />
      <ClockSettings />
      <AccessibilitySettings />
      {!SITE && <StartingSettings />}
      {!SITE && <ReminderSettings />}
      {!SITE && !first && <SecSettings />}
      {!SITE && <BackupSettings />}
      {!SITE && <SharingSettings />}
      {!SITE && <SpaceSettings />}
      {!SITE && <UpdateSettings />}
      {!SITE && <TerminalSettings />}
      {!SITE && <PrivacySettings />}
      <section>
        <Setting title="Reset every setting" hint={SITE ? "Your saved themes stay." : "Your saved themes, watchlist, portfolio and reminders stay."}>
          <button type="button" onClick={resetAll}>
            Reset everything
          </button>
        </Setting>
      </section>
    </>
  );
}
