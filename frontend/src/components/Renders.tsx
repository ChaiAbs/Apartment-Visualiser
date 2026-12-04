import { useState } from "react";
import type { Render } from "../types";
import { LoadingImg } from "./LoadingImg";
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
  const [loaded, setLoaded] = useState<Record<string, boolean>>({});
  if (!candidates.length) return <p className="muted">No renders yet.</p>;

  const selected = candidates.find((r) => r.id === pickedId) ?? candidates.find((r) => r.is_best) ?? candidates[0];
  const src = !labels && selected.plain_url ? selected.plain_url : selected.url;

  return (
    <div className="renders-view">
      <div className="hero">
        {/* both versions (with and without labels) load together, so the switch is instant;
            a spinner holds the space until the shown one has arrived, then it fades in */}
        <div className={`hero-image ${loaded[src] ? "loaded" : ""}`} onClick={() => onOpen(src)}>
          {!loaded[src] && <span className="spinner" />}
          {[selected.url, selected.plain_url].filter((s): s is string => !!s).map((s) => (
            <img key={s} src={s} alt={s === src ? "Selected render" : ""} className={s === src ? "cur" : "alt"}
              onLoad={() => setLoaded((l) => ({ ...l, [s]: true }))}
              onError={() => setLoaded((l) => ({ ...l, [s]: true }))} />
          ))}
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
              <LoadingImg className="thumb-img" src={r.plain_url ?? r.url} alt={`Render ${i + 1}`} />
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
