import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { ApiService } from '../core/api.service';
import { StudioStore } from '../core/studio.store';
import { initials } from '../shared/account-menu.component';
import { EmptyComponent } from '../shared/empty.component';
import { IconComponent, IconName } from '../shared/icon.component';

interface Entry {
  id: number; at: string; username: string; name: string; action: string; job_id: string | null; mapping: string | null; target: string | null; detail: string;
}
const ACTIONS: Record<string, { label: string; icon: IconName; tone: string }> = {
  'job.started': { label: 'Started job', icon: 'play', tone: 'c-acc' },
  'mapping.approved': { label: 'Approved', icon: 'check', tone: 'c-ok' },
  'mapping.edited': { label: 'Edited and approved', icon: 'edit', tone: 'c-ok' },
  'mapping.rejected': { label: 'Rejected', icon: 'close', tone: 'c-bad' },
  'mapping.reopened': { label: 'Reopened', icon: 'undo', tone: 'c-warn' },
  'join.approved': { label: 'Approved join', icon: 'join', tone: 'c-ok' },
  'join.edited': { label: 'Changed join', icon: 'join', tone: 'c-ok' },
  'join.rejected': { label: 'Rejected join', icon: 'join', tone: 'c-bad' },
  'join.reopened': { label: 'Reopened join', icon: 'join', tone: 'c-warn' },
  'sql.generated': { label: 'Generated SQL', icon: 'transform', tone: 'c-acc' },
  'samples.added': { label: 'Added sample files', icon: 'upload', tone: 'c-mute' },
  'checks.run': { label: 'Ran checks', icon: 'validate', tone: 'c-acc' },
  'job.deploy_failed': { label: 'Deployment failed', icon: 'deploy', tone: 'c-bad' },
  'job.deployed': { label: 'Deployed', icon: 'deploy', tone: 'c-pii' },
  'job.deleted': { label: 'Deleted job', icon: 'trash', tone: 'c-bad' },
  'library.saved': { label: 'Saved to library', icon: 'library', tone: 'c-mute' },
  'user.signed_in': { label: 'Signed in', icon: 'key', tone: 'c-mute' },
  'user.added': { label: 'Added user', icon: 'plus', tone: 'c-acc' },
  'user.changed': { label: 'Changed user', icon: 'edit', tone: 'c-warn' },
  'user.password': { label: 'Password changed', icon: 'key', tone: 'c-warn' },
};
const PAGE = 200;

/** History: who did what and when. Entries cannot be changed or deleted in the app. */
@Component({
  selector: 'app-history',
  imports: [EmptyComponent, IconComponent],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
  <div class="page">
    <div class="pagehead"><h1>History</h1>
      @if (rows().length) { <button type="button" class="btn quiet" title="Download the entries shown as CSV" (click)="export()"><app-icon name="download" />Export</button> }</div>
    <section class="card clip">
      <div class="cardhead">
        @if (s.job()) {
          <div class="seg" role="group" aria-label="Which history">
            <button type="button" [attr.aria-pressed]="!all()" (click)="show(false)">This job</button>
            <button type="button" [attr.aria-pressed]="all()" (click)="show(true)">All jobs</button></div>
        }
        <span class="grow"></span>
        <select class="input slim" aria-label="Person" (change)="person.set($any($event.target).value)"><option value="">Everyone</option>
          @for (p of people(); track p) { <option [value]="p" [selected]="p === person()">{{ p }}</option> }</select>
        <div class="search"><app-icon name="search" /><input class="input" type="search" placeholder="Search" aria-label="Search history" [value]="query()" (input)="query.set($any($event.target).value)"></div>
      </div>
      @if (rows().length) {
        <div class="scroll"><table>
          <thead><tr><th scope="col">When</th><th scope="col">Who</th><th scope="col">What</th><th scope="col">On</th><th scope="col">Detail</th></tr></thead>
          <tbody>@for (e of rows(); track e.id) {
            <tr><td class="small muted num" style="white-space: nowrap" [title]="e.at">{{ when(e.at) }}</td>
              <td><span class="who"><span class="avatar sm" aria-hidden="true">{{ short(e.name) }}</span><span style="white-space: nowrap" [title]="e.username">{{ e.name }}</span></span></td>
              <td><span class="chip {{ look(e).tone }}"><app-icon [name]="look(e).icon" />{{ look(e).label }}</span></td>
              <td><span class="mono">{{ e.target }}</span>@if (e.mapping && (all() || !e.target)) { <span class="small muted" style="display: block">{{ e.mapping }}</span> }</td>
              <td class="sql wide" [class.mono]="['mapping.approved', 'mapping.edited', 'join.approved', 'join.edited'].includes(e.action)">{{ e.detail }}</td></tr>
          }</tbody></table></div>
        @if (more()) { <div class="cardbody" style="padding-top: var(--s3)"><button type="button" class="btn" [disabled]="busy()" (click)="load(true)">Show older</button></div> }
      } @else if (busy()) {
        <div class="card pad stack" role="status" aria-label="Loading">@for (w of [80, 60, 70]; track w) { <div class="skel" [style.width.%]="w"></div> }</div>
      } @else { <app-empty icon="clock" [heading]="entries().length ? 'No matches' : 'Nothing yet'" [text]="entries().length ? '' : 'Decisions made from now on appear here.'" /> }
    </section>
  </div>`,
})
export class HistoryComponent {
  readonly s = inject(StudioStore);
  private readonly api = inject(ApiService);
  readonly short = initials;
  readonly all = signal(!this.s.job());
  readonly entries = signal<Entry[]>([]);
  readonly more = signal(false);
  readonly busy = signal(false);
  readonly person = signal('');
  readonly query = signal('');
  readonly people = computed(() => [...new Set(this.entries().map(e => e.name))].sort());
  readonly rows = computed(() => {
    const q = this.query().trim().toLowerCase(), p = this.person();
    return this.entries().filter(e => (!p || e.name === p)
      && `${this.look(e).label} ${e.name} ${e.target ?? ''} ${e.mapping ?? ''} ${e.job_id ?? ''} ${e.detail}`.toLowerCase().includes(q));
  });

  constructor() { this.load(); }
  look(e: Entry) { return ACTIONS[e.action] ?? { label: e.action, icon: 'info' as IconName, tone: 'c-mute' }; }
  when(iso: string): string { return new Date(iso).toLocaleString([], { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit', second: '2-digit' }); }
  show(all: boolean): void { this.all.set(all); this.person.set(''); this.load(); }

  async load(older = false): Promise<void> {
    if (this.busy()) return;
    this.busy.set(true);
    const q = new URLSearchParams({ limit: String(PAGE) });
    if (!this.all()) q.set('job_id', this.s.job()!);
    if (older) q.set('before', String(this.entries().at(-1)!.id));
    try {
      await this.s.settled();   // include a decision made a moment ago
      const got = await this.api.get<Entry[]>(`/history?${q}`);
      this.entries.set(older ? [...this.entries(), ...got] : got);
      this.more.set(got.length === PAGE);
    } catch (e) { this.s.notify((e as Error).message); } finally { this.busy.set(false); }
  }
  export(): void {
    // A leading = + - @ would run as a formula in Excel.
    const cell = (v: string | null) => `"${(v ?? '').replace(/^(?=[=+\-@\t])/, "'").replace(/"/g, '""')}"`;
    const lines = this.rows().map(e => [e.at, e.name, e.username, this.look(e).label, e.job_id, e.mapping, e.target, e.detail].map(cell).join(','));
    this.s.download('history.csv', ['Time (UTC),Name,Username,Action,Job,Mapping,Item,Detail', ...lines].join('\n'), 'text/csv');
  }
}
