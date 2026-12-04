import { useEffect, useRef, useState } from "react";
import type { Job } from "../types";
import { capFor, creep, overall, SPLIT } from "../progress";

const STAGE_LABEL = { prepare: "Building the 3D model", render: "Making renders" } as const;

interface Props {
  job: Job | null;
  last: Job | null;
  onStop: () => void;
}

/**
 * One bar for the whole run, split in two: the 3D model, then the renders.
 * It only ever moves forward during a run.
 */
export function JobBar({ job, last, onStop }: Props) {
  const shown = job ?? (last && last.status !== "done" ? last : null);
  const running = !!shown && (shown.status === "queued" || shown.status === "running");
  const pct = useForwardOnly(shown, running);
  if (!shown) return null;

  const onRenders = shown.stage === "render";
  return (
    <div className={`jobbar ${shown.status}`}>
      <div className="jobbar-top">
        <strong>{STAGE_LABEL[shown.stage]}</strong>
        {shown.status === "queued" && <span className="muted">waiting to start</span>}
        <span className="pct">{Math.round(pct)}%</span>
        {running && <button className="btn ghost small" onClick={onStop}>Stop</button>}
      </div>
      <div className="track split">
        <div className="fill" style={{ width: `${pct}%` }} />
        <div className="divider" style={{ left: `${SPLIT}%` }} />
      </div>
      <div className="sections">
        <span style={{ width: `${SPLIT}%` }} className={onRenders ? "done" : "on"}>
          3D model{onRenders ? " ✓" : ""}
        </span>
        <span className={onRenders ? "on" : ""}>Renders</span>
      </div>
      <div className="jobbar-msg">{shown.error ?? shown.message}</div>
    </div>
  );
}

/**
 * The server only reports progress at real steps, and some (an AI call) take a minute.
 * Between reports the bar creeps forward, slowing as it goes, never past its section.
 * It never moves backwards during a run: it only starts again from the real value
 * after the bar was hidden, or after a job that failed or was stopped.
 */
function useForwardOnly(job: Job | null, running: boolean): number {
  const real = job ? overall(job.stage, job.progress) : 0;
  const cap = job ? capFor(job.stage) : 95;
  const [shown, setShown] = useState(real);
  const last = useRef({ id: job?.id ?? null, status: job?.status ?? null, real, at: Date.now() });

  useEffect(() => {
    const l = last.current;
    const newRun = !job || (job.id !== l.id && (l.status === "failed" || l.status === "stopped" || l.id === null));
    if (newRun) setShown(real);
    else setShown((v) => Math.max(v, real));
    if (real !== l.real || job?.id !== l.id) last.current = { ...l, real, at: Date.now() };
    last.current.id = job?.id ?? null;
    last.current.status = job?.status ?? null;
  }, [job?.id, job?.status, real]);

  useEffect(() => {
    if (!running) return;   // finished or failed: stay where it got to
    const t = setInterval(() => {
      const l = last.current;
      setShown((v) => Math.max(v, creep(l.real, (Date.now() - l.at) / 1000, cap)));
    }, 250);
    return () => clearInterval(t);
  }, [running, cap]);

  return shown;
}
