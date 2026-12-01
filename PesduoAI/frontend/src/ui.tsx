import { Activity, AlertCircle, Box, Download, ImageOff, LoaderCircle } from 'lucide-react';
import { useState, type ReactNode } from 'react';
import { Link } from 'react-router-dom';
import { saveFile, type Instance, type Job } from './api';
import type { useResource } from './hooks';

export const integers = new Intl.NumberFormat();
export const percent = (value: number | null | undefined) =>
  value === null || value === undefined ? '—' : (value * 100).toFixed(1) + '%';
export const latency = (value: number | null) =>
  value === null ? '—' : Math.round(value).toLocaleString() + ' ms';
export const label = (value: string) =>
  ({ attributes: 'Color identification', spatial: 'Spatial reasoning', recognition: 'Object recognition',
     provider_error: 'Provider error', invalid_artifact: 'Invalid artifact', no_elevation: 'Below threshold' }[value]
    ?? value.replace(/[_-]/g, ' ').replace(/^./, char => char.toUpperCase()));
export const date = (value: string) =>
  new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' }).format(new Date(value));

export function Heading({ eyebrow, title, description, action }: {
  eyebrow: string; title: string; description?: string; action?: ReactNode;
}) {
  return <div className="page-heading"><div>
    <div className="eyebrow">{eyebrow}</div>
    <h1>{title}</h1>
    {description && <p>{description}</p>}
  </div>{action}</div>;
}

export function Empty({ title, description, to, action }: {
  title: string; description?: string; to?: string; action?: string;
}) {
  return <div className="empty"><div className="empty-icon"><Box size={22} /></div><h3>{title}</h3>
    {description && <p>{description}</p>}
    {to && action && <Link className="button secondary" to={to}>{action}</Link>}
  </div>;
}

export function ErrorBox({ message, retry }: { message: string; retry?: () => void }) {
  return <div className="error-box" role="alert"><AlertCircle size={18} /><span>{message}</span>
    {retry && <button type="button" className="button secondary small" onClick={retry}>Try again</button>}
  </div>;
}

export function Resource<T>({ resource, children }: {
  resource: ReturnType<typeof useResource<T>>; children: (data: T) => ReactNode;
}) {
  if (resource.error) return <ErrorBox message={resource.error} retry={resource.refresh} />;
  if (resource.data !== undefined) return children(resource.data);
  return <div className="loading" role="status"><LoaderCircle className="spinner" size={18} /> Loading workspace data…</div>;
}

export function Pill({ children, tone = 'neutral' }: { children: ReactNode; tone?: 'neutral' | 'bright' | 'dark' }) {
  return <span className={'pill ' + tone}>{children}</span>;
}

export function Section({ title, description, action, children }: {
  title: string; description?: string; action?: ReactNode; children: ReactNode;
}) {
  return <section className="panel"><div className="section-heading"><div>
    <h2>{title}</h2>{description && <p>{description}</p>}
  </div>{action}</div>{children}</section>;
}

export function Metric({ label: text, value, detail, icon }: { label: string; value: string | number; detail?: string; icon?: ReactNode }) {
  return <div className="metric panel"><div className="metric-name">{icon}{text}</div>
    <strong>{typeof value === 'number' ? integers.format(value) : value}</strong>{detail && <small>{detail}</small>}
  </div>;
}

export function JobProgress({ job, active, error, dismiss }: {
  job: Job | null; active: boolean; error: string | null; dismiss: () => void;
}) {
  if (!job && !active && !error) return null;
  if (job?.status === 'failed') return <ErrorBox message={job.error ?? 'The job failed.'} retry={dismiss} />;
  return <div className="job-status" role="status">
    <div><Activity size={17} /><span>{job ? label(job.stage) : 'Retrieving job status'}</span>
      <span className="mono">{job ? job.done + ' / ' + job.total : ''}</span></div>
    <progress max={job?.total || 1} value={job?.done} aria-label="Job progress" />
    {error && <><p>{error}</p><button className="button secondary small" type="button" onClick={dismiss}>Hide job status</button></>}
  </div>;
}

export function ImagePane({ image, alt, overlay, width = 800, height = 500, annotations = [] }: {
  image: string; alt: string; overlay?: string; width?: number; height?: number; annotations?: Instance[];
}) {
  const [enabled, setEnabled] = useState(false);
  const [failed, setFailed] = useState<string | null>(null);
  const [maskFailed, setMaskFailed] = useState<string | null>(null);
  return <div className="image-pane">
    <div className="image-frame" style={{ aspectRatio: width + ' / ' + height }}>
      {failed === image ? <div className="image-error"><ImageOff size={25} /> Image unavailable</div>
        : <img src={image} width={width} height={height} alt={alt} onError={() => setFailed(image)} />}
      {enabled && overlay && maskFailed !== overlay && failed !== image &&
        <img className="overlay" src={overlay} alt="" aria-hidden="true" onError={() => setMaskFailed(overlay)} />}
      {enabled && annotations.map(item => {
        if (!item.bbox) return null;
        const [left, top, right, bottom] = item.bbox;
        return <span key={item.id} aria-hidden="true" className="object-box" style={{
          left: 100 * left / width + '%', top: 100 * top / height + '%',
          width: 100 * (right - left) / width + '%', height: 100 * (bottom - top) / height + '%',
        }} />;
      })}
    </div>
    {overlay && <label className="switch-row"><input type="checkbox" checked={enabled}
      onChange={event => setEnabled(event.currentTarget.checked)} /> Segmentation overlay</label>}
    {enabled && overlay && maskFailed !== overlay && <small>Overlay colors identify instances.</small>}
    {enabled && overlay && maskFailed === overlay && <small role="status">Segmentation is unavailable for this image.</small>}
  </div>;
}

export function DownloadButton({ path, filename, children }: { path: string; filename: string; children: ReactNode }) {
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState<string | null>(null);
  return <div className="download">
    <button className="button secondary small" type="button" disabled={busy} onClick={async () => {
      setBusy(true); setFailure(null);
      try { await saveFile(path, filename); }
      catch (error) { setFailure((error as Error).message); }
      finally { setBusy(false); }
    }}><Download size={15} />{busy ? 'Preparing…' : children}</button>
    {failure && <small role="alert">{failure}</small>}
  </div>;
}
