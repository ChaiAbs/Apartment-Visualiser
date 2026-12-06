import { useEffect, useMemo, useState } from "react";
import { api, ApiError } from "./api";
import { About } from "./components/About";
import { JobBar } from "./components/JobBar";
import { ModelViewer } from "./components/ModelViewer";
import { Renders } from "./components/Renders";
import { Sidebar } from "./components/Sidebar";
import { Projects } from "./components/Projects";
import { Upload } from "./components/Upload";
import { paletteFrom } from "./palette";
import { busy, latestCandidates, stageOf } from "./stage";
import type { Model3D, ProjectSummary } from "./types";
import { useProject } from "./useProject";

type Tab = "model" | "renders";

const projectFromHash = () => window.location.hash.match(/^#\/p\/(\w+)/)?.[1] ?? null;
const creatingFromHash = () => window.location.hash === "#/new";

export default function App() {
  const [projectId, setProjectId] = useState<string | null>(projectFromHash);
  const [creating, setCreating] = useState(creatingFromHash);
  const [about, setAbout] = useState(false);
  const [projects, setProjects] = useState<ProjectSummary[] | null>(null);
  const { project, error, refresh, setProject } = useProject(projectId);
  const [model, setModel] = useState<Model3D | null>(null);
  const [tab, setTab] = useState<Tab>("model");
  const [lightbox, setLightbox] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const stage = stageOf(project);
  const working = busy(stage);
  const candidates = project ? latestCandidates(project) : [];
  const finishes = project?.specs.finishes ?? {};
  // the page re-fetches the project every second while a job runs; compare the colours by value
  // so the 3D view isn't rebuilt (and its camera reset) when nothing actually changed
  const specsKey = JSON.stringify(project?.specs ?? null);
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const palette = useMemo(() => paletteFrom(project?.specs), [specsKey]);
  const hex = (k: string) => {
    const f = finishes[k];
    return typeof f === "object" && f?.hex ? f.hex : undefined;
  };

  useEffect(() => {
    const onHash = () => {
      setProjectId(projectFromHash());
      setCreating(creatingFromHash());
    };
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);

  useEffect(() => {
    api.listProjects().then(setProjects).catch(() => {});
  }, [projectId, project?.status]);

  // the 3D model only depends on the plan, so load it once per project
  useEffect(() => {
    setModel(null);
    if (project?.files.model) api.getModel(project.files.model).then(setModel).catch(() => {});
  }, [project?.id, project?.files.model]);

  const open = (id: string | null) => {
    window.location.hash = id ? `#/p/${id}` : "#/";
    setProjectId(id);
    setCreating(false);
    setTab("model");
  };

  const newProject = () => {
    window.location.hash = "#/new";
    setProjectId(null);
    setCreating(true);
  };

  const upload = async (file: File, name: string) => {
    const { project_id } = await api.upload(file, name);
    open(project_id);
  };

  const start = async (kind: "render" | "regenerate", renderId?: number) => {
    if (!project) return;
    setNotice(null);
    try {
      await api.startJob(project.id, kind, renderId);
      await refresh();
    } catch (e) {
      setNotice((e as Error).message);
    }
  };

  const pick = async (renderId: number) => {
    if (!project) return;
    try {
      const r = await api.pick(project.id, renderId, project.version);
      setProject({ ...project, picked_render: r.picked_render, version: r.version });
      setNotice(null);
    } catch (e) {
      setNotice(e instanceof ApiError && e.status === 409
        ? "Someone changed this project since you loaded it. Reloaded with the latest."
        : (e as Error).message);
      refresh();
    }
  };

  return (
    <div className="app">
      <header className="top">
        <div className="brand">
          <span className="mark" role="link" title="All projects" onClick={() => open(null)}>Apartment Visualiser</span>
          <span className="sub">built for PRiMAX</span>
        </div>
        <div className="actions">
          {projectId && (
            <button className="btn ghost small-btn" onClick={() => open(null)}>← All projects</button>
          )}
          <button className="btn ghost small-btn" onClick={() => setAbout(true)}>About</button>
        </div>
      </header>
      {about && <About onClose={() => setAbout(false)} />}

      {!projectId && !creating && <Projects projects={projects} onOpen={open} onNew={newProject} />}
      {!projectId && creating && <Upload onFile={upload} onCancel={() => open(null)} />}
      {projectId && error && (
        <p className="error pad">
          {error === "Project not found"
            ? "This project is gone. On the free server, projects are wiped whenever it restarts or wakes from sleep. Upload the zip again from All projects."
            : error}
        </p>
      )}

      {projectId && !project && !error && (
        <div className="opening">
          <span className="spinner" />
          <p className="pulse">Opening the project…</p>
        </div>
      )}

      {project && (
        <>
        <h2 className="project-title">{project.name}</h2>
        <div className="workspace">
          <Sidebar project={project} onOpen={setLightbox} />
          <main>
            {/* remaking one render is shown on its button and thumbnail, not with the big progress bar */}
            <JobBar
              job={project.active_job?.stage === "regenerate" ? null : project.active_job}
              last={project.last_job?.stage === "regenerate" ? null : project.last_job}
              modelReady={!!project.files.model}
              onStop={() => project.active_job && api.stopJob(project.active_job.id).then(refresh)}
            />
            {notice && <p className="notice">{notice}</p>}
            {stage === "prepare_failed" && (
              <p className="error">This upload couldn't be prepared: {project.last_job?.error}</p>
            )}

            <nav className="tabs">
              {([
                ["model", "3D model"],
                ["renders", stage === "rendering" || stage === "preparing" ? "AI renders…"
                  : candidates.length ? `AI renders (${candidates.length})` : "AI renders"],
              ] as [Tab, string][]).map(([key, text]) => (
                <button key={key} className={tab === key ? "on" : ""} onClick={() => setTab(key)}>
                  {text}
                </button>
              ))}
            </nav>

            <section className="stage">
              {/* the 3D model is shown once step 1 is fully done, with its real colours, never halfway */}
              {tab === "model" && (model && stage !== "preparing"
                ? <ModelViewer model={model} floorColour={hex("floor")} wallColour={hex("walls")} palette={palette} />
                : stage === "preparing" ? <Empty working text="Building the 3D model…" />
                : <Empty text={project.plan_source === "raster" ? "This plan is a scan, so there are no wall lines to build 3D from."
                    : "No 3D model yet."} />)}

              {tab === "renders" && (candidates.length && stage !== "rendering"
                ? <Renders candidates={candidates} pickedId={project.picked_render}
                    locked={stage === "preparing"}
                    onPick={pick} onOpen={setLightbox}
                    regenerating={project.regenerating}
                    regenFailed={project.last_job?.stage === "regenerate" && project.last_job.status === "failed"
                      ? project.last_job.target_render ?? null : null}
                    regenerationsLeft={project.regenerations_left}
                    onRegenerate={(id) => start("regenerate", id)} />
                : stage === "rendering" || stage === "preparing"
                  ? <Empty working text={stage === "preparing"
                      ? "AI renders start once the 3D model is ready…"
                      : "Making 3 renders…"} />
                  : project.plan_source === "raster"
                    ? <Empty text="This plan is a scan, so renders can't be checked against its walls." />
                    : <div className="empty">
                        <p>No renders yet.</p>
                        <button className="btn" disabled={working} onClick={() => start("render")}>Make renders</button>
                      </div>)}
            </section>
          </main>
        </div>
        </>
      )}

      {lightbox && (
        <div className="lightbox" onClick={() => setLightbox(null)}>
          <img src={lightbox} alt="" />
        </div>
      )}
    </div>
  );
}

/** A quiet placeholder; while work is running, its line pulses in orange (the progress bar shows the detail). */
function Empty({ text, working }: { text: string; working?: boolean }) {
  return <div className="empty"><p className={working ? "pulse" : ""}>{text}</p></div>;
}
