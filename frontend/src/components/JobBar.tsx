import type { Job } from "../types";

const STAGE_LABEL = { prepare: "Preparing", render: "Rendering", video: "Making the video" } as const;

interface Props {
  job: Job | null;
  last: Job | null;
  onStop: () => void;
}

/** Progress for this project's job only. */
export function JobBar({ job, last, onStop }: Props) {
  const shown = job ?? (last && last.status !== "done" ? last : null);
  if (!shown) return null;
  const running = shown.status === "queued" || shown.status === "running";
  return (
    <div className={`jobbar ${shown.status}`}>
      <div className="jobbar-top">
        <strong>{STAGE_LABEL[shown.stage]}</strong>
        <span className="muted">
          Job #{shown.id} · {shown.status === "queued" ? "waiting for a worker" : shown.status}
        </span>
        <span className="pct">{shown.progress}%</span>
        {running && (
          <button className="btn ghost small" onClick={onStop}>Stop</button>
        )}
      </div>
      <div className="track"><div className="fill" style={{ width: `${shown.progress}%` }} /></div>
      <div className="jobbar-msg">{shown.error ?? shown.message}</div>
    </div>
  );
}
