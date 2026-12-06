import { useEffect, useRef, useState } from "react";
import type { Job } from "../types";
import { capFor, creep, overall, phaseOf, SECTIONS, sectionOf, type Phase } from "../progress";

const TITLE: Record<Phase, string> = {
  plan: "Reading the floor plan",
  style: "Reading the brand guide and photos",
  renders: "Making renders",
};

interface Props {
  job: Job | null;
  last: Job | null;
  modelReady: boolean;
  onStop: () => void;
}

/**
 * One bar for the whole run, in two sections: 3D model, then renders.
 * The title says what's happening now; finished sections get a tick. It only moves forward.
 */
export function JobBar({ job, last, modelReady, onStop }: Props) {
  const shown = job ?? (last && last.status !== "done" ? last : null);
  const running = !!shown && (shown.status === "queued" || shown.status === "running");
  const phase = shown ? phaseOf(shown.stage, modelReady) : "plan";
  const real = shown ? overall(shown.stage, shown.progress, modelReady) : 0;
  const pct = useForwardOnly(shown, real, capFor(phase), running);
  if (!shown) return null;

  const at = sectionOf(phase);
  return (
    <div className={`jobbar ${shown.status}`}>
      <div className="jobbar-top">
        <strong>{TITLE[phase]}</strong>
        {shown.status === "queued" && <span className="muted">waiting to start</span>}
        <span className="pct">{Math.round(pct)}%</span>
        {running && <button className="btn ghost small" onClick={onStop}>Stop</button>}
      </div>
      <div className="track split">
        <div className="fill" style={{ width: `${pct}%` }} />
        {SECTIONS.slice(0, -1).map((s) => <div key={s.key} className="divider" style={{ left: `${s.end}%` }} />)}
      </div>
      <div className="sections">
        {SECTIONS.map((s, i) => {
          const start = i === 0 ? 0 : SECTIONS[i - 1].end;
          return (
            <span key={s.key} style={{ width: `${s.end - start}%` }} className={i < at ? "done" : i === at ? "on" : ""}>
              <b className="step-no">{String(i + 1).padStart(2, "0")}/</b> {s.label}{i < at ? " ✓" : ""}
            </span>
          );
        })}
      </div>
      <div className="jobbar-msg">{shown.error ?? shown.message}</div>
    </div>
  );
}

/**
 * The server only reports progress at real steps, and some (an AI call) take a minute.
 * Between reports the bar creeps forward, slowing as it goes, never into the next section.
 * It never moves backwards during a run: it only starts again from the real value
 * after the bar was hidden, or after a job that failed or was stopped.
 */
function useForwardOnly(job: Job | null, real: number, cap: number, running: boolean): number {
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
