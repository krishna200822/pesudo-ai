import { ArrowLeft, ArrowRight, Play, Workflow } from 'lucide-react';
import { useEffect, useState, type FormEvent } from 'react';
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { post, type Dataset, type Job, type Model, type Run, type RunDetail, type Sample } from './api';
import { useJob, useResource } from './hooks';
import { date, Empty, ErrorBox, Heading, ImagePane, JobProgress, label, latency, Metric, percent, Pill, Resource, Section } from './ui';

export function EvaluationCenter() {
  const navigate = useNavigate();
  const datasets = useResource<Dataset[]>('/datasets');
  const models = useResource<Model[]>('/models');
  const runs = useResource<Run[]>('/evaluations');
  const [params] = useSearchParams();
  const [datasetId, setDatasetId] = useState(() => params.get('dataset') ?? '');
  const [modelId, setModelId] = useState('');
  const [limit, setLimit] = useState(60);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const task = useJob('evaluation', result => navigate('/evaluations/' + result.target));
  const available = models.data?.filter(model => model.status === 'verified' && model.remaining_requests !== 0) ?? [];
  const chosen = available.find(model => (model.connection_id ?? model.id) === modelId);
  const pending = submitting || task.active;
  async function submit(event: FormEvent) {
    event.preventDefault();
    if (pending || !datasetId || !chosen) return;
    setError(null); setSubmitting(true);
    try { task.start(await post<Job>('/evaluations', {
      dataset_id: datasetId, model_id: chosen.id, connection_id: chosen.connection_id,
      max_samples: limit, request_id: crypto.randomUUID(),
    })); }
    catch (cause) { setError((cause as Error).message); }
    finally { setSubmitting(false); }
  }
  return <><Heading eyebrow="Model Evaluation" title="Evaluation Center"
    description="Run a verified vision model against a frozen dataset and inspect its recorded responses." />
    <div className="studio-grid">
      <Section title="Start an evaluation">
        <form className="form" onSubmit={event => void submit(event)}>
          <label>Dataset<select aria-label="Dataset" required value={datasetId} onChange={event => setDatasetId(event.currentTarget.value)}>
            <option value="">Select a dataset</option>
            {datasets.data?.filter(dataset => dataset.valid_questions > 0).map(dataset =>
              <option key={dataset.id} value={dataset.id}>{dataset.name} · v{dataset.version}</option>)}
          </select></label>
          {datasets.error && <ErrorBox message={datasets.error} retry={datasets.refresh} />}
          {datasets.data?.length === 0 && <Link className="text-link" to="/datasets">Create a dataset <ArrowRight size={14} /></Link>}
          <label>Vision model<select aria-label="Vision model" required value={modelId} onChange={event => {
            const next = available.find(model => (model.connection_id ?? model.id) === event.currentTarget.value);
            setModelId(event.currentTarget.value);
            if (next?.remaining_requests !== undefined) setLimit(Math.min(limit, next.remaining_requests));
          }}>
            <option value="">Select a verified model</option>
            {available.map(model => <option key={model.connection_id ?? model.id} value={model.connection_id ?? model.id}>
              {model.id}{model.connection_id ? ' · ' + model.provider : ''}</option>)}
          </select></label>
          {models.error && <ErrorBox message={models.error} retry={models.refresh} />}
          {models.data && !available.length && <Link className="text-link" to="/models">Open Model Laboratory <ArrowRight size={14} /></Link>}
          <label>Maximum questions<input type="number" required min={1} max={chosen?.remaining_requests ?? 60} value={limit || ''}
            onChange={event => setLimit(Number(event.currentTarget.value))} /></label>
          {error && <ErrorBox message={error} />}
          <button type="submit" className="button primary" disabled={pending || !datasetId || !chosen}>
            <Play size={16} />{pending ? 'Evaluation in progress…' : 'Run evaluation'}
          </button>
          <JobProgress {...task} />
        </form>
      </Section>
      <Section title="Scoring protocol">
        <div className="protocol"><Workflow size={27} /><p>The model receives the image and question. Pesduo compares its response with independent ground truth after inference.</p>
        <dl className="facts"><div><dt>Accuracy</dt><dd>Correct / scored</dd></div>
          <div><dt>Coverage</dt><dd>Scored / eligible</dd></div>
          <div><dt>Response handling</dt><dd>Exact and documented aliases</dd></div></dl></div>
      </Section>
    </div>
    <Section title="Evaluation history"><Resource resource={runs}>{entries =>
      entries.length ? <div className="item-list">{entries.map(run => <RunRow key={run.id} run={run} />)}</div> :
        <Empty title="No runs recorded" description="Start an evaluation to inspect the results here." />
    }</Resource></Section>
  </>;
}

export function RunRow({ run }: { run: Run }) {
  return <Link className="list-row" to={'/evaluations/' + run.id}>
    <div><strong>{run.dataset_name}</strong><small>{run.model.id} · {date(run.created_at)}</small></div>
    <Pill tone={run.status === 'completed' ? 'bright' : 'dark'}>{label(run.status)}</Pill><ArrowRight size={16} />
  </Link>;
}

export function EvaluationDetail() {
  const { runId } = useParams();
  const resource = useResource<RunDetail>('/evaluations/' + runId);
  const { data, refresh } = resource;
  const inProgress = data?.status === 'running' || data?.status === 'queued';
  useEffect(() => {
    if (!inProgress) return;
    const timer = window.setTimeout(() => refresh(true), 1_500);
    return () => window.clearTimeout(timer);
  }, [data, inProgress, refresh]);
  return <><Link className="text-link back" to="/evaluations"><ArrowLeft size={16} /> Evaluation Center</Link>
    <Resource resource={resource}>{run => <RunResult run={run} />}</Resource></>;
}

function RunResult({ run }: { run: RunDetail }) {
  const [filter, setFilter] = useState('all');
  const [selection, setSelection] = useState<string | null>(null);
  const rows = run.responses.filter(item => filter === 'all' || item.status === filter);
  const current = rows.find(item => item.question_id === selection) ?? rows[0];
  const m = run.metrics;
  return <>
    <Heading eyebrow="Evaluation results" title={run.dataset_name} description={run.model.id + ' · ' + date(run.created_at)}
      action={<Pill tone={run.status === 'completed' ? 'bright' : 'dark'}>{label(run.status)}</Pill>} />
    {run.status !== 'completed' && <div className="job-status" role="status">Processed {m.processed} of {m.eligible} questions</div>}
    <div className="metrics"><Metric label="Accuracy" value={percent(m.accuracy)} detail={m.correct + ' correct / ' + m.scored + ' scored'} />
      <Metric label="Scoring coverage" value={percent(m.coverage)} detail={m.scored + ' scored / ' + m.eligible + ' eligible'} />
      <Metric label="Provider reliability" value={percent(m.reliability)} detail={m.provider_error + ' provider errors'} />
      <Metric label="Median latency" value={latency(m.latency_median_ms)} detail={'p95 ' + latency(m.latency_p95_ms)} /></div>
    <div className="inspection-grid">
      <Section title="Question responses" description={m.unparseable + ' unparseable · ' + m.refused + ' refusals · ' + m.invalid_artifact + ' invalid artifacts'}
        action={<select aria-label="Filter responses" value={filter} onChange={event => setFilter(event.currentTarget.value)}>
          <option value="all">All responses</option>
          {['correct', 'incorrect', 'unparseable', 'refused', 'provider_error', 'invalid_artifact'].map(value =>
            <option key={value} value={value}>{label(value)}</option>)}
        </select>}>
        {rows.length ? <div className="response-list">{rows.map((row, index) =>
          <button className={'response-row ' + (row.question_id === current?.question_id ? 'current' : '')} type="button"
            key={row.question_id} onClick={() => setSelection(row.question_id)} aria-pressed={row.question_id === current?.question_id}>
            <span className="mono">{String(index + 1).padStart(2, '0')}</span><span>{row.question}</span>
            <Pill tone={row.status === 'correct' ? 'bright' : 'dark'}>{label(row.status)}</Pill>
          </button>)}</div> : <Empty title="No matching responses" />}
      </Section>
      <Section title="Response inspector">
        {current ? <SampleInspector sample={current} /> : <Empty title="No response selected" />}
      </Section>
    </div>
    {run.status === 'completed' && <div className="actions"><Link className="button secondary" to={'/blind-spots?run=' + run.id}>View blind spots <ArrowRight size={16} /></Link>
      <Link className="button secondary" to="/reports">Export reports</Link></div>}
  </>;
}

export function SampleInspector({ sample }: { sample: Sample }) {
  return <>
    <ImagePane image={sample.image} overlay={sample.overlay} alt={'Benchmark scene ' + (sample.scene_index + 1)}
      width={sample.width} height={sample.height} annotations={sample.annotations} />
    <div className="inspection-copy"><Pill>{label(sample.category)}</Pill><h3>{sample.question}</h3>
      <dl className="facts"><div><dt>Ground truth</dt><dd>{sample.expected}</dd></div>
        <div><dt>Parsed answer</dt><dd>{sample.answer ?? '—'}</dd></div>
        <div><dt>Outcome</dt><dd>{label(sample.status)}</dd></div>
        <div><dt>Latency</dt><dd>{latency(sample.latency_ms)}</dd></div>
      </dl>
      {sample.raw !== null && <div className="raw-response"><small>Raw model response</small><p>{sample.raw || '(Empty response)'}</p></div>}
      {sample.error && <ErrorBox message={sample.error} />}
    </div>
  </>;
}
