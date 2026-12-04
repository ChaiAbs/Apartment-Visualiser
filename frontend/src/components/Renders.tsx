import { useState } from "react";
import type { Render } from "../types";
import { Switch } from "./Switch";

interface Props {
  candidates: Render[];
  pickedId: number | null;
  locked: boolean;
  onPick: (id: number) => void;
  onRetry: () => void;
  onOpen: (url: string) => void;
}

/**
 * The selected render big, with a labels switch and a download button. The other renders sit
 * below as thumbnails: click one to make it the selected render. The checks still run behind
 * the scenes to choose which one is shown first, but nothing about them is on screen.
 */
export function Renders({ candidates, pickedId, locked, onPick, onRetry, onOpen }: Props) {
  const [labels, setLabels] = useState(true);
  if (!candidates.length) return <p className="muted">No renders yet.</p>;

  const selected = candidates.find((r) => r.id === pickedId) ?? candidates.find((r) => r.is_best) ?? candidates[0];
  const src = !labels && selected.plain_url ? selected.plain_url : selected.url;

  return (
    <div className="renders-view">
      <div className="hero">
        <div className="hero-image" onClick={() => onOpen(src)}>
          <img src={src} alt="Selected render" />
        </div>
        <aside className="hero-side">
          <div className="switches">
            <Switch label="Labels" on={labels} onChange={setLabels} disabled={!selected.plain_url} />
          </div>
          <a className="btn" href={src} download={`render-${selected.id}${labels ? "" : "-no-labels"}.jpg`}>
            Download
          </a>
          <button className="btn ghost small" disabled={locked} onClick={onRetry}>Make 3 more</button>
        </aside>
      </div>

      {candidates.length > 1 && (
        <div className="thumbs">
          {candidates.map((r, i) => (
            <button
              key={r.id}
              className={`thumb ${r.id === selected.id ? "on" : ""}`}
              disabled={locked}
              onClick={() => r.id !== selected.id && onPick(r.id)}
              title="Show this one"
            >
              <img src={r.plain_url ?? r.url} alt={`Render ${i + 1}`} />
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
