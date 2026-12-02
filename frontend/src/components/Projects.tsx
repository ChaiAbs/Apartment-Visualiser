import type { ProjectSummary } from "../types";

const STATUS: Record<string, string> = { preparing: "Preparing", ready: "Ready", failed: "Failed" };

interface Props {
  projects: ProjectSummary[] | null;
  onOpen: (id: string) => void;
  onNew: () => void;
}

export function Projects({ projects, onOpen, onNew }: Props) {
  return (
    <div className="projects">
      <div className="projects-head">
        <h1>Projects</h1>
        <button className="btn" onClick={onNew}>+ New project</button>
      </div>

      {projects === null ? (
        <p className="muted">Loading…</p>
      ) : projects.length === 0 ? (
        <div className="empty-card">
          <p><strong>No projects yet</strong></p>
          <p className="muted">
            A project is one apartment: its floor plan PDF, brand guide and reference photos.
            Create one to get a clean plan, a furnished 3D model with a walkthrough video, and photo-real renders.
          </p>
          <button className="btn" onClick={onNew}>Create your first project</button>
        </div>
      ) : (
        <ul className="project-list">
          {projects.map((p) => (
            <li key={p.id}>
              <button onClick={() => onOpen(p.id)}>
                <span className="project-name">{p.name}</span>
                <span className={`badge ${p.status}`}>{STATUS[p.status] ?? p.status}</span>
                <span className="muted small">
                  {new Date(p.created_at * 1000).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" })}
                </span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
