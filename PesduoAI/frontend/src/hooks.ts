import { useCallback, useEffect, useRef, useState } from 'react';
import { request, type Job } from './api';

export function useResource<T>(path: string | null) {
  const [current, setCurrent] = useState<{ path: string | null; data?: T; error?: string }>({ path: null });
  const [revision, setRevision] = useState(0);
  useEffect(() => {
    if (!path) return;
    const controller = new AbortController();
    request<T>(path, { signal: controller.signal }).then(
      data => { if (!controller.signal.aborted) setCurrent({ path, data }); },
      (error: Error) => { if (!controller.signal.aborted) setCurrent({ path, error: error.message }); },
    );
    return () => controller.abort();
  }, [path, revision]);
  const data = current.path === path ? current.data : undefined;
  const error = current.path === path ? current.error : undefined;
  return {
    data, error, loading: Boolean(path) && data === undefined && !error,
    refresh: useCallback((quiet = false) => { if (!quiet) setCurrent({ path: null }); setRevision(value => value + 1); }, []),
  };
}

export function useJob(key: string, complete: (job: Job) => void) {
  const storage = 'pesduo.job.' + key;
  const [job, setJob] = useState<Job | null>(null);
  const [jobId, setJobId] = useState(() => sessionStorage.getItem(storage));
  const [error, setError] = useState<string | null>(null);
  const callback = useRef(complete);
  callback.current = complete;
  useEffect(() => {
    if (!jobId) return;
    const controller = new AbortController();
    let timer: number | undefined;
    async function poll() {
      try {
        const result = await request<Job>('/jobs/' + jobId, { signal: controller.signal });
        if (controller.signal.aborted) return;
        setJob(result);
        setError(null);
        if (result.status === 'completed' || result.status === 'failed') {
          sessionStorage.removeItem(storage);
          setJobId(null);
          if (result.status === 'completed') callback.current(result);
        } else timer = window.setTimeout(poll, 750);
      } catch (cause) {
        if (controller.signal.aborted) return;
        setError((cause as Error).message);
        timer = window.setTimeout(poll, 3_000);
      }
    }
    void poll();
    return () => { controller.abort(); window.clearTimeout(timer); };
  }, [jobId, storage]);
  return {
    job, error, active: Boolean(jobId),
    start: (result: Job) => {
      setError(null);
      setJob(result);
      sessionStorage.setItem(storage, result.id);
      setJobId(result.id);
    },
    dismiss: () => {
      sessionStorage.removeItem(storage);
      setJobId(null);
      setJob(null);
      setError(null);
    },
  };
}
