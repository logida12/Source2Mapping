import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { JobSummary, StudioStore } from '../core/studio.store';
import { EmptyComponent } from '../shared/empty.component';
import { IconComponent, IconName } from '../shared/icon.component';

type JobFilter = 'all' | 'review' | 'ready' | 'deployed';
const TESTS: Record<JobFilter, (j: JobSummary) => boolean> = {
  all: () => true, review: j => j.to_review > 0, ready: j => !j.to_review && !j.deployed.length, deployed: j => j.deployed.length > 0,
};

/** Jobs: every saved mapping job and how far it has got. */
@Component({
  selector: 'app-jobs',
  imports: [EmptyComponent, IconComponent],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
  <div class="page">
    <div class="pagehead"><h1>Jobs</h1>
      @if (s.api.live && s.canEdit()) { <button type="button" class="btn primary" (click)="s.startNew()"><app-icon name="plus" />New job</button> }</div>
    @if (!s.api.live) {
      <div class="card"><app-empty icon="api" heading="Server offline" text="Start the server, then reload this page." /></div>
    } @else if (s.opening() || !s.jobsLoaded()) {
      <div class="card pad stack" role="status" aria-label="Loading">@for (w of [90, 70, 80]; track w) { <div class="skel" [style.width.%]="w"></div> }</div>
    } @else if (!s.jobs().length) {
      <div class="card"><app-empty icon="jobs" [heading]="s.canEdit() ? 'Start your first mapping' : 'No jobs yet'" [text]="s.canEdit() ? 'Upload a source and a target schema. The agent matches the columns and writes the SQL.' : 'Jobs started by a reviewer appear here.'">
        @if (s.canEdit()) { <button type="button" class="btn primary" (click)="s.startNew()"><app-icon name="plus" />New job</button> }</app-empty></div>
    } @else {
      <div class="tiles" role="group" aria-label="Filter jobs">@for (t of tiles(); track t.id) {
        <button type="button" class="tile {{ t.tone }}" [attr.aria-pressed]="filter() === t.id" (click)="filter.set(filter() === t.id ? 'all' : t.id)">
          <span class="ti"><app-icon [name]="t.icon" /></span><b>{{ t.n }}</b><span>{{ t.label }}</span></button>
      }</div>
      <section class="card clip">
        <div class="cardhead"><h2>{{ rows().length }} {{ rows().length === 1 ? 'job' : 'jobs' }}</h2>
          <div class="search"><app-icon name="search" /><input class="input" type="search" placeholder="Search tables" aria-label="Search jobs"
            [value]="query()" (input)="query.set($any($event.target).value)"></div></div>
        @if (rows().length) {
          <div class="scroll"><table>
            <thead><tr><th scope="col">Mapping</th><th scope="col">Progress</th><th scope="col">Next step</th><th scope="col">Changed</th><th scope="col"><span class="sr">Actions</span></th></tr></thead>
            <tbody>@for (j of rows(); track j.job_id) {
              <tr class="pick" [class.on]="s.job() === j.job_id" (click)="s.openJob(j.job_id)">
                <td><button type="button" class="rowbtn flow">{{ j.source_table }}@if (j.joined) { <span class="chip sq" title="Joined with {{ j.joined }} more {{ j.joined === 1 ? 'table' : 'tables' }}">+{{ j.joined }}</span> }<app-icon class="muted" name="arrow" />{{ j.target_table }}</button>
                  <span class="mono small muted" style="display: block">{{ j.job_id }}</span></td>
                <td><span class="track" role="img" [attr.aria-label]="steps(j).text" [title]="steps(j).text">@for (x of steps(j).on; track $index) { <i [class.on]="x"></i> }</span>
                  <span class="small muted num">{{ j.total - j.to_review }} of {{ j.total }} ready</span></td>
                <td>
                  @if (j.to_review) { <span class="chip c-warn"><app-icon name="warn" />Review {{ j.to_review }}</span> }
                  @else if (!j.generated) { <span class="chip c-acc"><app-icon name="transform" />Generate SQL</span> }
                  @else if (!j.checked) { <span class="chip c-acc"><app-icon name="validate" />Run checks</span> }
                  @else if (!j.deployed.length) { <span class="chip c-acc"><app-icon name="deploy" />Deploy</span> }
                  @else { <span class="chip c-ok" [title]="j.simulated ? 'Simulated: no data was loaded' : ''"><app-icon name="check" />{{ j.deployed.join(', ') }}{{ j.simulated ? ' (simulated)' : '' }}</span> }
                </td>
                <td class="small muted num" style="white-space: nowrap">{{ when(j.updated_at) }}</td>
                <td (click)="$event.stopPropagation()"><span class="row" style="justify-content: flex-end">
                  @if (removing() === j.job_id) {
                    <button type="button" class="btn danger sm" (click)="s.deleteJob(j.job_id); removing.set(null)">Delete</button>
                    <button type="button" class="btn quiet sm" (click)="removing.set(null)">Keep</button>
                  } @else if (s.canRelease()) {
                    <button type="button" class="btn quiet icon sm" title="Delete job" [attr.aria-label]="'Delete ' + j.source_table + ' to ' + j.target_table" (click)="removing.set(j.job_id)"><app-icon name="trash" /></button>
                  }</span></td></tr>
            }</tbody></table></div>
        } @else {
          <app-empty icon="search" heading="No matches"><button type="button" class="btn" (click)="filter.set('all'); query.set('')">Show all</button></app-empty>
        }
      </section>
    }
  </div>`,
})
export class JobsComponent {
  readonly s = inject(StudioStore);
  readonly filter = signal<JobFilter>('all');
  readonly query = signal('');
  /** Job waiting for a second click before it is deleted. */
  readonly removing = signal<string | null>(null);
  readonly rows = computed(() => {
    const q = this.query().trim().toLowerCase();
    return this.s.jobs().filter(j => TESTS[this.filter()](j) && `${j.source_table} ${j.target_table} ${j.job_id}`.toLowerCase().includes(q));
  });
  readonly tiles = computed<{ id: JobFilter; n: number; label: string; icon: IconName; tone: string }[]>(() => {
    const n = (f: JobFilter) => this.s.jobs().filter(TESTS[f]).length;
    return [
      { id: 'all', n: n('all'), label: 'All jobs', icon: 'jobs', tone: 'c-acc' },
      { id: 'review', n: n('review'), label: 'Need review', icon: 'warn', tone: 'c-warn' },
      { id: 'ready', n: n('ready'), label: 'Reviewed', icon: 'validate', tone: 'c-pii' },
      { id: 'deployed', n: n('deployed'), label: 'Deployed', icon: 'deploy', tone: 'c-ok' },
    ];
  });
  steps(j: JobSummary): { on: boolean[]; text: string } {
    const on = [!j.to_review, j.generated, j.checked, j.deployed.length > 0];
    return { on, text: ['Reviewed', 'SQL generated', 'Checks run', 'Deployed'].map((x, i) => `${x}: ${on[i] ? 'yes' : 'no'}`).join(', ') };
  }
  when(iso: string): string { return new Date(iso).toLocaleString([], { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' }); }
}
