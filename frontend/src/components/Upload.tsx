import { useRef, useState } from "react";
import type { ProjectSummary } from "../types";

interface Props {
  onFile: (file: File, name: string, styleFrom: string) => Promise<void>;
  onCancel: () => void;
  projects: ProjectSummary[];
}

export function Upload({ onFile, onCancel, projects }: Props) {
  const input = useRef<HTMLInputElement>(null);
  const [name, setName] = useState("");
  const [styleFrom, setStyleFrom] = useState("");
  const [over, setOver] = useState(false);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const send = async (file?: File) => {
    if (!file) return;
    setSending(true);
    setError(null);
    try {
      await onFile(file, name, styleFrom);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setSending(false);
    }
  };

  return (
    <div className="welcome">
      <h1>New project</h1>
      <p className="muted">
        Upload a zip with the floor plan PDF, the brand guide PDF and some reference photos.
        The walls are read straight from the PDF, so the 3D model and the clean plan are exact.
        Furniture is placed by code, and photo-real renders start by themselves once the plan is read.
      </p>
      <label className="field">
        <span>Project name</span>
        <input
          value={name}
          onChange={(e) => setName(e.target.value)}
          placeholder="e.g. Ascent – Level 3, Apt 301 (optional, uses the zip name if empty)"
          maxLength={80}
        />
      </label>
      {projects.length > 0 && (
        <label className="field">
          <span>Same development as</span>
          <select value={styleFrom} onChange={(e) => setStyleFrom(e.target.value)}>
            <option value="">A new development (read its brand guide and photos)</option>
            {projects.map((p) => (
              <option key={p.id} value={p.id}>{p.name}</option>
            ))}
          </select>
          {styleFrom && (
            <span className="style-card">
              This lot reuses that project's style card (brand colours and finishes), and its chosen
              render is shown to NanoBanana as the style to match, so lots in one development look alike.
            </span>
          )}
        </label>
      )}
      <div
        className={`drop ${over ? "over" : ""}`}
        onClick={() => input.current?.click()}
        onDragOver={(e) => {
          e.preventDefault();
          setOver(true);
        }}
        onDragLeave={() => setOver(false)}
        onDrop={(e) => {
          e.preventDefault();
          setOver(false);
          send(e.dataTransfer.files[0]);
        }}
      >
        {sending ? <span className="spinner" /> : <strong>Drop a .zip here or click to choose</strong>}
        <span className="muted small">Plan PDF · brand guide PDF · reference photos</span>
      </div>
      {error && <p className="error">{error}</p>}
      <button className="btn ghost small cancel" onClick={onCancel} disabled={sending}>Cancel</button>
      <input ref={input} type="file" accept=".zip" hidden onChange={(e) => send(e.target.files?.[0])} />
    </div>
  );
}
