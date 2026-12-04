import { useState } from "react";
import type { Checks, Render } from "../types";
import { Switch } from "./Switch";

interface Props {
  candidates: Render[];
  pickedId: number | null;
  locked: boolean;
  onPick: (id: number) => void;
  onRetry: () => void;
  onOpen: (url: string) => void;
}

const ROWS: { key: string; label: string; show: (c: Checks) => string }[] = [
  { key: "walls_kept", label: "Walls kept", show: (c) => `${Math.round(c.walls_kept * 100)}%` },
  { key: "invented", label: "Added to empty floor", show: (c) => `${(c.invented * 100).toFixed(1)}%` },
  { key: "floor_de", label: "Floor vs finish (ΔE)", show: (c) => `${Math.round(c.floor_de)}` },
  { key: "brand_kept", label: "Brand colours kept", show: (c) => `${Math.round(c.brand_kept * 100)}%` },
];

function CheckList({ c }: { c: Checks }) {
  return (
    <ul className="checks">
      {ROWS.map((row) => {
        const ok = !c.fails.includes(row.key);
        return (
          <li key={row.key} className={ok ? "ok" : "warn"}>
            <span>{ok ? "✓" : "!"} {row.label}</span>
            <span>{row.show(c)}</span>
          </li>
        );
      })}
    </ul>
  );
}

/** "3 of 4 checks met": what the checks found, without a pass/fail grade. */
function Verdict({ r }: { r: Render }) {
  if (!r.checks) return null;
  const met = ROWS.length - r.checks.fails.length;
  return (
    <span className="score-row">
      <span className="score">{met} of {ROWS.length} checks met</span>
      {r.checks.passed && <span className="tag pass">All clear</span>}
    </span>
  );
}

/**
 * The selected render big, with switches for room labels and for what the checks flagged
 * (the flagged layer is only for looking; downloads never include it). The other candidates
 * sit below as thumbnails: clicking one makes it the selected render.
 */
export function Renders({ candidates, pickedId, locked, onPick, onRetry, onOpen }: Props) {
  const [labels, setLabels] = useState(true);
  const [flagged, setFlagged] = useState(false);
  if (!candidates.length) return <p className="muted">No renders yet.</p>;

  const selected = candidates.find((r) => r.id === pickedId) ?? candidates.find((r) => r.is_best) ?? candidates[0];
  const src = !labels && selected.plain_url ? selected.plain_url : selected.url;
  const passed = candidates.filter((r) => r.checks?.passed).length;

  return (
    <div className="renders-view">
      <div className="renders-head">
        <span className="muted small">
          {passed > 0
            ? `${passed} of ${candidates.length} met every check.`
            : `Showing the closest of ${candidates.length}. Try again for new versions.`}
        </span>
        <button className="btn ghost small" disabled={locked} onClick={onRetry}>Try again</button>
      </div>

      <div className="hero">
        <div className="hero-image" onClick={() => onOpen(src)}>
          <img src={src} alt="Selected render" />
          {flagged && selected.flags_url && <img className="flags" src={selected.flags_url} alt="" />}
        </div>
        <aside className="hero-side">
          <Verdict r={selected} />
          {selected.checks ? <CheckList c={selected.checks} /> : <p className="small muted">{selected.notes}</p>}
          <div className="switches">
            <Switch label="Labels" on={labels} onChange={setLabels} disabled={!selected.plain_url} />
            <Switch label="Show flagged" on={flagged} onChange={setFlagged} disabled={!selected.flags_url} />
          </div>
          {flagged && (
            <p className="small muted">
              <span className="key red" /> added to empty floor <span className="key blue" /> wall lost
            </p>
          )}
          <a className="btn" href={src} download={`render-${selected.id}${labels ? "" : "-no-labels"}.jpg`}>
            Download
          </a>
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
              <Verdict r={r} />
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
