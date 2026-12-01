import { ArrowLeft, ArrowRight, Box, ScanLine, Search, Sparkles } from 'lucide-react';
import { useState, type FormEvent } from 'react';
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { familyNames, post, type Dataset, type DatasetDetail as Detail, type DatasetForm, type Family, type FamilyId, type Job, type Scene } from './api';
import { useJob, useResource } from './hooks';
import { DatasetRow } from './overview';
import { date, DownloadButton, Empty, ErrorBox, Heading, ImagePane, JobProgress, label, percent, Pill, Resource, Section } from './ui';

const initial: DatasetForm = { name: '', family: 'warehouse_logistics', mode: 'fast', seed: 42, scenes: 4, density: 'standard', occlusion: false };

export function DatasetStudio() {
  const navigate = useNavigate();
  const inventory = useResource<Dataset[]>('/datasets');
  const family = useResource<Family[]>('/image-families');
  const [params] = useSearchParams();
  const startFamily = params.get('family');
  const [input, setInput] = useState<DatasetForm>(() => ({ ...initial,
    family: startFamily && Object.hasOwn(familyNames, startFamily) ? startFamily as FamilyId : initial.family,
  }));
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [query, setQuery] = useState('');
  const status = useJob('dataset', result => navigate('/datasets/' + result.target));
  const selected = family.data?.find(item => item.id === input.family && item.available);
  const realistic = selected?.modes?.some(mode => mode.id === 'realistic' && mode.available);
  const latest = inventory.data?.find(item => item.family === input.family);
  const pending = submitting || status.active;

  async function create(event: FormEvent) {
    event.preventDefault();
    if (pending) return;
    setError(null); setSubmitting(true);
    try { status.start(await post<Job>('/datasets', input)); }
    catch (cause) { setError((cause as Error).message); }
    finally { setSubmitting(false); }
  }

  return <>
    <Heading eyebrow="Workspace" title="Dataset Studio"
      description="Create an immutable visual benchmark with instance masks and independently validated questions." />
    <div className="studio-grid">
      <Section title="Generate a dataset">
        <form className="form" onSubmit={event => void create(event)}>
          <label>Dataset name<input required maxLength={80} value={input.name} placeholder="e.g. Shelf counting baseline"
            onChange={event => setInput({ ...input, name: event.currentTarget.value })} /></label>
          <label>Image family<select aria-label="Image family" value={input.family} disabled={!family.data}
            onChange={event => setInput({ ...input, family: event.currentTarget.value as FamilyId, mode: 'fast', occlusion: false })}>
            {family.data?.filter(item => item.available).map(item => <option key={item.id} value={item.id}>{item.name}</option>)}
          </select></label>
          <fieldset><legend>Renderer</legend><div className="choices">
            <label className={input.mode === 'fast' ? 'choice selected' : 'choice'}><input type="radio" name="mode" value="fast" checked={input.mode === 'fast'}
              onChange={() => setInput({ ...input, mode: 'fast' })} /> <span><strong>Fast</strong><small>Controlled 2D graphics</small></span></label>
            {input.family === 'warehouse_logistics' && <label className={input.mode === 'realistic' ? 'choice selected' : 'choice'}><input type="radio" name="mode" value="realistic" checked={input.mode === 'realistic'}
              disabled={!realistic} onChange={() => setInput({ ...input, mode: 'realistic' })} />
              <span><strong>Realistic</strong><small>{realistic ? 'Blender Cycles' : 'Requires Blender'}</small></span></label>}
          </div></fieldset>
          {family.error && <ErrorBox message={family.error} retry={family.refresh} />}
          <div className="field-grid"><label>Images<input type="number" required min={1} max={12} value={input.scenes || ''}
            onChange={event => setInput({ ...input, scenes: Number(event.currentTarget.value) })} /></label>
          <label>Seed<input type="number" required min={0} max={2147483647} value={input.seed}
            onChange={event => setInput({ ...input, seed: Number(event.currentTarget.value) })} /></label></div>
          <label>Object density<select value={input.density} onChange={event => setInput({ ...input, density: event.currentTarget.value })}>
            <option value="sparse">Sparse</option><option value="standard">Standard</option><option value="dense">Dense</option>
          </select></label>
          {input.family === 'warehouse_logistics' && <label className="switch-row"><input type="checkbox" checked={input.occlusion}
            onChange={event => setInput({ ...input, occlusion: event.currentTarget.checked })} />
            Include an overlapping object</label>}
          {error && <ErrorBox message={error} />}
          <button className="button primary" type="submit" disabled={pending || !selected}><Sparkles size={17} />
            {submitting ? 'Submitting…' : status.active ? 'Generating…' : 'Generate dataset'}</button>
          <JobProgress {...status} />
        </form>
      </Section>
      <Section title="Render preview" description={latest ? label(latest.mode) + ' · Seed ' + latest.seed : undefined}
        action={latest && <Link className="text-link" to={'/datasets/' + latest.id}>Inspect <ArrowRight size={15} /></Link>}>
        {latest ? <ImagePane image={latest.preview} alt="Newest generated benchmark in the selected family" /> :
          <Resource resource={inventory}>{() => <div className="preview-empty"><ScanLine size={34} />
            <h3>Your next render appears here</h3><p>Generate a scene to inspect the objects and verified questions.</p></div>}</Resource>}
      </Section>
    </div>
    <Section title="Dataset library" action={<label className="search"><Search size={16} /><input type="search"
      aria-label="Find a dataset" placeholder="Find a dataset" value={query} onChange={event => setQuery(event.currentTarget.value)} /></label>}>
      <Resource resource={inventory}>{entries => {
        const filtered = entries.filter(item => item.name.toLowerCase().includes(query.trim().toLowerCase()));
        return filtered.length ? <div className="item-list">{filtered.map(item => <DatasetRow item={item} key={item.id} />)}</div> :
          <Empty title={query ? 'No matching datasets' : 'No datasets yet'} description={query ? 'Try a different name.' : 'Generated versions will appear here.'} />;
      }}</Resource>
    </Section>
  </>;
}

export function DatasetDetail() {
  const { datasetId } = useParams();
  const dataset = useResource<Detail>('/datasets/' + datasetId);
  return <><Link className="text-link back" to="/datasets"><ArrowLeft size={16} /> Dataset Studio</Link>
    <Resource resource={dataset}>{details => <InspectDataset key={details.id} dataset={details} />}</Resource>
  </>;
}

function InspectDataset({ dataset }: { dataset: Detail }) {
  const [index, setIndex] = useState(0);
  const scene = dataset.scenes[index];
  return <>
    <Heading eyebrow={familyNames[dataset.family]} title={dataset.name}
      description={label(dataset.mode) + ' · Version ' + dataset.version + ' · Created ' + date(dataset.created_at)}
      action={<DownloadButton path={'/datasets/' + dataset.id + '/export'} filename={'pesduo-' + dataset.id + '.zip'}>Export dataset</DownloadButton>} />
    <div className="inspection-grid">
      <Section title="Scene inspector" description={dataset.renderer.engine
        ? 'Blender ' + dataset.renderer.engine + ' · ' + dataset.renderer.device
        : 'Fast renderer · ' + dataset.renderer.device}
        action={<label className="inline-field">Scene<select value={index} onChange={event => setIndex(Number(event.currentTarget.value))}>
          {dataset.scenes.map((item, position) => <option value={position} key={item.id}>Scene {position + 1}</option>)}
        </select></label>}>
        <ImagePane image={scene.assets.image} alt={(dataset.family === 'warehouse_logistics' ? 'Warehouse shelf' : familyNames[dataset.family]) + ' scene ' + (index + 1) + ', seed ' + scene.seed}
          overlay={scene.assets.overlay} width={scene.scene.width} height={scene.scene.height} />
        <div className="scene-meta"><span>Seed <b>{scene.seed}</b></span><span>{scene.scene.width} × {scene.scene.height}</span>
          <span>{scene.visibility.filter(item => item.clear).length} clearly visible objects</span></div>
        <ObjectTable scene={scene} />
      </Section>
      <Section title="Ground truth" description={dataset.valid_questions + ' validated · ' + dataset.quarantined_questions + ' quarantined across this dataset'}>
        {scene.questions.length ? <div className="question-list">{scene.questions.map(question =>
          <article className="question" key={question.id}>
            <div className="question-tags"><Pill>{label(question.category)}</Pill><Pill tone={question.validation.status === 'valid' ? 'bright' : 'dark'}>{label(question.validation.status)}</Pill></div>
            <h3>{question.text}</h3><p>Expected answer <strong>{question.expected ?? '—'}</strong></p>
            {question.validation.issues.length > 0 && <ul>{question.validation.issues.map(issue => <li key={issue}>{issue}</li>)}</ul>}
            <details><summary>Question program</summary><pre>{JSON.stringify(question.program, null, 2)}</pre>
              <small>Instance references {question.references.join(', ') || '—'}</small>
            </details>
          </article>)}</div> : <Empty title="No unambiguous questions" description="Inspect the visibility measurements for this scene." />}
      </Section>
    </div>
  </>;
}

function ObjectTable({ scene }: { scene: Scene }) {
  return <details className="object-table"><summary><Box size={16} /> Instance visibility</summary>
    <div className="table-scroll"><table><thead><tr><th>Instance</th><th>Class</th><th>Color</th><th>Visible fraction</th><th>Status</th></tr></thead>
      <tbody>{scene.visibility.map(item => <tr key={item.id}><td className="mono">{item.id}</td><td>{label(item.kind)}</td>
        <td>{label(item.color)}</td><td className="mono">{percent(item.fraction)}</td><td>{item.clear ? 'Clear' : 'Below threshold'}</td></tr>)}</tbody></table></div>
  </details>;
}
