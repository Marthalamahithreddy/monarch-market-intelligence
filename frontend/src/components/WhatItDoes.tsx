import type { About, Profile } from "../lib/api";
import { isThing } from "../lib/assets";
import { number } from "../lib/format";

const capital = (text: string) => text[0].toUpperCase() + text.slice(1);

/** One sentence and a few facts. The rest opens on request, sorted by topic. */
export function WhatItDoes({ about, profile }: { about: About; profile: Profile }) {
  const { employees, website, fund } = profile;
  const thing = isThing(profile.symbol);
  const site = website && new URL(website).hostname.replace(/^www\./, "");
  const facts: [string, React.ReactNode][] = [];
  if (about.year) facts.push([capital(about.began!), about.year]);
  if (about.base) facts.push(["Based in", about.base]);
  if (employees) facts.push(["Full-time employees", number(employees, 0)]);
  if (about.former) facts.push(["Former name", `${about.former}${about.renamed ? ` (until ${about.renamed})` : ""}`]);
  if (site) {
    facts.push([
      "Website",
      <a href={website} target="_blank" rel="noreferrer">
        {site}
      </a>,
    ]);
  }
  return (
    <section className="about">
      <h2 data-part="About">{thing ? "What it is" : fund ? "What the fund does" : "What the company does"}</h2>
      <p className="lead">{about.lead}</p>
      {facts.length > 0 && (
        <dl className="facts">
          {facts.map(([label, value]) => (
            <div key={label}>
              <dt>{label}</dt>
              <dd>{value}</dd>
            </div>
          ))}
        </dl>
      )}
      {about.topics.length > 0 && (
        <details>
          <summary>{thing ? "More about it" : fund ? "More about the fund" : "Products, customers and more"}</summary>
          <dl className="by-topic">
            {about.topics.map(({ label, items }) => (
              <div key={label}>
                {label && <dt>{label}</dt>}
                <dd>
                  <ul>
                    {items.map((item, i) => (
                      <li key={i}>{item}</li>
                    ))}
                  </ul>
                </dd>
              </div>
            ))}
          </dl>
        </details>
      )}
      <p className="fine">From Yahoo Finance, sorted by topic.</p>
    </section>
  );
}
