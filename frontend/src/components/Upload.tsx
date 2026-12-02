import { useRef, useState } from "react";

interface Props {
  onFile: (file: File) => Promise<void>;
}

export function Upload({ onFile }: Props) {
  const input = useRef<HTMLInputElement>(null);
  const [over, setOver] = useState(false);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const send = async (file?: File) => {
    if (!file) return;
    setSending(true);
    setError(null);
    try {
      await onFile(file);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setSending(false);
    }
  };

  return (
    <div className="welcome">
      <h1>Floor plan to furnished render and 3D, in one flow</h1>
      <p className="muted">
        Upload a zip with the floor plan PDF, the brand guide PDF and some reference photos.
        The walls are read straight from the PDF, so the 3D model and the clean plan are exact.
        AI only adds finishes, furniture and style.
      </p>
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
      <input ref={input} type="file" accept=".zip" hidden onChange={(e) => send(e.target.files?.[0])} />
    </div>
  );
}
