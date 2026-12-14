import { Injectable, computed, effect, inject, signal } from '@angular/core';
import { ApiError, ApiService } from './api.service';
import { AuthStore } from './auth.store';
import { columnOf, columnsIn, isBareColumn, masks, neededJoins, suggestSql, toCsv } from './sql';
import { Mapping, SourceTable, Spec, Status, TableJoin } from '../models/spec';

export type Stage = 'jobs' | 'discover' | 'map' | 'transform' | 'validate' | 'deploy' | 'library' | 'history' | 'users' | 'api';
export type MapView = 'joins' | 'table' | 'lineage' | 'document';
export type MapFilter = 'all' | 'recommended' | 'review' | 'gap' | 'unused';
export type Env = 'DEV' | 'TEST' | 'PROD';
export type Res = 'Pass' | 'Warning' | 'Fail' | 'Info' | 'Skipped';
type Busy = 'job' | 'generate' | 'checks' | 'deploy' | 'library';

export interface Check { name: string; scope?: string; res: Res; detail: string; }
export interface Preview { columns: string[]; rows: Record<string, unknown>[]; }
/** Result of loading the sample rows into a test table. `needs` lists files to add before it can run. */
export interface TestLoad {
  tested: boolean; reason: string; needs: ('source_sample' | 'reference')[];
  rows_read: number; rows_loaded: number; rows_rejected: number; rows_written: number; rows_filtered?: number; duration_s: number;
}
export interface Run {
  run_id: string; env: Env; target_table: string; started_at: string; duration_s: number; rows_written: number;
  passed: boolean; simulated?: boolean; approved_by: string | null; checks: Check[]; preview: Preview;
}
/** A live environment loads a real table in its catalog; the others are simulated. */
export interface EnvInfo { name: Env; configured: boolean; needs_approver: boolean; live: boolean; catalog: string; }
export interface TableInfo { name: string; comment: string; }
export interface Occupied { env: Env; existing_rows: number; target_table: string; }
export interface JobSummary {
  job_id: string; created_at: string; updated_at: string; source_table: string; target_table: string; joined: number; total: number; to_review: number;
  generated: boolean; checked: boolean; deployed: Env[]; simulated: boolean;
}
interface SavedJob {
  job_id: string; spec: Spec; draft: Spec; review: Mapping[] | null; joins: TableJoin[] | null; sql: string | null; problems: string[];
  checks: Check[] | null; load: TestLoad | null; runs: Run[]; revision: number;
}
export interface LibraryEntry { source_column: string; target_column: string; rule: string | null; project: string; }
export type SortKey = 'target' | 'source' | 'confidence' | 'status';
/** A source column picked for a target, waiting for the reviewer to check the SQL and save. */
export interface Proposal { column: string; source: string; sql: string; }
interface Toast { text: string; undo?: () => void; }

const STAGES: Stage[] = ['jobs', 'discover', 'map', 'transform', 'validate', 'deploy', 'library', 'history', 'users', 'api'];
export const ENVS: Env[] = ['DEV', 'TEST', 'PROD'];
export const isOpen = (m: Mapping) => m.status === 'review' || m.status === 'gap';
/** A gap has no SQL to approve; identity columns have none either but need none. */
export const canApprove = (m: Mapping) => m.status !== 'gap' && (!!m.expression || m.rule_type === 'generated');
export const isDecided = (m: { status: Status }) => m.status === 'approved' || m.status === 'rejected';
const ORDER: Record<Status, number> = { gap: 0, review: 0, recommended: 1, approved: 2, rejected: 2 };
const SORTS: Record<SortKey, (m: Mapping) => string | number> = {
  target: m => m.target_column, source: m => m.source_columns.join(', ') || '~', confidence: m => m.confidence,
  status: m => ['gap', 'review', 'recommended', 'approved', 'rejected'].indexOf(m.status),
};
const RANK: Record<Res, number> = { Fail: 0, Warning: 1, Pass: 2, Info: 3, Skipped: 4 };

/** App state shared by all pages: current job, spec, decisions and results. */
@Injectable({ providedIn: 'root' })
export class StudioStore {
  readonly api = inject(ApiService);
  readonly auth = inject(AuthStore);
  readonly canEdit = computed(() => this.auth.can('reviewer'));
  readonly canRelease = computed(() => this.auth.can('releaser'));
  readonly stage = signal<Stage>('jobs');
  readonly spec = signal<Spec | null>(null);
  readonly job = signal<string | null>(null);
  readonly newJob = signal(false);
  readonly jobs = signal<JobSummary[]>([]);
  readonly jobsLoaded = signal(false);
  /** True while an earlier job is being opened. */
  readonly opening = signal(false);

  readonly view = signal<MapView>('table');
  readonly filter = signal<MapFilter>('all');
  readonly query = signal('');
  readonly sort = signal<{ key: SortKey; desc: boolean } | null>(null);
  readonly selected = signal<string | null>(null);
  readonly proposal = signal<Proposal | null>(null);

  readonly sql = signal<string | null>(null);
  readonly problems = signal<string[]>([]);
  readonly checks = signal<Check[] | null>(null);
  readonly testLoad = signal<TestLoad | null>(null);
  /** First loaded rows. The server does not keep them, so they are gone after a refresh. */
  readonly loaded = signal<Preview | null>(null);
  readonly env = signal<Env>('DEV');
  readonly runs = signal<Run[]>([]);

  readonly envs = signal<EnvInfo[]>([]);
  readonly conns = signal<string[]>([]);
  /** What is missing from a half-finished database setup. */
  readonly connProblem = signal('');
  /** Target tables can be chosen from the database. */
  readonly connTargets = signal(false);
  /** The target already has rows, so someone has to say what happens to them. */
  readonly occupied = signal<Occupied | null>(null);
  readonly library = signal<LibraryEntry[]>([]);
  readonly libraryLoading = signal(false);
  readonly busy = signal<Busy | null>(null);
  readonly toast = signal<Toast | null>(null);

  /** Mappings as the agent drafted them, for undo. */
  private original = new Map<string, Mapping>();
  /** Saves run one after another, so an older one never lands last. */
  private saving: Promise<void> = Promise.resolve();
  /** Version of the job these mappings are based on. The server refuses a save based on an older one. */
  private revision = 0;
  /** Goes up when someone else's version replaces ours, so saves still waiting are dropped. */
  private epoch = 0;
  private toastTimer?: ReturnType<typeof setTimeout>;

  readonly mappings = computed(() => this.spec()?.mappings ?? []);
  /** Source tables, the main one first. */
  readonly tables = computed<SourceTable[]>(() => {
    const spec = this.spec();
    return !spec ? [] : spec.source_tables?.length ? spec.source_tables : [{ name: spec.source_table, alias: 'src', rows: spec.rows_profiled, why: '' }];
  });
  readonly joins = computed(() => this.spec()?.joins ?? []);
  readonly neededJoins = computed(() => neededJoins(this.joins(), this.mappings()));
  readonly openJoins = computed(() => this.neededJoins().filter(j => j.status === 'review' || j.status === 'gap'));
  readonly current = computed(() => this.mappings().find(m => m.target_column === this.selected()) ?? null);
  /** Source columns no loaded mapping reads. Follows the reviewer's changes. */
  readonly unused = computed(() => {
    const spec = this.spec();
    if (!spec) return [];
    const names = Object.keys(spec.source_profile ?? {});
    if (!names.length) return spec.unused_source_columns;
    const used = new Set([...spec.mappings.filter(m => m.status !== 'rejected').flatMap(m => m.source_columns),
      ...this.neededJoins().flatMap(j => j.keys.flatMap(k => [k.left, k.right]))]);
    return names.filter(n => !used.has(n));
  });
  readonly counts = computed(() => {
    const n = (s: Status) => this.mappings().filter(m => m.status === s).length;
    const review = n('review'), gap = n('gap'), joins = this.openJoins().length;
    return { total: this.mappings().length, recommended: n('recommended'), review, gap, joins, open: review + gap + joins,
      decided: n('approved') + n('rejected'), unused: this.unused().length };
  });
  readonly rows = computed(() => {
    const f = this.filter(), q = this.query().trim().toLowerCase();
    const sort = this.sort(), by = sort && SORTS[sort.key];
    return this.mappings()
      .filter(m => (f === 'all' || m.status === f)
        && (!q || `${m.target_column} ${m.source_columns.join(' ')} ${m.rule_type} ${m.expression ?? ''}`.toLowerCase().includes(q)))
      .sort((a, b) => {
        if (!by) return ORDER[a.status] - ORDER[b.status];
        const x = by(a), y = by(b);
        return (x < y ? -1 : x > y ? 1 : 0) * (sort.desc ? -1 : 1);
      });
  });
  readonly failed = computed(() => (this.checks() ?? []).filter(c => c.res === 'Fail').length);
  readonly deployed = computed(() => new Set(this.runs().filter(r => r.passed && !!r.simulated !== !!this.envs().find(e => e.name === r.env)?.live).map(r => r.env)));
  readonly done = computed<Record<Stage, boolean>>(() => ({
    discover: !!this.spec(),
    map: !!this.spec() && this.counts().open === 0,
    transform: !!this.sql() && !this.problems().length,
    validate: !!this.checks() && !this.failed() && !!this.testLoad()?.tested,
    deploy: this.deployed().size > 0,
    jobs: false, library: false, history: false, users: false, api: false,
  }));
  readonly unsaved = computed(() => {
    const spec = this.spec();
    if (!spec) return [];
    const project = `${spec.source_table} → ${spec.target_table}`;
    const key = (e: LibraryEntry) => `${e.source_column}|${e.target_column}|${e.project}`;
    const saved = new Set(this.library().map(key));
    return spec.mappings.filter(m => m.status === 'approved' && m.source_columns.length)
      .map<LibraryEntry>(m => ({ source_column: columnOf(m.source_columns[0]), target_column: m.target_column, rule: m.expression, project }))
      .filter(e => !saved.has(key(e)));
  });

  constructor() {
    if (!this.api.live) { this.loadDemo(); return; }
    this.api.get<{ environments: EnvInfo[] }>('/environments').then(r => this.envs.set(r.environments), e => this.fail(e));
    this.api.get<{ connections: string[]; problem: string; targets: boolean }>('/connections')
      .then(r => { this.conns.set(r.connections); this.connProblem.set(r.problem); this.connTargets.set(r.targets); }, e => this.fail(e));
    this.refreshLibrary();
    this.refreshJobs();
    // The address holds the open job, so refreshing the page returns to it.
    const [, id, stage] = location.hash.match(/^#(job-[0-9a-f]+)(?:\/(\w+))?$/) ?? [];
    if (id) this.openJob(id, STAGES.find(s => s === stage));
    effect(() => {
      const job = this.job(), hash = job ? `#${job}/${this.stage()}` : '';
      if (!this.opening()) history.replaceState(null, '', location.pathname + location.search + hash);
    });
  }

  loadDemo(): void {
    const el = document.getElementById('spec-data');
    const spec = el?.textContent ? JSON.parse(el.textContent) : null;
    if (spec) this.load(spec, null);
  }

  go(stage: Stage): void {
    this.stage.set(stage);
    this.newJob.set(false);
    if (stage === 'jobs') this.refreshJobs();
    if (stage === 'library') this.refreshLibrary();
    window.scrollTo(0, 0);
  }

  /** Show the empty job form; the open job stays open behind it. */
  startNew(): void { this.go('discover'); this.newJob.set(true); }

  notify(text: string, undo?: () => void): void {
    clearTimeout(this.toastTimer);
    this.toast.set({ text, undo });
    this.toastTimer = setTimeout(() => this.toast.set(null), undo ? 7000 : 4000);
  }
  private fail(e: unknown): void { this.notify(e instanceof Error ? e.message : 'Something went wrong'); }

  private async run(kind: Busy, work: () => Promise<void>): Promise<void> {
    if (this.busy()) return;
    this.busy.set(kind);
    try { await work(); } catch (e) { if (!this.conflict(e)) this.fail(e); } finally { this.busy.set(null); }
  }
  /** Resolves when every decision made so far has been saved. */
  settled(): Promise<void> { return this.saving; }

  /** Someone else changed the job first: show their version. */
  private conflict(e: unknown): boolean {
    const job = this.job();
    if (!(e instanceof ApiError) || e.status !== 409 || !job) return false;
    const epoch = ++this.epoch;
    setTimeout(async () => {
      if (epoch !== this.epoch) return;   // a later conflict does the same
      await this.openJob(job, this.stage());
      this.notify(e.message);
    });
    return true;
  }

  async listTables(side: 'source' | 'target'): Promise<TableInfo[]> {
    return (await this.api.get<{ tables: TableInfo[] }>(`/connections/${this.conns()[0]}/tables?side=${side}`)).tables;
  }

  // ----- Job -----
  startJob(form: FormData): Promise<void> {
    return this.run('job', async () => {
      const r = await this.api.postForm<{ job_id: string; spec: Spec }>('/mapping-jobs', form);
      this.load(r.spec, r.job_id);
      this.stage.set('discover');
      this.refreshJobs();
    });
  }

  async refreshJobs(): Promise<void> {
    if (!this.api.live) return;
    await this.saving;
    try { this.jobs.set(await this.api.get<JobSummary[]>('/mapping-jobs')); } catch (e) { this.fail(e); } finally { this.jobsLoaded.set(true); }
  }

  /** Carry on with a saved job where the reviewer left it. */
  async openJob(id: string, stage: Stage = 'map'): Promise<void> {
    if (this.busy() || this.opening()) return;
    this.opening.set(true);
    try {
      await this.saving;
      const j = await this.api.get<SavedJob>(`/mapping-jobs/${id}`);
      this.load(j.draft, j.job_id);
      this.revision = j.revision;
      this.spec.set({ ...j.draft, mappings: j.review ?? j.spec.mappings, joins: j.joins ?? j.draft.joins });
      this.sql.set(j.sql); this.problems.set(j.problems); this.runs.set(j.runs);
      if (j.checks) this.showChecks(j.checks, j.load);
      this.go(stage);
    } catch (e) { this.fail(e); } finally { this.opening.set(false); }
  }

  deleteJob(id: string): Promise<void> {
    return this.run('job', async () => {
      await this.saving;
      await this.api.delete(`/mapping-jobs/${id}`);
      if (this.job() === id) { this.spec.set(null); this.job.set(null); this.runs.set([]); this.select(null); this.clearResults(); }
      this.jobs.update(x => x.filter(j => j.job_id !== id));
      this.toast.set(null);   // its Undo would belong to the deleted job
    });
  }

  private saveReview(): void {
    const job = this.job(), mappings = this.mappings(), epoch = this.epoch;
    if (!job) return;
    this.saving = this.saving.then(async () => {
      if (epoch !== this.epoch) return;
      const r = await this.api.putJson<{ revision: number }>(`/specs/${job}/review`, { mappings, revision: this.revision });
      if (this.job() === job) this.revision = r.revision;
    }).catch(e => {
      if (!this.conflict(e)) this.notify(e instanceof ApiError ? `Your last change was not saved. ${e.message}` : 'Your last change was not saved. Check that the server is running.');
    });
  }

  private load(spec: Spec, job: string | null): void {
    this.original = new Map(spec.mappings.map(m => [m.target_column, m]));
    this.spec.set(spec); this.job.set(job); this.newJob.set(false); this.revision = 0;
    this.select(null); this.sort.set(null); this.filter.set('all'); this.query.set(''); this.view.set('table');
    this.runs.set([]); this.occupied.set(null); this.env.set('DEV'); this.toast.set(null);
    this.clearResults();
  }

  // ----- Review decisions -----
  /** Open a mapping in the drawer, or close it with null. */
  select(column: string | null): void { this.proposal.set(null); this.selected.set(column); }
  /** Show a mapping from another page. */
  openMapping(column: string): void {
    this.view.set('table'); this.filter.set('all'); this.query.set('');
    this.go('map'); this.select(column);
  }
  openJoinsView(): void { this.go('map'); this.select(null); this.view.set('joins'); }
  /** Joins come first: a wrong one makes every column from that table wrong. */
  openNext(): void {
    if (this.openJoins().length) { this.openJoinsView(); return; }
    const m = this.mappings().find(isOpen); if (m) this.openMapping(m.target_column);
  }

  /** Suggest another source column. Nothing changes until the reviewer saves the SQL. */
  propose(column: string, source: string): void {
    const m = this.mappings().find(x => x.target_column === column), spec = this.spec();
    if (!m || !spec) return;
    if (!this.canEdit()) { this.select(column); return; }
    if (m.rule_type === 'generated') { this.notify(`${column} is generated by the target`); return; }
    if (m.source_columns.length === 1 && m.source_columns[0] === source) { this.select(column); return; }
    this.proposal.set({ column, source, sql: suggestSql(m, source, spec.source_profile[source]?.data_type ?? '') });
    this.selected.set(column);
  }

  /** Generated SQL and checks no longer match once a decision changes. */
  private clearResults(): void { this.sql.set(null); this.problems.set([]); this.checks.set(null); this.testLoad.set(null); this.loaded.set(null); }

  private setMappings(next: Mapping[]): void {
    const spec = this.spec();
    if (!this.canEdit()) { this.notify('Your role can only view mappings'); return; }
    // Show the signature at once. The server sets the real one.
    const before = new Map(this.mappings().map(m => [m.target_column, m]));
    const mappings = next.map(m => m === before.get(m.target_column) || m.reviewed_at !== before.get(m.target_column)?.reviewed_at ? m
      : isDecided(m) ? { ...m, reviewed_by: this.auth.user()?.name, reviewed_at: new Date().toISOString() } : { ...m, reviewed_by: null, reviewed_at: null });
    if (spec) this.spec.set({ ...spec, mappings });
    this.clearResults();
    this.saveReview();
  }

  /** Apply a decision, then move on to the next mapping that needs a person. */
  private decide(column: string, patch: Partial<Mapping>, text: string): void {
    const before = this.mappings(), at = before.findIndex(m => m.target_column === column);
    this.setMappings(before.map(m => m.target_column === column ? { ...m, ...patch } : m));
    this.notify(`${column} ${text}`, () => this.restore(before));
    const all = this.mappings();
    this.select([...all.slice(at + 1), ...all.slice(0, at)].find(isOpen)?.target_column ?? null);
  }
  private restore(mappings: Mapping[]): void { this.setMappings(mappings); this.toast.set(null); }

  approve(m: Mapping): void {
    this.decide(m.target_column, { status: 'approved', reviewer_decision: 'approve', reviewer_comment: null }, 'approved');
  }
  reject(m: Mapping, reason: string): void {
    this.decide(m.target_column, { status: 'rejected', reviewer_decision: 'reject', reviewer_comment: reason || null }, 'rejected');
  }
  saveEdit(m: Mapping, expression: string): void {
    const profile = this.spec()?.source_profile ?? {}, names = Object.keys(profile);
    const changed = expression !== m.expression;
    const source_columns = names.length && changed ? columnsIn(expression, names) : m.source_columns;
    const moved = source_columns.join() !== m.source_columns.join();
    const pii = moved ? source_columns.some(c => profile[c]?.pii_class === 'PII') : m.pii;
    this.decide(m.target_column, {
      expression, source_columns, pii, status: 'approved', reviewer_decision: 'edit',
      rule_type: !changed ? m.rule_type : isBareColumn(expression) ? 'direct' : pii && masks(expression) ? 'masking'
        : !moved && m.rule_type !== 'masking' && m.rule_type !== 'direct' && m.rule_type !== 'business_rule_required' ? m.rule_type : 'derived',
      // The agent's reasons were about the old source.
      ...(moved ? { warnings: [], evidence: [], signals: {}, business_rule: 'Written by a reviewer', rationale: 'A reviewer chose the source for this column.' } : {}),
    }, 'saved');
  }
  undo(m: Mapping): void {
    const original = this.original.get(m.target_column);
    this.proposal.set(null);
    if (original) this.setMappings(this.mappings().map(x => x.target_column === m.target_column ? original : x));
  }
  readonly readyJoins = computed(() => this.neededJoins().filter(j => j.status === 'recommended'));
  approveAll(): void {
    const before = this.mappings(), n = this.counts().recommended, joins = this.joins(), ready = new Set(this.readyJoins());
    this.setMappings(before.map(m => m.status === 'recommended' ? { ...m, status: 'approved', reviewer_decision: 'approve' } : m));
    const text = `${n + ready.size} approved`;
    this.notify(text, () => { this.restore(before); if (ready.size) this.putJoins(joins).catch(e => this.fail(e)); });
    if (ready.size) this.putJoins(joins.map(j => ready.has(j) ? { ...j, status: 'approved' as const } : j)).catch(e => { if (!this.conflict(e)) this.fail(e); });
  }

  // ----- Joins -----
  /** Save the joins, then show them as the server checked and measured them. */
  private putJoins(joins: TableJoin[]): Promise<void> {
    const job = this.job(), epoch = this.epoch;
    const sent = this.saving.then(async () => {
      if (!job || epoch !== this.epoch) return;
      const r = await this.api.putJson<{ revision: number; joins: TableJoin[] }>(`/specs/${job}/review`, { mappings: this.mappings(), joins, revision: this.revision });
      const spec = this.spec();
      if (this.job() !== job || !spec) return;
      this.revision = r.revision;
      this.spec.set({ ...spec, joins: r.joins });
      this.clearResults();
    });
    this.saving = sent.catch(() => { /* the caller shows it */ });
    return sent;
  }
  /** Returns what is wrong with the change, or nothing when it is saved. */
  async changeJoin(alias: string, patch: Partial<TableJoin>, text: string): Promise<string> {
    const before = this.joins(), table = before.find(j => j.alias === alias)?.table;
    try {
      await this.putJoins(before.map(j => j.alias === alias ? { ...j, ...patch } : j));
      this.notify(`${table} ${text}`);
      return '';
    } catch (e) { return this.conflict(e) ? '' : e instanceof Error ? e.message : 'Something went wrong'; }
  }

  /** Approve or reject several rows at once. Rows without SQL cannot be approved. */
  decideMany(columns: Set<string>, approve: boolean): void {
    const before = this.mappings();
    const hit = (m: Mapping) => columns.has(m.target_column) && (!approve || canApprove(m));
    const n = before.filter(hit).length, skipped = columns.size - n;
    if (n) {
      this.setMappings(before.map(m => !hit(m) ? m : approve
        ? { ...m, status: 'approved', reviewer_decision: m.reviewer_decision === 'edit' ? 'edit' : 'approve', reviewer_comment: null }
        : { ...m, status: 'rejected', reviewer_decision: 'reject' }));
    }
    const text = `${n} ${approve ? 'approved' : 'rejected'}` + (skipped ? `, ${skipped} still need${skipped === 1 ? 's' : ''} a rule` : '');
    this.notify(text, n ? () => this.restore(before) : undefined);
  }
  toggleSort(key: SortKey): void {
    const s = this.sort();
    this.sort.set(s?.key !== key ? { key, desc: key === 'confidence' } : s.desc === (key === 'confidence') ? { key, desc: !s.desc } : null);
  }

  // ----- Pipeline -----
  generate(): Promise<void> {
    return this.run('generate', async () => {
      if (!this.job()) throw new Error('Start a job first');
      await this.saving;
      // Send the expression with every decision, so redoing a job never keeps an edit that was undone.
      const decisions = Object.fromEntries(this.mappings().filter(m => m.reviewer_decision).map(m => [m.target_column,
        { decision: m.reviewer_decision, comment: m.reviewer_comment, expression: m.expression }]));
      const r = await this.api.postJson<{ sql: string; problems: string[] }>(
        `/specs/${this.job()}/reviews`, { decisions, include_recommended: true, revision: this.revision });
      this.sql.set(r.sql); this.problems.set(r.problems); this.checks.set(null);
    });
  }

  runChecks(): Promise<void> {
    return this.run('checks', async () => {
      const r = await this.api.postJson<{ checks: Check[]; load: TestLoad; preview: Preview }>(`/specs/${this.job()}/validation-runs`, {});
      this.showChecks(r.checks, r.load, r.preview);
    });
  }
  /** Give the server the sample rows again, then run the checks. */
  async addSamples(form: FormData): Promise<void> {
    let added = false;
    await this.run('checks', async () => { await this.api.postForm(`/mapping-jobs/${this.job()}/samples`, form); added = true; });
    if (added) await this.runChecks();
  }
  private showChecks(server: Check[], load: TestLoad | null, preview: Preview | null = null): void {
    // Jobs checked before the test load existed have no result: their rows are gone too.
    this.testLoad.set(load ?? { tested: false, reason: '', needs: ['source_sample'], rows_read: 0, rows_loaded: 0, rows_rejected: 0, rows_written: 0, duration_s: 0 });
    this.loaded.set(preview?.rows.length ? preview : null);
    this.checks.set([...this.specChecks(), ...server].sort((a, b) => RANK[a.res] - RANK[b.res]));
  }

  /** Checks that only need the reviewed spec. */
  private specChecks(): Check[] {
    const used = this.mappings().filter(m => m.status === 'approved' || m.status === 'recommended');
    const names = (ms: Mapping[]) => ms.map(m => m.target_column).join(', ');
    const warned = (rx: RegExp) => used.filter(m => m.warnings.some(w => rx.test(w)));
    const exposed = used.filter(m => m.pii && m.rule_type !== 'masking');
    const lookups = warned(/missing from|lookup codes/), misfit = warned(/do not fit|rounds|overflows|not numeric|too short|order is unclear/);
    const unchecked = warned(/^No sample rows: check (?!the lookup)/);
    return [
      { name: 'SQL syntax', scope: 'Pipeline', res: this.problems().length ? 'Fail' : 'Pass', detail: this.problems().join(' ') || 'Parses without errors' },
      { name: 'PII masked', scope: 'Privacy', res: exposed.length ? 'Fail' : 'Pass', detail: exposed.length ? `Not masked: ${names(exposed)}` : 'No unmasked PII' },
      { name: 'Lookup codes', scope: 'Data', res: lookups.length ? 'Warning' : 'Pass', detail: lookups.flatMap(m => m.warnings).join(' ') || (used.some(m => m.rule_type === 'lookup') ? 'All codes found' : 'No lookups used') },
      { name: 'Type fit', scope: 'Target', res: misfit.length || unchecked.length ? 'Warning' : 'Pass',
        detail: [misfit.length ? `Check: ${names(misfit)}.` : '', unchecked.length ? `No sample rows to check: ${names(unchecked)}.` : ''].filter(Boolean).join(' ')
          || (this.spec()?.rows_profiled ? 'Types and lengths fit' : 'Declared types fit; there were no sample rows to check') },
      { name: 'Unused columns', scope: 'Source', res: 'Info', detail: this.unused().join(', ') || 'None' },
    ];
  }

  deploy(mode?: 'append' | 'replace'): Promise<void> {
    return this.run('deploy', async () => {
      const env = this.env(), job = this.job();
      const r = await this.api.postJson<Run | Occupied>('/deployments', { job_id: job, env, mode });
      if (this.job() !== job) return;
      if ('existing_rows' in r) { this.occupied.set({ ...r, env }); return; }
      this.occupied.set(null);
      this.runs.update(x => [r, ...x]);
      this.notify(r.simulated ? `${env}: simulated, no data loaded` : r.passed ? `${env}: ${r.rows_written.toLocaleString()} rows loaded` : `${env}: not loaded`);
    });
  }

  // ----- Library -----
  async refreshLibrary(): Promise<void> {
    if (!this.api.live) return;
    this.libraryLoading.set(true);
    try { this.library.set((await this.api.get<{ entries: LibraryEntry[] }>('/library')).entries); }
    catch (e) { this.fail(e); } finally { this.libraryLoading.set(false); }
  }
  saveLibrary(): Promise<void> {
    return this.run('library', async () => {
      const r = await this.api.postJson<{ added: number; entries: LibraryEntry[] }>('/library', { entries: this.unsaved() });
      this.library.set(r.entries);
      this.notify(`${r.added} saved`);
    });
  }

  // ----- Files -----
  fileStem(): string { return (this.spec()?.target_table.split('.').pop() ?? 'mapping').toLowerCase(); }
  download(name: string, text: string, type = 'text/plain'): void {
    const a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob([text], { type }));
    a.download = name;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  }
  exportCsv(): void { const s = this.spec(); if (s) this.download(`stm_${this.fileStem()}.csv`, toCsv(s), 'text/csv'); }
  copy(text: string): void {
    navigator.clipboard?.writeText(text).then(() => this.notify('Copied'), () => this.notify('Copy blocked by the browser'));
  }
}
