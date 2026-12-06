import { useEffect } from "react";

const ROWS: [string, string, string, string, string][] = [
  ["Floor plan", "Sent to NanoBanana as it was",
    "Code reads walls, rooms and scale from the PDF, then draws a clean plan for the AI",
    "The AI can't move walls it's given exactly",
    "Building past NanoBanana: v1 handed the whole job to the image model. Now code does the measuring and the AI only adds the look."],
  ["3D", "AI video only",
    "A real 3D model in the browser (Three.js), built from the PDF's walls",
    "Geometry comes from the drawing, not a guess",
    "Geometry: AI outputs get wall positions and room sizes slightly wrong."],
  ["Checking renders", "Claude scored them and its pick was final",
    "Code checks every render (walls kept, nothing invented, floor colour, brand colours). The best is shown first; people choose by eye",
    "Mistakes are caught by measuring, not by asking an AI",
    "Hallucination: the AI adds rooms or furniture that aren't in the plan."],
  ["Brand", "Free-text summary",
    "Claude reads the brand guide and photos into a fixed format, used for the 3D finishes and the render instructions",
    "Each project looks like itself",
    "Brand fidelity and consistency: renders ignore the finishes, and two lots from one project look different."],
  ["Users", "One shared state, so two people overwrote each other",
    "Each visitor has their own projects",
    "Safe to share the link",
    "Full stack: the app has to work for more than one person at a time."],
  ["Database", "None, just fixed file names on disk",
    "SQLite stores projects, jobs and renders",
    "Work survives a refresh and you can come back to a project",
    "Full stack: results need to be kept, not lost on reload."],
  ["Background workers", "Work ran inside the request, with one shared progress feed",
    "A job queue with workers, per-job progress, retries and Stop",
    "Long AI calls don't hold up the site, and two people can run at once",
    "Running at scale: hundreds of lots means many long jobs running side by side."],
  ["Frontend", "About 680 lines of plain JavaScript",
    "React + TypeScript",
    "Easier to grow and test",
    "Full stack: the screen has to stay manageable as features grow."],
  ["Files", "Plans uploaded to a public image host",
    "A folder per project, shared only through short-lived links",
    "Private by default",
    "Full stack: developers' plans shouldn't be public."],
  ["Tests", "One script",
    "46 backend and 10 frontend tests, run on every push",
    "Changes don't silently break things",
    "Testing: showing how each part is checked."],
];

export function About({ onClose }: { onClose: () => void }) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  return (
    <div className="about-back" onClick={onClose}>
      <div className="about" role="dialog" aria-label="How v2 is built" onClick={(e) => e.stopPropagation()}>
        <button className="about-close" onClick={onClose} aria-label="Close">×</button>
        <h2>How v2 is built, and why</h2>
        <p className="muted">
          v1 was a one-week prototype: it sent the floor plan straight to NanoBanana and showed the result.
          v2 rebuilds it as a small full-stack product. Code reads the plan first, and AI only does the styling.
        </p>
        <div className="about-scroll">
          <table>
            <thead>
              <tr><th></th><th>v1</th><th>v2</th><th>Why it matters</th><th>Challenge it solves</th></tr>
            </thead>
            <tbody>
              {ROWS.map(([what, v1, v2, why, challenge]) => {
                const [name, ...rest] = challenge.split(": ");
                return (
                  <tr key={what}>
                    <th>{what}</th><td className="muted">{v1}</td><td>{v2}</td><td>{why}</td>
                    <td><b>{name}</b>: {rest.join(": ")}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
        <p className="small muted">
          <b>Next steps:</b> run hundreds of lots by swapping SQLite for Postgres and adding more workers,
          and measure the checks against renders a person has rated.
        </p>
      </div>
    </div>
  );
}
