import type { Render } from "../types";

interface Props {
  candidates: Render[];
  pickedId: number | null;
  locked: boolean;
  onPick: (id: number) => void;
  onOpen: (url: string) => void;
}

/** All candidates side by side with the judge's scores. The user can overrule the judge. */
export function Renders({ candidates, pickedId, locked, onPick, onOpen }: Props) {
  if (!candidates.length) return <p className="muted">No renders yet.</p>;
  return (
    <div className="renders">
      {candidates.map((r, i) => {
        const picked = r.id === pickedId;
        return (
          <figure key={r.id} className={`render ${picked ? "picked" : ""}`}>
            <img src={r.url} alt={`Candidate ${i + 1}`} onClick={() => onOpen(r.url)} />
            <figcaption>
              <div className="score-row">
                <span className="score">{r.total}/20</span>
                {r.is_best && <span className="tag">Judge's pick</span>}
                {picked && <span className="tag accent">Going to video</span>}
              </div>
              <div className="muted small">
                Layout {r.structural}/10 · Nothing invented {r.hallucinations}/10
              </div>
              <p className="small">{r.notes}</p>
              {!picked && (
                <button className="btn ghost small" disabled={locked} onClick={() => onPick(r.id)}>
                  Use this one
                </button>
              )}
            </figcaption>
          </figure>
        );
      })}
    </div>
  );
}
