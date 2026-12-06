import { useEffect } from "react";

const ROWS: [string, string, string, string, string, string][] = [
  ["Floor plan",
    "The PDF plan was turned into an image and sent to NanoBanana (an AI image model) as it was",
    "Code reads walls, rooms and scale from the PDF first, then draws a clean plan for the AI",
    "The walls are fixed before the AI sees the plan",
    "Building past NanoBanana",
    "the AI was doing the whole job, including guessing the layout. v2 lets code do the measuring, and the AI only adds the look."],
  ["3D",
    "No 3D model. NanoBanana's picture was turned into a short AI video",
    "A real 3D model in the browser (Three.js), built from the PDF's walls in metres",
    "You can spin the actual apartment, not a guess of it",
    "Geometry",
    "AI pictures get wall positions and room sizes slightly wrong. v2 builds the 3D from the drawing, so every wall is where the architect put it."],
  ["Checking renders",
    "Claude looked at each AI picture and gave it a score; its pick was final",
    "Code compares every render with the plan: walls kept, nothing invented, floor colour, brand colours. The best is shown first; people choose by eye",
    "Mistakes are measured, not judged by another AI",
    "Hallucination",
    "the AI adds rooms or furniture that aren't in the plan. v2 measures how much of each render is outside the real walls and ranks renders by it."],
  ["Brand",
    "Claude wrote a free-text summary of the brand guide, pasted into the prompt",
    "Claude reads the brand guide and photos into a fixed list (colours, floor, walls, mood), used for both the 3D finishes and the AI instructions",
    "Every lot from a project gets the same finishes",
    "Brand fidelity and consistency",
    "renders ignore the finishes, and two lots from one project look different. v2 fixes the brand into one list and checks the render's colours against it."],
  ["Users",
    "Everyone shared one workspace, so two people at once overwrote each other",
    "Each visitor has their own projects",
    "Safe to share the link",
    "Full stack",
    "the app has to work for more than one person. v2 keeps each visitor's work separate."],
  ["Database",
    "No database. Results were saved over fixed file names, so each run replaced the last",
    "SQLite stores projects, jobs and renders",
    "Work survives a refresh, and you can come back to a project",
    "Full stack",
    "results were lost on reload. v2 records every project and run."],
  ["Background workers",
    "The work ran while the page waited, with one progress bar shared by everyone",
    "A job queue: workers pick up jobs in the background, each with its own progress, retries and Stop",
    "Long AI calls don't hold up the site, and two people can run at once",
    "Running at scale",
    "hundreds of lots means many long jobs at once. v2 queues them and runs them side by side."],
  ["Frontend",
    "About 680 lines of plain JavaScript in one file",
    "React + TypeScript, split into components",
    "Easier to change and test",
    "Full stack",
    "one big file got hard to change. v2 splits the screen into small tested pieces."],
  ["Files",
    "NanoBanana only accepts images by web link, so v1 uploaded each plan to a public image-hosting site to get one",
    "Each project has its own folder on our server. NanoBanana gets a link that only works for a few minutes",
    "Developers' plans are never public",
    "Full stack",
    "unreleased floor plans were left on a public site. v2 keeps them private."],
  ["Tests",
    "One test script",
    "46 backend and 10 frontend tests, run on every push",
    "Changes don't silently break things",
    "Testing",
    "no way to know if a change broke something. v2 tests each part automatically."],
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
        <div className="about-scroll">
          <table>
            <thead>
              <tr><th></th><th>v1</th><th>v2</th><th>Why it matters</th><th>Challenge it solves</th></tr>
            </thead>
            <tbody>
              {ROWS.map(([what, v1, v2, why, name, how]) => (
                <tr key={what}>
                  <th>{what}</th><td className="muted">{v1}</td><td>{v2}</td><td>{why}</td>
                  <td><b>{name}</b>: {how}</td>
                </tr>
              ))}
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
