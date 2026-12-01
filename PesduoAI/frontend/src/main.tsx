import '@fontsource/inter/latin-400.css';
import '@fontsource/inter/latin-500.css';
import '@fontsource/inter/latin-600.css';
import '@fontsource/space-grotesk/latin-500.css';
import '@fontsource/space-grotesk/latin-600.css';
import '@fontsource/space-grotesk/latin-700.css';
import '@fontsource/ibm-plex-mono/latin-400.css';
import './theme.css';

import {
  Activity, Boxes, ChartNoAxesColumn, ChevronRight, CircleHelp, Cpu, Database, FileText,
  Focus, LayoutDashboard, Menu, ScanLine, Settings, ShieldCheck, TestTubeDiagonal, Workflow as WorkflowIcon, X,
} from 'lucide-react';
import { StrictMode, useEffect, useRef, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { BrowserRouter, Link, NavLink, Route, Routes, useLocation } from 'react-router-dom';
import type { Family } from './api';
import { DatasetDetail, DatasetStudio } from './datasets';
import { EvaluationCenter, EvaluationDetail } from './evaluations';
import { FutureScope, JudgingDemo } from './hackathon';
import { useResource } from './hooks';
import { ResearchLab } from './labs';
import { ModelLab } from './models';
import { ImageFamilies, Overview } from './overview';
import { BlindSpots, PerformanceArena, Reports } from './research';
import { Empty, Heading, Pill, Resource, Section } from './ui';

const groups = [
  { name: 'Workspace', links: [
    { to: '/', name: 'Overview', icon: LayoutDashboard },
    { to: '/judging-demo', name: 'Judging Demo', icon: Focus },
    { to: '/image-families', name: 'Image Families', icon: Boxes },
    { to: '/datasets', name: 'Dataset Studio', icon: Database },
  ] },
  { name: 'Model Evaluation', links: [
    { to: '/models', name: 'Model Laboratory', icon: Cpu },
    { to: '/evaluations', name: 'Evaluation Center', icon: Activity },
    { to: '/comparison', name: 'Performance Arena', icon: ChartNoAxesColumn },
  ] },
  { name: 'Research & Analysis', links: [
    { to: '/blind-spots', name: 'Blind Spot Intelligence', icon: Focus },
    { to: '/adversarial', name: 'Adversarial Challenge Lab', icon: TestTubeDiagonal },
    { to: '/robustness', name: 'Visual Robustness Lab', icon: ShieldCheck },
  ] },
  { name: 'Management', links: [
    { to: '/reports', name: 'Research Reports', icon: FileText },
    { to: '/settings', name: 'Settings', icon: Settings },
    { to: '/future-scope', name: 'Future Scope', icon: WorkflowIcon },
  ] },
];

type Health = { status: string; version: string; scope: string };

function App() {
  const location = useLocation();
  const [mobilePath, setMobilePath] = useState<string | null>(null);
  const menuOpen = mobilePath === location.pathname;
  const menuTrigger = useRef<HTMLButtonElement>(null);
  const menuClose = useRef<HTMLButtonElement>(null);
  const health = useResource<Health>('/health');
  const parent = '/' + (location.pathname.split('/')[1] ?? '');
  const active = groups.flatMap(group => group.links).find(entry => entry.to === parent);
  useEffect(() => {
    window.scrollTo({ top: 0 });
    document.title = (active?.name ?? 'Workspace') + ' · Pesduo AI';
  }, [location.pathname, active]);
  useEffect(() => {
    if (!menuOpen) return;
    menuClose.current?.focus();
    const desktop = window.matchMedia('(min-width: 851px)');
    const closeOnDesktop = () => { if (desktop.matches) setMobilePath(null); };
    const close = (event: KeyboardEvent) => { if (event.key === 'Escape') setMobilePath(null); };
    desktop.addEventListener('change', closeOnDesktop);
    window.addEventListener('keydown', close);
    return () => {
      window.removeEventListener('keydown', close);
      desktop.removeEventListener('change', closeOnDesktop);
      menuTrigger.current?.focus();
    };
  }, [menuOpen]);
  return <div className="app">
    <a className="skip" href="#content">Skip to content</a>
    {menuOpen && <button className="mobile-backdrop" aria-label="Close navigation" tabIndex={-1} onClick={() => setMobilePath(null)} />}
    <aside className={'sidebar ' + (menuOpen ? 'open' : '')} aria-label="Workspace sidebar">
      <div className="brand-row">
        <Link to="/" className="brand" onClick={() => setMobilePath(null)}><span className="brand-mark"><ScanLine size={24} /></span>
          <span><strong>Pesduo<span> AI</span></strong><small>Visual benchmark studio</small></span></Link>
        <button ref={menuClose} className="icon-button mobile-close" type="button" aria-label="Close navigation" onClick={() => setMobilePath(null)}><X size={22} /></button>
      </div>
      <nav className="side-nav" aria-label="Main navigation">
        {groups.map(group => <div className="nav-group" key={group.name}><h2>{group.name}</h2>
          {group.links.map(({ to, name, icon: Icon }) => <NavLink end={to === '/'} key={to} to={to}
            onClick={() => setMobilePath(null)} className={({ isActive }) => isActive ? 'nav-link active' : 'nav-link'}>
            <Icon size={17} /><span>{name}</span></NavLink>)}
        </div>)}
      </nav>
      <div className="sidebar-footer"><a href="/openapi.json" className="nav-link"><CircleHelp size={17} /><span>API schema</span></a></div>
    </aside>
    <div className="workspace" inert={menuOpen}>
      <header className="topbar">
        <div className="crumbs"><button ref={menuTrigger} type="button" className="icon-button mobile-menu"
          aria-label="Open navigation" aria-expanded={menuOpen} onClick={() => setMobilePath(location.pathname)}><Menu size={23} /></button>
          <span>Pesduo AI</span><ChevronRight size={15} /><strong>{active?.name ?? 'Workspace'}</strong></div>
        <div className="top-status">
          <span className={'status-dot ' + (health.data?.status === 'ready' ? 'on' : '')} />
          <span>{health.error ? 'API unavailable' : health.data?.status === 'ready' ? 'Local API ready' : 'Checking API'}</span>
        </div>
      </header>
      <main id="content" tabIndex={-1} className="content">
        <Routes>
          <Route path="/" element={<Overview />} />
          <Route path="/judging-demo" element={<JudgingDemo />} />
          <Route path="/image-families" element={<ImageFamilies />} />
          <Route path="/datasets" element={<DatasetStudio />} />
          <Route path="/datasets/:datasetId" element={<DatasetDetail />} />
          <Route path="/models" element={<ModelLab />} />
          <Route path="/evaluations" element={<EvaluationCenter />} />
          <Route path="/evaluations/:runId" element={<EvaluationDetail />} />
          <Route path="/comparison" element={<PerformanceArena />} />
          <Route path="/blind-spots" element={<BlindSpots />} />
          <Route path="/adversarial" element={<ResearchLab key="adversarial" kind="adversarial" />} />
          <Route path="/robustness" element={<ResearchLab key="robustness" kind="robustness" />} />
          <Route path="/reports" element={<Reports />} />
          <Route path="/settings" element={<PlatformSettings />} />
          <Route path="/future-scope" element={<FutureScope />} />
          <Route path="*" element={<Section title="Page not found"><Empty title="This workspace route does not exist"
            to="/" action="Return to overview" /></Section>} />
        </Routes>
      </main>
    </div>
  </div>;
}

function PlatformSettings() {
  const health = useResource<Health>('/health');
  const readiness = useResource<{ database: string }>('/ready');
  const capabilities = useResource<Family[]>('/image-families');
  return <><Heading eyebrow="Management" title="Settings" description="Inspect local workspace services and render capabilities." />
    <div className="workspace-grid">
      <Section title="Workspace runtime"><Resource resource={health}>{item => <dl className="facts">
        <div><dt>Environment</dt><dd>{item.scope}</dd></div>
        <div><dt>Application version</dt><dd className="mono">{item.version}</dd></div>
      </dl>}</Resource>
        <Resource resource={readiness}>{item => <dl className="facts"><div><dt>Database</dt><dd><Pill>{item.database}</Pill></dd></div></dl>}</Resource>
      </Section>
      <Section title="Rendering"><Resource resource={capabilities}>{items => <dl className="facts">
        {items.find(item => item.available)?.modes?.map(mode =>
          <div key={mode.id}><dt>{mode.id === 'fast' ? 'Fast Mode' : 'Realistic Mode'}</dt>
            <dd><Pill>{mode.available ? 'Configured' : 'Unavailable'}</Pill></dd></div>)}
      </dl>}</Resource></Section>
    </div></>;
}

createRoot(document.getElementById('root')!).render(<StrictMode><BrowserRouter><App /></BrowserRouter></StrictMode>);
