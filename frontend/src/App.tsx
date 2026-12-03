import { useEffect, useMemo, useState } from "react";
import { api, ApiError } from "./api";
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

type Tab = "clean" | "model" | "renders" | "video";

const projectFromHash = () => window.location.hash.match(/^#\/p\/(\w+)/)?.[1] ?? null;
const creatingFromHash = () => window.location.hash === "#/new";

export default function App() {
  const [projectId, setProjectId] = useState<string | null>(projectFromHash);
  const [creating, setCreating] = useState(creatingFromHash);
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
  const palette = useMemo(() => paletteFrom(project?.specs), [project?.specs]);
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

  // move to the tab that matches what just finished
  useEffect(() => {
    if (stage === "renders_ready" || stage === "rendering") setTab("renders");
  }, [stage]);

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

  const upload = async (file: File, name: string, styleFrom: string) => {
    const { project_id } = await api.upload(file, name, styleFrom);
    open(project_id);
  };

  const start = async (kind: "render") => {
    if (!project) return;
    setNotice(null);
    try {
      await api.startJob(project.id, kind);
      await refresh();
    } catch (e) {
      setNotice((e as Error).message);
    }
  };

  const saveWalkthrough = async (video: Blob) => {
    if (!project) return;
    await api.saveWalkthrough(project.id, video);
    await refresh();
    setTab("video");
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
        <div className="brand" onClick={() => open(null)} role="link" title="All projects">
          <span className="mark">PR<b>i</b>MAX</span>
          <span className="sub">Apartment Visualiser</span>
        </div>
        <div className="actions">
          {project && stage !== "preparing" && stage !== "prepare_failed" && (
            <>
              <button className="btn" disabled={working} onClick={() => start("render")}>
                {candidates.length ? "New renders" : "Make renders"}
              </button>
            </>
          )}
          {projectId && (
            <button className="btn ghost" onClick={() => open(null)}>← All projects</button>
          )}
        </div>
      </header>

      {!projectId && !creating && <Projects projects={projects} onOpen={open} onNew={newProject} />}
      {!projectId && creating && <Upload onFile={upload} onCancel={() => open(null)} projects={(projects ?? []).filter((p) => p.status === "ready")} />}
      {projectId && error && (
        <p className="error pad">
          {error === "Project not found"
            ? "This project is gone. On the free server, projects are wiped whenever it restarts or wakes from sleep. Upload the zip again from All projects."
            : error}
        </p>
      )}

      {project && (
        <>
        <h2 className="project-title">{project.name}</h2>
        <div className="workspace">
          <Sidebar project={project} onOpen={setLightbox} />
          <main>
            <JobBar
              job={project.active_job}
              last={project.last_job}
              onStop={() => project.active_job && api.stopJob(project.active_job.id).then(refresh)}
            />
            {notice && <p className="notice">{notice}</p>}
            {stage === "prepare_failed" && (
              <p className="error">This upload couldn't be prepared: {project.last_job?.error}</p>
            )}

            <nav className="tabs">
              {([
                ["model", "3D model"],
                ["clean", "Plans"],
                ["renders", `Renders${candidates.length ? ` (${candidates.length})` : ""}`],
                ["video", "Video"],
              ] as [Tab, string][]).map(([key, text]) => (
                <button key={key} className={tab === key ? "on" : ""} onClick={() => setTab(key)}>
                  {text}
                </button>
              ))}
            </nav>

            <section className="stage">
              {tab === "model" && (model
                ? <ModelViewer model={model} floorColour={hex("floor")} wallColour={hex("walls")}
                    palette={palette} onRecorded={saveWalkthrough} />
                : <Empty text={stage === "preparing" ? "Reading the walls from the PDF…"
                    : project.plan_source === "raster" ? "This plan is a scan, so there are no wall lines to build 3D from."
                    : "No 3D model yet."} />)}

              {tab === "clean" && (project.files.plan_clean
                ? <div className="compare">
                    <figure><figcaption>Original PDF</figcaption><img src={project.files.plan!} alt="" /></figure>
                    {project.files.plan_styled
                      ? <figure>
                          <figcaption>Drawn by code and sent to NanoBanana: exact walls, furniture placed, brand colours. It only restyles this</figcaption>
                          <img src={project.files.plan_styled} alt="" />
                        </figure>
                      : <figure><figcaption>Clean plan</figcaption><img src={project.files.plan_clean} alt="" /></figure>}
                  </div>
                : <Empty text="Preparing the clean plan…" />)}

              {tab === "renders" && (stage === "rendering" && !candidates.length
                ? <Empty text="NanoBanana is restyling three versions; each is checked by code as it comes back…" spin />
                : candidates.length
                  ? <Renders candidates={candidates} pickedId={project.picked_render} locked={working}
                      onPick={pick} onOpen={setLightbox} />
                  : <Empty text="Press “Make renders”: NanoBanana restyles the furnished plan, and code checks every result." />)}

              {tab === "video" && (
                <div className="videos">
                  {project.files.walkthrough ? (
                    <figure className="video-block">
                      <figcaption>
                        <strong>3D walkthrough</strong>
                        <span className="muted small"> · recorded from the 3D model, so walls and rooms are exact</span>
                      </figcaption>
                      <div className="video">
                        <video src={project.files.walkthrough} autoPlay loop muted playsInline controls />
                        <div className="video-side">
                          <a className="btn ghost small" href={project.files.walkthrough} download>Download walkthrough</a>
                          <button className="btn ghost small" onClick={() => setTab("model")}>Record again</button>
                        </div>
                      </div>
                    </figure>
                  ) : (
                    <Empty text="Open the 3D model tab and press “Record walkthrough” for a free video with exact walls." />
                  )}
                </div>
              )}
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

function Empty({ text, spin }: { text: string; spin?: boolean }) {
  return <div className="empty">{spin && <span className="spinner" />}<p>{text}</p></div>;
}
