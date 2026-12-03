import { useState } from "react";
import type { Checks, Render } from "../types";

interface Props {
  candidates: Render[];
  pickedId: number | null;
  locked: boolean;
  onPick: (id: number) => void;
  onOpen: (url: string) => void;
}

type View = "final" | "ai" | "check";

const ROWS: { key: keyof Checks; label: string; show: (c: Checks) => string; ok: (c: Checks) => boolean }[] = [
  { key: "walls_kept", label: "Walls kept", show: (c) => `${Math.round(c.walls_kept * 100)}%`, ok: (c) => !c.fails.includes("walls_kept") },
  { key: "invented", label: "Added to empty floor", show: (c) => `${(c.invented * 100).toFixed(1)}%`, ok: (c) => !c.fails.includes("invented") },
  { key: "floor_de", label: "Floor vs finish (ΔE)", show: (c) => `${Math.round(c.floor_de)}`, ok: (c) => !c.fails.includes("floor_de") },
  { key: "brand_kept", label: "Brand colours kept", show: (c) => `${Math.round(c.brand_kept * 100)}%`, ok: (c) => !c.fails.includes("brand_kept") },
];

/**
 * Every candidate with the code checks that scored it. "Final" has the real walls and room
 * names painted back on; "AI output" is what the model returned; "Checked" shows what was flagged.
 */
export function Renders({ candidates, pickedId, locked, onPick, onOpen }: Props) {
  const [view, setView] = useState<View>("final");
  if (!candidates.length) return <p className="muted">No renders yet.</p>;
  const passed = candidates.filter((r) => r.checks?.passed).length;
  return (
    <div className="renders-wrap">
      <div className="renders-head">
        <span className="muted small">
          {passed} of {candidates.length} passed every check. The best that passed is chosen automatically.
        </span>
        <span className="seg">
          {(["final", "ai", "check"] as View[]).map((v) => (
            <button key={v} className={view === v ? "on" : ""} onClick={() => setView(v)}>
              {{ final: "Final", ai: "AI output", check: "What was flagged" }[v]}
            </button>
          ))}
        </span>
      </div>
      <div className="renders">
        {candidates.map((r, i) => {
          const picked = r.id === pickedId;
          const src = (view === "ai" && r.ai_url) || (view === "check" && r.check_url) || r.url;
          const c = r.checks;
          return (
            <figure key={r.id} className={`render ${picked ? "picked" : ""}`}>
              <img src={src} alt={`Candidate ${i + 1}`} onClick={() => onOpen(src)} />
              <figcaption>
                <div className="score-row">
                  <span className="score">{r.total}/100</span>
                  {c && <span className={`tag ${c.passed ? "pass" : "fail"}`}>{c.passed ? "Passed" : "Failed"}</span>}
                  {picked && <span className="tag accent">Chosen</span>}
                </div>
                {c ? (
                  <ul className="checks">
                    {ROWS.map((row) => (
                      <li key={row.key} className={row.ok(c) ? "ok" : "bad"}>
                        <span>{row.ok(c) ? "✓" : "✗"} {row.label}</span>
                        <span>{row.show(c)}</span>
                      </li>
                    ))}
                  </ul>
                ) : <p className="small">{r.notes}</p>}
                {!picked && (
                  <button className="btn ghost small" disabled={locked} onClick={() => onPick(r.id)}>
                    Choose this one
                  </button>
                )}
              </figcaption>
            </figure>
          );
        })}
      </div>
    </div>
  );
}
