import { Check, Cpu } from 'lucide-react';
import { useState, type FormEvent } from 'react';
import { Link } from 'react-router-dom';
import { deleteConnection, post, type Model } from './api';
import { useResource } from './hooks';
import { date, Empty, ErrorBox, Heading, label, latency, Pill, Resource, Section } from './ui';

type Providers = { providers: Record<string, string>; max_requests: number; https: boolean };

export function ModelLab() {
  const models = useResource<Model[]>('/models');
  const providers = useResource<Providers>('/models/providers');
  const [busy, setBusy] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState('');
  const [provider, setProvider] = useState('openai');
  const [id, setId] = useState('');
  const [key, setKey] = useState('');
  const [budget, setBudget] = useState(1);
  const [consent, setConsent] = useState(false);
  const enabled = Boolean(providers.data?.https && providers.data.max_requests > 0);

  async function act(action: string, operation: () => Promise<Model | void>) {
    if (busy) return;
    setBusy(action); setError(null); setNotice('');
    try {
      const model = await operation();
      setNotice(model ? model.id + ' · Image input verified.' : 'Model disconnected.');
    } catch (cause) {
      setError((cause as Error).message);
    } finally {
      setBusy(''); models.refresh();
    }
  }

  function connect(event: FormEvent) {
    event.preventDefault();
    if (!enabled || !consent || busy) return;
    const apiKey = key;
    setKey('');
    void act('cloud', () => post<Model>('/models/connect', {
      provider, model_id: id.trim(), api_key: apiKey, max_requests: budget, authorized: consent,
    }));
  }

  return <>
    <Heading eyebrow="Model Evaluation" title="Model Laboratory"
      description="Verify the exact model with a small image question before benchmarking." />
    <div className="studio-grid">
      <Section title="Connect a provider">
        {providers.error && <ErrorBox message={providers.error} retry={providers.refresh} />}
        {providers.loading && <p role="status">Checking provider configuration…</p>}
        {!!providers.data && !enabled && <p className="provider-state">{providers.data.https
          ? 'Provider requests are disabled by the workspace operator.'
          : 'Provider keys require an HTTPS workspace. The local baseline remains available below.'}</p>}
        <form className="form" onSubmit={connect} autoComplete="off">
          <label>Provider<select aria-label="Provider" value={provider} disabled={!providers.data || Boolean(busy)}
            onChange={event => { setProvider(event.currentTarget.value); setKey(''); }}>
            {Object.entries(providers.data?.providers ?? {}).map(([value, name]) => <option key={value} value={value}>{name}</option>)}
          </select></label>
          <label>Exact model ID<input value={id} required maxLength={180} placeholder="Enter the provider model ID"
            onChange={event => setId(event.currentTarget.value)} disabled={!enabled || Boolean(busy)} /></label>
          <label>API key<input type="password" autoComplete="off" spellCheck={false} value={key} required minLength={8} maxLength={512}
            onChange={event => setKey(event.currentTarget.value)} disabled={!enabled || Boolean(busy)} /></label>
          <label>Authorized requests, including this test<input type="number" value={budget || ''} required min={1} max={providers.data?.max_requests || 1}
            onChange={event => setBudget(Number(event.currentTarget.value))} disabled={!enabled || Boolean(busy)} /></label>
          <label className="switch-row"><input type="checkbox" checked={consent} disabled={!enabled || Boolean(busy)}
            onChange={event => setConsent(event.currentTarget.checked)} />
            I authorize up to this many requests on my provider account.</label>
          <small>Set a spending limit with your provider before authorizing paid requests.</small>
          <button type="submit" className="button primary" disabled={!enabled || !consent || Boolean(busy)}>
            <Check size={16} />{busy === 'cloud' ? 'Testing connection…' : 'Test Connection'}
          </button>
        </form>
      </Section>
      <Section title="Model connections">
        <Resource resource={models}>{entries => entries.length ? <div className="model-stack">{entries.map(model => {
          const identity = model.connection_id ?? model.id;
          return <article className="connection" key={identity}>
            <div className="section-heading"><span className="feature-icon"><Cpu size={21} /></span>
              <Pill tone={model.status === 'verified' ? 'bright' : 'neutral'}>{label(model.status)}</Pill></div>
            <h3>{model.id}</h3><p>{model.provider}</p><small className="mono wrap">{model.revision}</small>
            {model.verification && <dl className="facts">
              <div><dt>Last verified</dt><dd>{date(model.verification.checked_at)}</dd></div>
              <div><dt>Probe latency</dt><dd>{latency(model.verification.latency_ms)}</dd></div>
              {model.remaining_requests !== undefined && <div><dt>Requests remaining</dt><dd>{model.remaining_requests}</dd></div>}
            </dl>}
            <div className="actions">
              {model.connection_id ? <button className="button secondary" type="button" disabled={Boolean(busy)}
                onClick={() => void act(identity, () => deleteConnection(identity))}>Disconnect</button> :
                <button className="button primary" type="button" disabled={Boolean(busy)} onClick={() =>
                  void act(identity, () => post<Model>('/models/verify?model_id=' + encodeURIComponent(model.id)))}>
                  <Check size={16} />{busy === identity ? 'Checking image input…' : model.status === 'verified' ? 'Verify again' : 'Verify image input'}
                </button>}
              {model.status === 'verified' && <Link className="button secondary" to="/evaluations">Open evaluations</Link>}
            </div>
          </article>;
        })}</div> : <Empty title="No model connections" description="Start the local SmolVLM baseline or connect an authorized cloud provider." />}</Resource>
      </Section>
    </div>
    {notice && <div className="job-status" role="status">{notice}</div>}
    {error && <ErrorBox message={error} />}
  </>;
}
