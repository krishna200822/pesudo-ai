import { ArrowRight, FlaskConical } from 'lucide-react';
import { useState, type FormEvent } from 'react';
import { Link } from 'react-router-dom';
import { post, type Dataset, type DatasetDetail, type Intervention, type Job, type Run } from './api';
import { useJob, useResource } from './hooks';
import { date, DownloadButton, Empty, ErrorBox, Heading, ImagePane, JobProgress, Metric, percent, Pill, Resource, Section } from './ui';

type LabKind = 'adversarial' | 'robustness';
type Capability = { id: string; lab: LabKind; label: string; severity: number[] };
type Paired = {
  baseline_eligible: number; variant_eligible: number; paired_questions: number; paired_scored: number;
  invalidated_baseline_questions: number; paired_unscored: number; paired_provider_failures: number;
  baseline_accuracy: number | null; variant_accuracy: number | null; degradation: number | null;
  intervention: Intervention;
};

export function ResearchLab({ kind }: { kind: LabKind }) {
  const labs = useResource<Capability[]>('/labs/capabilities');
  const inventory = useResource<Dataset[]>('/datasets');
  const runs = useResource<Run[]>('/evaluations');
  const [dataset, setDataset] = useState('');
  const [change, setChange] = useState('');
  const [severity, setSeverity] = useState(1);
  const [target, setTarget] = useState('');
  const [variant, setVariant] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const progress = useJob(kind, job => { setVariant(job.target); inventory.refresh(); });
  const supported = labs.data?.filter(entry => entry.lab === kind) ?? [];
  const selected = change || supported[0]?.id || '';
  const complete = runs.data?.filter(run => run.status === 'completed') ?? [];
  const originals = inventory.data?.filter(item => !item.parent_id && !item.scenario && item.family === 'warehouse_logistics') ?? [];
  const variants = inventory.data?.filter(item => item.intervention?.lab === kind) ?? [];
  const chosen = variants.find(item => item.id === variant) ?? variants[0];
  const pending = busy || progress.active;

  async function create(event: FormEvent) {
    event.preventDefault();
    if (!dataset || !selected || pending) return;
    setBusy(true); setError(null);
    try {
      progress.start(await post<Job>('/labs/variants', {
        dataset_id: dataset, type: selected, severity,
        ...(target && kind === 'adversarial' ? { source_run_id: target } : {}),
      }));
    } catch (cause) {
      setError((cause as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return <>
    <Heading eyebrow="Research & Analysis" title={kind === 'adversarial' ? 'Adversarial Challenge Lab' : 'Visual Robustness Lab'}
      description={kind === 'adversarial'
        ? 'Rerender rack occlusions and verify the original question programs against the changed scene.'
        : 'Apply bounded image perturbations and compare responses on the questions that remain eligible.'} />
    <div className="studio-grid">
      <Section title="Create a linked variant">
        {labs.error && <ErrorBox message={labs.error} retry={labs.refresh} />}
        {inventory.error && <ErrorBox message={inventory.error} retry={inventory.refresh} />}
        {inventory.data && !originals.length ? <Empty title="No original dataset"
          description="Generate a warehouse benchmark to use as the baseline." to="/datasets" action="Open Dataset Studio" /> :
          <form className="form" onSubmit={event => void create(event)}>
            <label>Original dataset<select aria-label="Original dataset" required value={dataset}
              onChange={event => { setDataset(event.currentTarget.value); setTarget(''); }}>
              <option value="">Select a dataset</option>
              {originals.map(item => <option value={item.id} key={item.id}>{item.name}</option>)}
            </select></label>
            <div className="field-grid">
              <label>Intervention<select aria-label="Intervention" value={selected} disabled={!supported.length}
                onChange={event => setChange(event.currentTarget.value)}>
                {supported.map(item => <option value={item.id} key={item.id}>{item.label}</option>)}
              </select></label>
              <label>Severity<select aria-label="Severity" value={severity} onChange={event => setSeverity(Number(event.currentTarget.value))}>
                {supported.find(item => item.id === selected)?.severity.map(level =>
                  <option value={level} key={level}>{['Low', 'Medium', 'High'][level - 1]}</option>)}
              </select></label>
            </div>
            {kind === 'adversarial' && <label>Target model failures<select aria-label="Target model failures" value={target}
              onChange={event => setTarget(event.currentTarget.value)}>
              <option value="">Seeded object selection</option>
              {complete.filter(run => run.dataset_id === dataset).map(run =>
                <option value={run.id} key={run.id}>{run.model.id} · {date(run.created_at)}</option>)}
            </select></label>}
            {error && <ErrorBox message={error} />}
            <button className="button primary" type="submit" disabled={!dataset || !selected || pending}>
              <FlaskConical size={16} />{pending ? 'Generating…' : 'Generate variant'}
            </button>
            <JobProgress {...progress} />
          </form>}
      </Section>
      <Section title="Saved variants">
        <Resource resource={inventory}>{() => variants.length ?
          <>
            <label className="select-field">Variant dataset<select aria-label="Variant dataset"
              value={chosen?.id ?? ''} onChange={event => setVariant(event.currentTarget.value)}>
              {variants.map(item => <option value={item.id} key={item.id}>{item.name}</option>)}
            </select></label>
            {chosen && <dl className="facts">
              <div><dt>Validated questions</dt><dd>{chosen.valid_questions}</dd></div>
              <div><dt>Quarantined questions</dt><dd>{chosen.quarantined_questions}</dd></div>
              {kind === 'adversarial' && <div><dt>Scenes targeted from recorded failures</dt><dd>{chosen.intervention?.targeted_scenes}</dd></div>}
            </dl>}
          </> : <Empty title="No variants yet" description="A generated variant keeps its source dataset and question lineage." />}</Resource>
      </Section>
    </div>
    {chosen && <VariantView key={chosen.id} variant={chosen} runs={complete} refreshRuns={runs.refresh} runError={runs.error} />}
  </>;
}

function VariantView({ variant, runs, refreshRuns, runError }: {
  variant: Dataset; runs: Run[]; refreshRuns: () => void; runError?: string;
}) {
  const source = useResource<DatasetDetail>('/datasets/' + variant.parent_id);
  const derived = useResource<DatasetDetail>('/datasets/' + variant.id);
  const [index, setIndex] = useState(0);
  const [sourceRun, setSourceRun] = useState('');
  const [variantRun, setVariantRun] = useState('');
  const originalOptions = runs.filter(run => run.dataset_id === variant.parent_id);
  const baseline = originalOptions.find(run => run.id === sourceRun);
  const variantOptions = runs.filter(run => run.dataset_id === variant.id &&
    (!baseline || (run.model.id === baseline.model.id && run.model.revision === baseline.model.revision)));
  const pairPath = sourceRun && variantRun ? '/labs/paired?original_run_id=' + sourceRun + '&variant_run_id=' + variantRun : null;
  const pairs = useResource<Paired>(pairPath);
  return <>
    <Section title="Original and variant" description={variant.intervention?.label}
      action={<Resource resource={derived}>{data => <label className="inline-field">Scene<select
        aria-label="Variant scene" value={index} onChange={event => setIndex(Number(event.currentTarget.value))}>
        {data.scenes.map((scene, position) => <option value={position} key={scene.id}>Scene {position + 1}</option>)}
      </select></label>}</Resource>}>
      <div className="workspace-grid lab-previews">
        <Resource resource={source}>{data => <div><Pill>Original</Pill>
          <ImagePane image={data.scenes[index].assets.image} overlay={data.scenes[index].assets.overlay} alt={'Original warehouse scene ' + (index + 1)} /></div>}</Resource>
        <Resource resource={derived}>{data => <div><Pill>Variant</Pill>
          <ImagePane image={data.scenes[index].assets.image} overlay={data.scenes[index].assets.overlay} alt={'Variant warehouse scene ' + (index + 1)} /></div>}</Resource>
      </div>
      <Link className="text-link" to={'/datasets/' + variant.id}>Inspect variant ground truth <ArrowRight size={15} /></Link>
    </Section>
    <Section title="Paired evaluation"
      description="Compare the same model revision across the recorded source and variant. Accuracy uses questions scored in both runs."
      action={<Link className="button secondary small" to={'/evaluations?dataset=' + variant.id}>Evaluate variant</Link>}>
      {runError && <ErrorBox message={runError} retry={refreshRuns} />}
      {originalOptions.length && variantOptions.length ? <div className="field-grid">
        <label>Original run<select aria-label="Original run" value={sourceRun} onChange={event => {
          setSourceRun(event.currentTarget.value); setVariantRun('');
        }}><option value="">Select original run</option>{originalOptions.map(run =>
          <option value={run.id} key={run.id}>{run.model.id} · {date(run.created_at)}</option>)}</select></label>
        <label>Variant run<select aria-label="Variant run" value={variantRun} onChange={event => setVariantRun(event.currentTarget.value)}>
          <option value="">Select variant run</option>{variantOptions.map(run =>
            <option value={run.id} key={run.id}>{run.model.id} · {date(run.created_at)}</option>)}</select></label>
      </div> : <Empty title="Paired runs needed" description="Evaluate the original and variant with the same model revision." />}
      {pairPath && <Resource resource={pairs}>{result => <>
        <div className="metrics lab-metrics">
          <Metric label="Baseline accuracy" value={percent(result.baseline_accuracy)} />
          <Metric label="Variant accuracy" value={percent(result.variant_accuracy)} />
          <Metric label="Accuracy drop" value={result.degradation === null ? '—' : (result.degradation * 100).toFixed(1) + ' pp'} />
          <Metric label="Paired scored" value={result.paired_scored} detail={result.paired_questions + ' paired questions'} />
        </div>
        <div className="section-heading lab-metrics">
          <small>{result.invalidated_baseline_questions} invalidated · {result.paired_unscored} paired but unscored · {result.paired_provider_failures} pairs with provider errors</small>
          <DownloadButton path={pairPath} filename={'pesduo-paired-' + variantRun + '.json'}>Export comparison</DownloadButton>
        </div>
      </>}</Resource>}
    </Section>
  </>;
}
