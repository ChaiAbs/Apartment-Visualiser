import { useState } from "react";
import type { Project } from "../types";

/** An image that shows a spinner in its place until it has loaded. */
function LoadingImg({ src, className, alt, onClick }: { src: string; className: string; alt: string; onClick: () => void }) {
  const [loaded, setLoaded] = useState(false);
  return (
    <div className={`img-wrap ${className} ${loaded ? "loaded" : ""}`} onClick={onClick}>
      {!loaded && <span className="spinner small" />}
      <img src={src} alt={alt} onLoad={() => setLoaded(true)} onError={() => setLoaded(true)} />
    </div>
  );
}

export function Sidebar({ project, onOpen }: { project: Project; onOpen: (url: string) => void }) {
  const { brand, geometry, finishes } = project.specs;
  const rooms = geometry?.rooms ?? [];
  const finishList = Object.entries(finishes ?? {}).filter(
    (e): e is [string, { description?: string; hex?: string }] => typeof e[1] === "object",
  );
  return (
    <aside className="sidebar">
      <section>
        <h3>Original plan</h3>
        {project.files.plan ? (
          <LoadingImg key={project.files.plan} className="plan" src={project.files.plan} alt="Original plan"
            onClick={() => onOpen(project.files.plan!)} />
        ) : <div className="placeholder"><span className="spinner small" /></div>}
      </section>

      {project.files.photos.length > 0 && (
        <section>
          <h3>Reference photos</h3>
          <div className="photos">
            {project.files.photos.slice(0, 9).map((p) => (
              <LoadingImg key={p} className="photo" src={p} alt="" onClick={() => onOpen(p)} />
            ))}
          </div>
        </section>
      )}

      {brand?.primary_colours?.length ? (
        <section>
          <h3>{brand.project || "Brand"}</h3>
          {project.style_from && <p className="style-card">Style card from {project.style_from.name} (same development)</p>}
          <div className="swatches">
            {brand.primary_colours.map((c) => (
              <div key={c.hex + c.name} className="swatch" title={c.usage}>
                <span style={{ background: c.hex }} />
                {c.name}
              </div>
            ))}
          </div>
        </section>
      ) : null}

      {rooms.length > 0 && (
        <section>
          <h3>
            Rooms{" "}
            <span className="muted small">
              {project.plan_source === "vector" ? "read from the PDF" : "read by Claude (scanned plan)"}
            </span>
          </h3>
          <ul className="rooms">
            {rooms.map((r, i) => (
              <li key={i}>
                <span>{r.name}</span>
                <span className="muted">{r.width_m ? `${r.width_m} × ${r.depth_m} m` : "—"}</span>
              </li>
            ))}
          </ul>
        </section>
      )}

      {finishList.length > 0 && (
        <section>
          <h3>Finishes <span className="muted small">from the photos</span></h3>
          <ul className="rooms">
            {finishList.map(([k, f]) => (
              <li key={k}>
                <span><i className="dot" style={{ background: f.hex }} />{k.replace(/_/g, " ")}</span>
                <span className="muted small clip">{f.description}</span>
              </li>
            ))}
          </ul>
        </section>
      )}
    </aside>
  );
}
