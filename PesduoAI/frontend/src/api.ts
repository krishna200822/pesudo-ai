export type JobStatus = 'queued' | 'running' | 'completed' | 'failed';
export type Job = { id: string; target: string; kind: string; status: JobStatus; done: number; total: number; stage: string; error: string | null };
export type RenderMode = 'fast' | 'realistic';
export type FamilyId = 'warehouse_logistics' | 'kitchen_household' | 'board_games_patterns';
export const familyNames: Record<FamilyId, string> = {
  warehouse_logistics: 'Warehouse & Logistics', kitchen_household: 'Kitchen & Household',
  board_games_patterns: 'Board Games & Patterns',
};
export type Renderer = { version: string; device: string; engine?: string };
export type Intervention = { type: string; label: string; lab: 'adversarial' | 'robustness'; severity: number; version: string; source_run_id: string | null; targeted_scenes: number };
export type DatasetForm = { name: string; family: FamilyId; mode: RenderMode; seed: number; scenes: number; density: string; occlusion: boolean };
export type Dataset = {
  id: string; name: string; mode: RenderMode; seed: number; created_at: string; version: number;
  scene_count: number; valid_questions: number; quarantined_questions: number;
  preview: string; renderer: Renderer; truth_version: string; validation_version: string; config: DatasetForm;
  parent_id?: string; intervention?: Intervention;
  family: FamilyId; scenario?: 'crate_move';
};
export type Question = {
  id: string; text: string; expected: string | null; category: string; difficulty: string; references: number[];
  program: { category: string; kinds?: string[]; kind?: string; row?: number };
  validation: { status: string; issues: string[] };
};
export type Instance = {
  id: number; kind: string; color: string; row: number; pixels: number; isolated_pixels: number;
  fraction: number; clear: boolean; bbox: number[] | null;
};
export type Scene = {
  id: string; index: number; seed: number; assets: { image: string; overlay: string; mask: string };
  scene: { width: number; height: number; condition?: 'before' | 'after' }; visibility: Instance[]; questions: Question[];
  validation_issues: string[]; sha256: Record<string, string>;
};
export type DatasetDetail = Dataset & { scenes: Scene[] };
export type Family = {
  id: FamilyId; name: string; available: boolean; description: string; modes?: { id: RenderMode; available: boolean }[];
  objects?: string[]; categories?: Record<string, string>; max_scenes?: number;
};
export type Model = {
  id: string; revision: string; status: 'verified' | 'unverified'; provider: string;
  verification: { checked_at: string; latency_ms: number } | null;
  connection_id?: string; remaining_requests?: number;
};
export type Metrics = {
  eligible: number; processed: number; scored: number; correct: number; incorrect: number;
  accuracy: number | null; coverage: number | null; reliability: number | null;
  unparseable: number; refused: number; provider_error: number; invalid_artifact: number;
  latency_mean_ms: number | null; latency_median_ms: number | null; latency_p95_ms: number | null;
  accuracy_interval_95: [number, number] | null;
};
export type Breakdown = Metrics & { key: string; label: string };
export type Sample = {
  question_id: string; scene_id: string; scene_index: number; question: string; category: string; difficulty: string;
  image: string; overlay: string; width?: number; height?: number; expected: string; answer: string | null; raw: string | null;
  status: 'correct' | 'incorrect' | 'unparseable' | 'provider_error' | 'refused' | 'invalid_artifact';
  latency_ms: number | null; error: string | null; annotations: Instance[];
};
export type BlindCategory = Breakdown & {
  failure_rate: number | null; failure_interval_95: [number, number] | null;
  signal: 'elevated' | 'no_elevation' | 'insufficient'; examples: Sample[];
};
export type Run = {
  id: string; dataset_id: string; dataset_name: string; model: Model; status: JobStatus;
  inference?: { prompt_version: string; parameters: Record<string, number> } | null;
  processed: number; eligible: number; created_at: string; scorer_version: string; job_id: string;
};
export type RunDetail = Run & {
  metrics: Metrics; by_category: Breakdown[]; by_difficulty: Breakdown[]; responses: Sample[];
  blind_spots: { minimum_scored: number; threshold: number; categories: BlindCategory[] };
};
export type ModelComparison = {
  dataset_id: string; dataset_name: string; dataset_version: number; family: FamilyId; scorer_version: string;
  question_ids: string[]; paired_scored: number; paired_accuracy: [number | null, number | null];
  models: { run_id: string; model: Model; metrics: Metrics; by_category: Breakdown[]; unscored: number; wrong_answers: Sample[] }[];
};
export type Dashboard = {
  counts: { datasets: number; images: number; validated: number; completed_runs: number; active_jobs: number; verified_models: number };
  datasets: Dataset[]; runs: Run[]; latest_metrics: Metrics | null;
};

export const api = '/api/v1';

async function response(url: string, options: RequestInit = {}) {
  const timeout = AbortSignal.timeout(55_000);
  const signal = options.signal ? AbortSignal.any([options.signal, timeout]) : timeout;
  let result: Response;
  try {
    result = await fetch(url, { ...options, signal, credentials: 'same-origin', cache: 'no-store' });
  } catch {
    if (options.signal?.aborted) throw new Error('Request cancelled.');
    if (timeout.aborted) throw new Error('The workspace request timed out. Try again.');
    throw new Error('The local Pesduo service could not be reached.');
  }
  if (!result.ok) {
    const data = await result.json().catch(() => null);
    const issue = data?.error?.details?.[0];
    const message = issue?.field ? issue.field.replace(/^body\./, '') + ' · ' + issue.message : data?.error?.message;
    throw new Error(message ?? 'The workspace returned an error (' + result.status + ').');
  }
  return result;
}

export async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const result = await response(api + path, options);
  if (!result.headers.get('content-type')?.includes('application/json')) {
    throw new Error('The workspace service returned an unexpected response.');
  }
  return await result.json() as T;
}

export function post<T>(path: string, payload?: object) {
  return request<T>(path, {
    method: 'POST',
    ...(payload ? { headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload) } : {}),
  });
}

export async function deleteConnection(connection: string) {
  await response(api + '/models/connections/' + encodeURIComponent(connection), { method: 'DELETE' });
}

export async function saveFile(path: string, filename: string) {
  const content = await (await response(api + path)).blob();
  const object = URL.createObjectURL(content);
  const link = document.createElement('a');
  link.href = object;
  link.download = filename;
  document.body.append(link);
  link.click();
  link.remove();
  window.setTimeout(() => URL.revokeObjectURL(object), 1_000);
}
