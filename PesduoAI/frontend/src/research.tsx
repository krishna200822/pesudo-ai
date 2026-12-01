import { ChartNoAxesColumn, FileText, Focus } from 'lucide-react';
import { useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import type { Breakdown, ModelComparison, Run, RunDetail } from './api';
import { SampleInspector } from './evaluations';
import { useResource } from './hooks';
import { date, DownloadButton, Empty, Heading, label, latency, percent, Pill, Resource, Section } from './ui';

export function PerformanceArena() {
  const runs = useResource<Run[]>('/evaluations');
  return <><Heading eyebrow="Model Evaluation" title="Performance Arena"
    description="Compare recorded accuracy and coverage on identical eligible samples." />
    <Resource resource={runs}>{data => <CompareRuns runs={data.filter(run => run.status === 'completed')} />}</Resource></>;
}

function CompareRuns({ runs }: { runs: Run[] }) {
  const [params] = useSearchParams();
  const [first, setFirst] = useState(() => params.get('left') ?? '');
  const [second, setSecond] = useState(() => params.get('right') ?? '');
  const selected = runs.find(run => run.id === first)?.id ?? runs.find(run => run.dataset_id === params.get('dataset'))?.id ?? runs[0]?.id;
  const left = useResource<RunDetail>(selected ? '/evaluations/' + selected : null);
  if (!runs.length) return <Section title="Benchmark performance"><Empty title="No scored runs"
    description="Complete an evaluation to see category performance." to="/evaluations" action="Open evaluations" /></Section>;
  const leftData = left.data;
  return <>
    <Section title="Run selection"><div className="field-grid">
      <RunSelect labelText="Primary run" value={selected} onChange={value => { setFirst(value); setSecond(''); }} runs={runs} />
      <RunSelect labelText="Comparison run" value={second} onChange={setSecond} allowEmpty
        runs={runs.filter(run => run.id !== selected && run.dataset_id === leftData?.dataset_id)} />
    </div></Section>
    <Resource resource={left}>{data => <>
      {!second && <div className="workspace-grid">
        <Section title="Accuracy by question type" description={data.model.id + ' · ' + data.dataset_name}>
          <Bars items={data.by_category} />
        </Section>
        <Section title="Measured outcomes"><dl className="facts">
          <div><dt>Scored accuracy</dt><dd>{percent(data.metrics.accuracy)}</dd></div>
          <div><dt>Scoring coverage</dt><dd>{percent(data.metrics.coverage)}</dd></div>
          <div><dt>Median request latency</dt><dd>{latency(data.metrics.latency_median_ms)}</dd></div>
          <div><dt>95th percentile request latency</dt><dd>{latency(data.metrics.latency_p95_ms)}</dd></div>
          <div><dt>Provider errors</dt><dd>{data.metrics.provider_error}</dd></div>
        </dl></Section>
      </div>}
      {second && <Pair key={data.id + second} left={data.id} right={second} />}
    </>}</Resource>
  </>;
}

function Bars({ items }: { items: Breakdown[] }) {
  if (!items.length) return <Empty title="No category scores" />;
  return <div className="bar-rows">{items.map(item =>
    <div className="bar-row" key={item.key}><span>{item.label}</span><strong className="mono">{percent(item.accuracy)}</strong>
      <div className="bar-scale" aria-hidden="true"><span style={{ width: (item.accuracy ?? 0) * 100 + '%' }} /></div>
      <small>{item.correct} correct / {item.scored} scored</small>
    </div>)}</div>;
}

function Pair({ left, right }: { left: string; right: string }) {
  const path = '/evaluations/compare?left_run_id=' + left + '&right_run_id=' + right;
  const resource = useResource<ModelComparison>(path);
  return <Resource resource={resource}>{report => <>
    <Section title="Head-to-head comparison" description={report.dataset_name + ' · v' + report.dataset_version +
      ' · ' + report.question_ids.length + ' identical questions'}
      action={<DownloadButton path={path} filename={'pesduo-model-comparison-' + report.dataset_id + '.json'}>
        Download comparison</DownloadButton>}>
      <div className="workspace-grid">{report.models.map((run, index) => <article className="connection" key={run.run_id}>
        <h3>{run.model.id}</h3><p>{run.model.provider} · {run.model.revision}</p>
        <dl className="facts">
          <div><dt>Accuracy on scored answers</dt><dd>{percent(run.metrics.accuracy)}</dd></div>
          <div><dt>Paired accuracy</dt><dd>{percent(report.paired_accuracy[index])} · {report.paired_scored} paired</dd></div>
          <div><dt>Scored / unscored</dt><dd>{run.metrics.scored} / {run.unscored}</dd></div>
          <div><dt>Median / p95 latency</dt><dd>{latency(run.metrics.latency_median_ms)} / {latency(run.metrics.latency_p95_ms)}</dd></div>
          <div><dt>Request failures</dt><dd>{run.metrics.provider_error}</dd></div>
          <div><dt>Unparseable / refusals / invalid images</dt><dd>{run.metrics.unparseable} / {run.metrics.refused} / {run.metrics.invalid_artifact}</dd></div>
        </dl>
      </article>)}</div>
    </Section>
    <div className="workspace-grid">{report.models.map(run =>
      <Section key={run.run_id} title={'Task accuracy · ' + run.model.id}><Bars items={run.by_category} /></Section>)}</div>
    <div className="workspace-grid">{report.models.map(run =>
      <ComparisonErrors key={run.run_id} run={run} />)}</div>
  </>}</Resource>;
}

function ComparisonErrors({ run }: { run: ModelComparison['models'][number] }) {
  const [index, setIndex] = useState(0);
  const sample = run.wrong_answers[index];
  return <Section title={'Wrong answers · ' + run.model.id}
      action={sample && <select aria-label={'Wrong answer from ' + run.model.id} value={index}
        onChange={event => setIndex(Number(event.currentTarget.value))}>
        {run.wrong_answers.map((row, position) => <option key={row.question_id} value={position}>{position + 1} · {label(row.category)}</option>)}
      </select>}>
    {sample ? <SampleInspector sample={sample} /> : <Empty title="No incorrect scored answers" />}
  </Section>;
}

export function BlindSpots() {
  const runs = useResource<Run[]>('/evaluations');
  const [params, setParams] = useSearchParams();
  return <><Heading eyebrow="Research & Analysis" title="Blind Spot Intelligence"
    description="Explore observed failure rates and inspect where a model answer differed from the verified answer." />
    <Resource resource={runs}>{data => {
      const complete = data.filter(run => run.status === 'completed');
      return complete.length ? <BlindRun runs={complete} selection={params.get('run') ?? ''} onChange={id => setParams({ run: id })} /> :
        <Section title="Failure analysis"><Empty title="No evaluations to analyze" description="Complete a run to see observed failure patterns."
          to="/evaluations" action="Open evaluations" /></Section>;
    }}</Resource></>;
}

function BlindRun({ runs, selection, onChange }: { runs: Run[]; selection: string; onChange: (run: string) => void }) {
  const chosen = runs.find(run => run.id === selection) ?? runs[0];
  const data = useResource<RunDetail>('/evaluations/' + chosen.id);
  const [category, setCategory] = useState('');
  const [example, setExample] = useState('');
  return <>
    <Section title="Evaluation"><RunSelect labelText="Completed run" runs={runs} value={chosen.id}
      onChange={id => { setCategory(''); setExample(''); onChange(id); }} /></Section>
    <Resource resource={data}>{run => {
      const summary = run.blind_spots;
      const focused = summary.categories.find(item => item.key === category)
        ?? summary.categories.find(item => item.signal === 'elevated')
        ?? summary.categories[0];
      const specimen = focused?.examples.find(item => item.question_id === example) ?? focused?.examples[0];
      return <div className="inspection-grid">
        <Section title="Reasoning capability heatmap"
          description={'A category needs ' + summary.minimum_scored + ' scored answers. The observed failure threshold is ' + percent(summary.threshold) + '.'}>
          <div className="heatmap" aria-label="Observed failure rates by question category">{summary.categories.map(item => {
            const shade = item.signal === 'insufficient' ? 0 : Math.round(100 * (item.failure_rate ?? 0));
            return <button key={item.key} aria-pressed={focused?.key === item.key} type="button"
              className={'heat-cell ' + (item.signal === 'insufficient' ? 'insufficient' : '')}
              onClick={() => { setCategory(item.key); setExample(''); }}>
              <span><strong>{item.label}</strong><small>{item.incorrect} wrong / {item.scored} scored</small></span>
              <span className="heat-value" style={{ backgroundColor: 'rgba(255,255,255,' + (.06 + shade / 300) + ')' }}>
                {percent(item.failure_rate)}
              </span><Pill tone={item.signal === 'elevated' ? 'bright' : 'dark'}>{label(item.signal)}</Pill>
            </button>;
          })}</div>
        </Section>
        <Section title="Failure inspector" description={focused?.label}
          action={<span className="feature-icon"><Focus size={18} /></span>}>
          {specimen ? <>
            {focused.examples.length > 1 && <label className="inline-field example-field">Failed example
              <select value={specimen.question_id} onChange={event => setExample(event.currentTarget.value)}>
                {focused.examples.map((item, index) => <option key={item.question_id} value={item.question_id}>Example {index + 1}</option>)}
              </select></label>}
            <SampleInspector sample={specimen} />
          </> : <Empty title="No incorrect scored answers" description="Unparseable answers and provider errors are counted separately." />}
        </Section>
      </div>;
    }}</Resource>
  </>;
}

export function Reports() {
  const data = useResource<Run[]>('/evaluations');
  return <><Heading eyebrow="Management" title="Research Reports"
    description="Export persisted responses, scoring methodology and observed failure patterns." />
    <Section title="Available reports"><Resource resource={data}>{runs => {
      const entries = runs.filter(run => run.status === 'completed');
      return entries.length ? <div className="report-list">{entries.map(run =>
        <article className="list-row report-row" key={run.id}>
          <span className="feature-icon"><FileText size={19} /></span>
          <div><strong>{run.dataset_name}</strong><small>{run.model.id} · {date(run.created_at)} · {run.eligible} eligible</small></div>
          <div className="actions"><DownloadButton filename={'pesduo-' + run.id + '.json'} path={'/reports/' + run.id}>JSON</DownloadButton>
            <DownloadButton filename={'pesduo-' + run.id + '.csv'} path={'/reports/' + run.id + '?format=csv'}>CSV</DownloadButton>
            <Link className="button secondary small" to={'/evaluations/' + run.id}><ChartNoAxesColumn size={15} /> Results</Link></div>
        </article>)}</div> : <Empty title="No report sources yet" description="Reports become available after an evaluation completes."
          to="/evaluations" action="Open evaluations" />;
    }}</Resource></Section>
  </>;
}

function RunSelect({ labelText, value, onChange, runs, allowEmpty }: {
  labelText: string; value: string; onChange: (id: string) => void; runs: Run[]; allowEmpty?: boolean;
}) {
  return <label className="select-field">{labelText}<select value={value} onChange={event => onChange(event.currentTarget.value)}>
    {allowEmpty && <option value="">No comparison</option>}
    {runs.map(run => <option key={run.id} value={run.id}>{run.dataset_name} · {run.model.id} · {date(run.created_at)}</option>)}
  </select></label>;
}
