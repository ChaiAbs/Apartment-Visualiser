import { useCallback, useEffect, useState } from "react";
import { api } from "./api";
import type { Project } from "./types";

/**
 * Loads a project and keeps it fresh: while a job is running it asks the
 * server every second ("how is my job?"), then stops asking.
 */
export function useProject(projectId: string | null) {
  const [project, setProject] = useState<Project | null>(null);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    if (!projectId) return;
    try {
      setProject(await api.getProject(projectId));
      setError(null);
    } catch (e) {
      setError((e as Error).message);
    }
  }, [projectId]);

  useEffect(() => {
    setProject(null);
    refresh();
  }, [refresh]);

  const running = project?.active_job != null || project?.status === "preparing";
  useEffect(() => {
    if (!running) return;
    const t = setInterval(refresh, 1000);
    return () => clearInterval(t);
  }, [running, refresh]);

  return { project, error, refresh, setProject };
}
