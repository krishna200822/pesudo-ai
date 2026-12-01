import { ArrowRight, Boxes, ClipboardCheck, Image, Play, Plus, ScanLine } from 'lucide-react';
import { Link } from 'react-router-dom';
import type { Dashboard, Dataset, Family } from './api';
import { useResource } from './hooks';
import { date, Empty, Heading, ImagePane, label, Metric, percent, Pill, Resource, Section } from './ui';

export function Overview() {
  const data = useResource<Dashboard>('/dashboard');
  return <>
    <Resource resource={data}>{({ counts, datasets, runs, latest_metrics }) => {
      const preview = datasets.find(dataset => dataset.family === 'warehouse_logistics' && dataset.mode === 'realistic')
        ?? datasets.find(dataset => dataset.family === 'warehouse_logistics');
      return <>
        <section className={'hero ' + (preview ? 'has-image' : 'hero-empty')}>
          {preview && <div className="hero-image"><img src={preview.preview} alt="Generated warehouse rack with benchmark objects" />
            <span>{label(preview.mode)} render · Seed {preview.seed}</span></div>}
          <div className="hero-content"><div className="eyebrow"><ScanLine size={16} /> Visual intelligence benchmarking</div>
            <h1><span>Measure what AI</span>{' '}<span>actually sees.</span></h1>
            <p>Generate warehouse scenes, verify the answers from pixels and measure how a vision model performs.</p>
            <div className="actions"><Link className="button primary" to="/judging-demo"><Play size={16} /> Judging demo</Link>
              <Link className="button ghost" to="/datasets"><Plus size={17} /> New dataset</Link></div>
          </div>
        </section>
        <div className="metrics">
          <Metric label="Datasets" value={counts.datasets} icon={<Boxes size={17} />} />
          <Metric label="Rendered images" value={counts.images} icon={<Image size={17} />} />
          <Metric label="Validated questions" value={counts.validated} icon={<ClipboardCheck size={17} />} />
          <Metric label="Latest accuracy" value={percent(latest_metrics?.accuracy)} icon={<ScanLine size={17} />}
            detail={latest_metrics ? latest_metrics.scored + ' scored answers' : 'Awaiting an evaluation'} />
        </div>
        <div className="workspace-grid">
          <Section title="Recent datasets" action={<Link className="text-link" to="/datasets">Dataset Studio <ArrowRight size={15} /></Link>}>
            {datasets.length ? <div className="item-list">{datasets.slice(0, 3).map(item => <DatasetRow key={item.id} item={item} />)}</div>
              : <Empty title="No datasets yet" description="Generate your first warehouse benchmark in Dataset Studio." />}
          </Section>
          <Section title="Evaluation activity" action={<Link className="text-link" to="/evaluations">View runs <ArrowRight size={15} /></Link>}>
            {runs.length ? <div className="item-list">{runs.slice(0, 4).map(run =>
              <Link key={run.id} className="list-row" to={'/evaluations/' + run.id}>
                <div><strong>{run.dataset_name}</strong><small>{run.model.id} · {date(run.created_at)}</small></div>
                <Pill>{label(run.status)}</Pill>
              </Link>)}</div> : <Empty title="No evaluation runs" description="Verified runs will appear here as they are recorded." />}
          </Section>
        </div>
      </>;
    }}</Resource>
  </>;
}

export function DatasetRow({ item }: { item: Dataset }) {
  return <Link className="list-row dataset-row" to={'/datasets/' + item.id}>
    <img src={item.preview} alt="" width={76} height={48} loading="lazy" />
    <div><strong>{item.name}</strong><small>{label(item.mode)} · {item.scene_count} {item.scene_count === 1 ? 'scene' : 'scenes'} · {item.valid_questions} validated</small></div>
    <ArrowRight size={16} />
  </Link>;
}

export function ImageFamilies() {
  const families = useResource<Family[]>('/image-families');
  const datasets = useResource<Dataset[]>('/datasets');
  return <><Heading eyebrow="Workspace" title="Image Families" description="Choose one of the three verified Track 2 families."
    action={<Link className="text-link" to="/future-scope">Future Scope <ArrowRight size={15} /></Link>} />
    <Resource resource={families}>{entries => <div className="family-grid">{entries.filter(entry => entry.available).map(entry => {
      const preview = datasets.data?.find(item => item.family === entry.id);
      return <article className="panel family-card" key={entry.id}>
        {preview ? <ImagePane image={preview.preview} alt={'Generated ' + entry.name + ' scene'} /> :
          <div className="family-illustration" aria-hidden="true"><Boxes size={39} /></div>}
        <div className="family-body"><div className="section-heading"><h2>{entry.name}</h2>
          <Pill tone="bright">{entry.id === 'warehouse_logistics' ? 'Judging family' : 'Fast Mode'}</Pill></div>
          <p>{entry.description}</p>
          <Link to={'/datasets?family=' + entry.id} className="button primary">Open Dataset Studio <ArrowRight size={16} /></Link>
        </div>
      </article>;
    })}</div>}</Resource></>;
}
