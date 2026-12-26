import { SITE } from "../lib/api";
import { Choose } from "./Setting";

export function PersonalisationSettings() {
  return (
    <section>
      <h2 data-part="Personalisation">Personalisation</h2>
      <Choose of="sidebar" title="Sidebar" hint="On a phone the pages are always tabs at the bottom." options={{ full: "Icons and names", icons: "Icons only" }} />
      <Choose of="side" title="Sidebar position" options={{ left: "Left", right: "Right" }} />
      <Choose
        of="density"
        title="Spacing"
        hint="Compact fits more rows on the screen."
        options={{ compact: "Compact", comfortable: "Comfortable", spacious: "Spacious" }}
      />
      <Choose of="size" title="Text size" options={{ small: "Small", normal: "Normal", large: "Large", larger: "Larger" }} />
      <Choose of="corners" title="Corners" options={{ square: "Square", soft: "Soft", round: "Round" }} />
      <Choose of="cards" title="Panels" options={{ shadow: "Shadow", outline: "Outline" }} />
      <Choose
        of="motion"
        title="Animation"
        hint="Subtle keeps short fades and leaves out larger movements."
        options={{ system: "Follow my computer", full: "Full", subtle: "Subtle", none: "None" }}
      />
      <Choose
        of="help"
        title="Help marks"
        hint="The small ? beside a term or a heading, which explains it."
        options={{ show: "Show", hide: "Hide" }}
      />
      {!SITE && (
        <>
          <Choose
            of="start"
            title="Open the app on"
            options={{ "/": "Market", "/watchlist": "Watchlist", "/portfolio": "Portfolio" }}
          />
          <Choose
            of="range"
            title="Price charts start with"
            options={{ "6 months": "6 months", "1 year": "1 year", "5 years": "5 years", "10 years": "10 years", "All years": "All" }}
          />
        </>
      )}
    </section>
  );
}
