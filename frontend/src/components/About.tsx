import { useEffect } from "react";

const ROWS: [string, string, string, string, string, string][] = [
  ["Floor plan",
    "The PDF went to NanoBanana (an AI image model) as it was, with dimension lines, text and symbols",
    "Code draws a clean plan first: exact walls, floor in the brand finish, furniture placed, terraces paved, white outside",
    "The AI restyles a finished drawing instead of inventing one",
    "Building past NanoBanana, hallucination",
    "the AI guessed walls, finishes and layout. Now there's nothing to guess, and we know what the render should contain."],
  ["3D",
    "No 3D model, just an AI video of the render",
    "A real 3D model (Three.js) built from the PDF's walls, in metres",
    "You spin the real apartment, not a guess",
    "Geometry",
    "AI images get walls and sizes slightly wrong. The 3D comes from the drawing, so every wall is exact."],
  ["Checking renders",
    "Claude scored each render and its pick was final",
    "Code compares each render with the plan: walls kept, nothing invented, floor and brand colours",
    "Mistakes are measured, not judged by another AI",
    "Hallucination",
    "invented rooms or furniture are caught by measuring what appears outside the plan. The best render is shown first."],
  ["Brand",
    "Claude wrote a free-text brand summary into the prompt",
    "Claude fills a fixed list (colours, floor, walls, mood) used by both the 3D and the AI",
    "Every lot in a project gets the same finishes",
    "Brand fidelity, consistency",
    "one fixed list per project, and render colours are checked against it."],
  ["Users",
    "One shared workspace: two people overwrote each other",
    "Each visitor has their own projects",
    "Safe to share the link",
    "Full stack",
    "work is kept separate per visitor."],
  ["Database",
    "None. Each run overwrote the last one's files",
    "SQLite stores projects, jobs and renders",
    "Work survives a refresh",
    "Full stack",
    "every project and run is recorded."],
  ["Background workers",
    "Work ran while the page waited, with one shared progress bar",
    "A job queue run by background workers, with progress, retries and Stop per job",
    "The site stays responsive; several runs at once",
    "Running at scale",
    "hundreds of lots are queued and run side by side."],
  ["Frontend",
    "680 lines of plain JavaScript in one file",
    "React + TypeScript components",
    "Easier to change and test",
    "Full stack",
    "small, tested pieces instead of one big file."],
  ["Files",
    "Plans went to a public image host, because NanoBanana only takes images by web link",
    "Private folder per project; NanoBanana gets a link that expires in minutes",
    "Plans are never public",
    "Full stack",
    "unreleased plans stay private."],
  ["Tests",
    "One test script",
    "50 backend and 10 frontend tests on every push",
    "Changes don't silently break things",
    "Testing",
    "each part is checked automatically."],
];

export function About({ onClose }: { onClose: () => void }) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  return (
    <div className="about-back" onClick={onClose}>
      <div className="about" role="dialog" aria-label="About Apartment Visualiser" onClick={(e) => e.stopPropagation()}>
        <button className="about-close" onClick={onClose} aria-label="Close">×</button>
        <h2>About</h2>
        <p>
          Marketing renders for apartments take days and often get the layout wrong. Apartment Visualiser
          takes the floor plan, brand guide and reference photos and, in minutes, gives back a 3D model and renders
          that match the real walls.
        </p>
        <h3>What changed in v2</h3>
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
      </div>
    </div>
  );
}
