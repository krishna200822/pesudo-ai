import { ArrowRight, Focus, RotateCw } from 'lucide-react';
import { useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { post, type Dataset, type DatasetDetail, type Job, type Run, type RunDetail } from './api';
import { useJob, useResource } from './hooks';
import { DownloadButton, Empty, ErrorBox, Heading, ImagePane, JobProgress, label, latency, Pill, Resource, Section } from './ui';

export function JudgingDemo() {
  const datasets = useResource<Dataset[]>('/datasets');
  const evaluations = useResource<Run[]>('/evaluations');
  const [params, setParams] = useSearchParams();
  const [pending, setPending] = useState(false);
  const [error, setError] = useState('');
  const job = useJob('crate-move', result => {
    setParams({ dataset: result.target });
    datasets.refresh();
  });
  const pairs = datasets.data?.filter(d => d.scenario === 'crate_move') ?? [];
  const chosen = params.get('dataset') ?? pairs[0]?.id;
  const pair = useResource<DatasetDetail>(chosen ? '/datasets/' + chosen : null);
  const runs = evaluations.data?.filter(run => run.dataset_id === chosen && run.status === 'completed') ?? [];
  const uniqueRuns = [...new Map(runs.map(run => [run.model.provider + ':' + run.model.id, run] as const).reverse()).values()].slice(0, 2);

  return <>
    <Heading eyebrow="Track 2 · Visual Task Factory" title="Warehouse judging demo"
      description="Move one crate across a safety cone. A reliable system should change its answer when the image changes."
      action={<button className="button primary" type="button" disabled={pending || job.active} onClick={async () => {
        setPending(true); setError('');
        try { job.start(await post<Job>('/datasets/crate-move?seed=42')); }
        catch (cause) { setError((cause as Error).message); }
        finally { setPending(false); }
      }}><Focus size={17} />{pending || job.active ? 'Generating pair…' : 'Generate judging pair'}</button>} />
    {error && <ErrorBox message={error} />}
    <JobProgress {...job} />
    {datasets.error && <ErrorBox message={datasets.error} retry={datasets.refresh} />}
    {evaluations.error && <ErrorBox message={evaluations.error} retry={evaluations.refresh} />}
    {pairs.length > 1 && <Section title="Saved judging pairs"><label className="select-field">Dataset
      <select aria-label="Judging pair" value={chosen} onChange={event => setParams({ dataset: event.currentTarget.value })}>
        {pairs.map(item => <option key={item.id} value={item.id}>{item.name} · {item.id.slice(0, 8)}</option>)}
      </select></label></Section>}
    {chosen ? <Resource resource={pair}>{item => <>
      {item.scenario !== 'crate_move' ? <Empty title="Select a warehouse judging pair" /> :
        <Section title="One move, two verified answers" description="The program and question stay identical. The instance masks measure the image-plane position."
          action={<DownloadButton path={'/datasets/' + item.id + '/export'} filename={'pesduo-crate-pair-' + item.id + '.zip'}>Export the pair</DownloadButton>}>
          <p className="demo-question">{item.scenes[0].questions[0]?.text}</p>
          <div className="workspace-grid lab-previews">{item.scenes.map((scene, index) => <article key={scene.id}>
            <div className="section-heading"><h3>{index === 0 ? 'Before · crate left' : 'After · crate right'}</h3>
              <Pill tone="bright">Verified answer · {scene.questions[0]?.expected}</Pill></div>
            <ImagePane image={scene.assets.image} overlay={scene.assets.overlay} alt={index === 0 ? 'Warehouse before moving the crate' : 'Warehouse after moving the crate'} />
          </article>)}</div>
          <div className="actions">
            <Link className="button primary" to={'/evaluations?dataset=' + item.id}>Evaluate this pair <ArrowRight size={16} /></Link>
            {uniqueRuns.length >= 2 && <Link className="button secondary" to={'/comparison?left=' + uniqueRuns[0].id + '&right=' + uniqueRuns[1].id}>Compare both models</Link>}
            <button className="button secondary small" type="button" onClick={() => evaluations.refresh()}><RotateCw size={15} /> Refresh runs</button>
          </div>
        </Section>}
      <Section title="Recorded model responses" description="Both images use the same wording and scorer. Inspect the answers for each condition.">
        {uniqueRuns.length ? <div className="workspace-grid">{uniqueRuns.map(run => <DemoResponses key={run.id} run={run} />)}</div> :
          <Empty title="No runs for this pair yet" description="Verify a model in Model Laboratory, then evaluate both conditions." to="/models" action="Open Model Laboratory" />}
      </Section>
    </>}</Resource> : <Section title="Crate position"><Empty title={datasets.loading ? 'Loading judging pairs…' : 'Generate the first judging pair'}
      description="Both warehouse images are generated locally from seed 42." /></Section>}
  </>;
}

function DemoResponses({ run }: { run: Run }) {
  const data = useResource<RunDetail>('/evaluations/' + run.id);
  return <Resource resource={data}>{report => <article className="connection">
    <h3>{run.model.id}</h3><p>{run.model.provider}</p>
    {report.responses.map((row, index) => <dl key={row.question_id} className="facts">
      <div><dt>{index === 0 ? 'Before' : 'After'} · raw reply</dt><dd>{row.raw?.trim() || row.error || '—'}</dd></div>
      <div><dt>Expected / parsed</dt><dd>{row.expected} / {row.answer ?? '—'}</dd></div>
      <div><dt>Outcome / latency</dt><dd>{label(row.status)} · {latency(row.latency_ms)}</dd></div>
    </dl>)}
    <Link className="text-link" to={'/evaluations/' + run.id}>Inspect full run <ArrowRight size={15} /></Link>
  </article>}</Resource>;
}

const future = [
  ['Traffic & Transportation', 'Street scenes with lane occupancy, signals, right-of-way and pedestrian relationships.'],
  ['Animals & Wildlife', 'Wildlife counting, habitats, occlusion and herd relationships.'],
  ['Industrial Environment', 'Machine, panel and safety-equipment inspection scenes.'],
  ['Advanced adversarial tests', 'Broader scene edits, multi-step counterfactuals and combined failure targeting.'],
  ['Advanced robustness tests', 'Perspective, crop, weather and combined perturbations with validation.'],
  ['Cloud 3D rendering', 'A managed render worker and queue for optional photorealistic cloud workloads.'],
] as const;

export function FutureScope() {
  return <>
    <Heading eyebrow="Roadmap" title="Future Scope" description="Planned families and experiments beyond the Track 2 judging demo." />
    <div className="family-grid">{future.map(([title, description]) =>
      <Section key={title} title={title} action={<Pill tone="dark">Planned</Pill>}><p>{description}</p></Section>)}</div>
  </>;
}
