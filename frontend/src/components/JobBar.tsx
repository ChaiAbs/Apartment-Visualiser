import { useEffect, useRef, useState } from "react";
import type { Job } from "../types";
import { creep } from "../progress";

// Two steps the user can see: first the 3D model (shown as soon as it's done), then the renders.
const STAGE_LABEL = { prepare: "Building the 3D model", render: "Making renders" } as const;
const STEP = { prepare: "Step 1 of 2", render: "Step 2 of 2" } as const;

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
  const pct = useSmooth(shown.id, shown.progress, running);
  return (
    <div className={`jobbar ${shown.status}`}>
      <div className="jobbar-top">
        <strong>{STAGE_LABEL[shown.stage]}</strong>
        <span className="muted">
          {STEP[shown.stage]}{shown.status === "queued" ? " · waiting to start" : ""}
        </span>
        <span className="pct">{Math.round(pct)}%</span>
        {running && (
          <button className="btn ghost small" onClick={onStop}>Stop</button>
        )}
      </div>
      <div className="track"><div className="fill" style={{ width: `${pct}%` }} /></div>
      <div className="jobbar-msg">{shown.error ?? shown.message}</div>
    </div>
  );
}

/**
 * The server only reports progress at real steps, and some steps (an AI call) take a minute.
 * Between reports the bar creeps forward on its own, slowing as it nears the next likely step,
 * so it never sits still and never runs ahead of the work. It never goes backwards.
 */
function useSmooth(jobId: number, real: number, running: boolean): number {
  const [shown, setShown] = useState(real);
  const since = useRef({ jobId, real, at: Date.now() });

  useEffect(() => {
    const s = since.current;
    if (s.jobId !== jobId) {
      since.current = { jobId, real, at: Date.now() };
      setShown(real);
    } else if (real !== s.real) {
      since.current = { jobId, real, at: Date.now() };
      setShown((v) => Math.max(v, real));
    }
  }, [jobId, real]);

  useEffect(() => {
    if (!running) return;   // finished or failed: stay where it got to
    const t = setInterval(() => {
      const s = since.current;
      setShown((v) => Math.max(v, creep(s.real, (Date.now() - s.at) / 1000)));
    }, 250);
    return () => clearInterval(t);
  }, [running, real]);

  return shown;
}
