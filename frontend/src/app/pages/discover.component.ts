import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { aliasOf, columnOf } from '../core/sql';
import { StudioStore } from '../core/studio.store';
import { ColumnProfile } from '../models/spec';
import { EmptyComponent } from '../shared/empty.component';
import { FileDropComponent } from '../shared/file-drop.component';
import { IconComponent } from '../shared/icon.component';
import { ProfileComponent } from '../shared/profile.component';
import { TablePickerComponent } from '../shared/table-picker.component';

const FIELDS = ['source_schema', 'source_sample', 'source_connection', 'source_table', 'target_schema', 'target_table', 'history',
  'reference', 'reference_name', 'source_system'];

/** Discover: start a job, then see the source profile. */
@Component({
  selector: 'app-discover',
  imports: [EmptyComponent, FileDropComponent, IconComponent, ProfileComponent, TablePickerComponent],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
  <div class="page">
    @if (s.busy() === 'job' || s.opening()) {
      <div class="pagehead"><h1>Discover</h1></div>
      <div class="card pad stack" role="status">
        <div class="row"><span class="spin"></span><h2>{{ s.opening() ? 'Opening…' : 'Profiling and matching…' }}</h2></div>
        @for (w of [90, 70, 80, 55, 75]; track w) { <div class="skel" [style.width.%]="w"></div> }
      </div>
    }
    @if (!s.api.live && !s.spec()) {
      <div class="pagehead"><h1>Discover</h1></div>
      <div class="card"><app-empty icon="api" heading="Server offline" text="Start the server, then reload this page." /></div>
    } @else if (!s.spec() && !s.canEdit()) {
      <div class="pagehead"><h1>Discover</h1></div>
      <div class="card"><app-empty icon="discover" heading="No job open" text="Open one to see its columns."><button type="button" class="btn primary" (click)="s.go('jobs')">Jobs</button></app-empty></div>
    } @else if (!s.spec() || s.newJob()) {
      <!-- Hidden, not removed, while the agent runs: if a file is refused, the others are still there. -->
      <div [style.display]="s.busy() === 'job' || s.opening() ? 'none' : 'contents'">
      <div class="pagehead"><h1>New job</h1>
        @if (s.spec() || s.jobs().length) { <button type="button" class="btn quiet" (click)="cancel()">Cancel</button> }
      </div>
      <form class="stack" style="gap: var(--s4)" (submit)="submit($event)">
        <div class="pair">
          <section class="card pad stack">
            <div class="row wrap"><span class="ti c-acc"><app-icon name="database" /></span><h2 class="grow">Source</h2>
              <div class="seg" role="group" aria-label="Source type">
                <button type="button" [attr.aria-pressed]="mode() === 'files'" (click)="mode.set('files')">Files</button>
                <button type="button" [attr.aria-pressed]="mode() === 'db'" (click)="mode.set('db')">Database</button>
              </div></div>
            @if (mode() === 'files') {
              <app-file-drop name="source_schema" label="Source schema" accept=".sql,.csv" hint="One or more tables, in one file or several" required multiple />
              <app-file-drop name="source_sample" label="Sample rows" accept=".csv" hint="One file per table. Lets the agent profile real values and test the joins" multiple />
              <label class="field">Main table <input class="input" name="source_table" autocomplete="off" placeholder="Optional: the agent can choose" title="With several source tables: the one whose rows become the target rows"></label>
            } @else if (!s.conns().length) {
              <div class="banner c-acc"><app-icon name="info" /><span>{{ s.connProblem() || 'No database is connected yet. Use files, or see Databricks in the README.' }}</span></div>
            } @else {
              <input type="hidden" name="source_connection" [value]="s.conns()[0]">
              <app-table-picker name="source_tables" [label]="s.conns()[0] + ' tables'" side="source" multiple [(picked)]="sources" />
              @if (sources().length > 1) {
                <label class="field">Main table <select class="input" name="source_table" title="The one whose rows become the target rows"><option value="">The agent can choose</option>
                  @for (t of sources(); track t) { <option>{{ t }}</option> }</select></label>
              }
            }
          </section>
          <span class="joint"><app-icon name="arrow" /></span>
          <section class="card pad stack">
            <div class="row"><span class="ti c-acc"><app-icon name="columns" /></span><h2 class="grow">Target</h2>
              @if (s.connTargets()) {
                <div class="seg" role="group" aria-label="Target type">
                  <button type="button" [attr.aria-pressed]="targetMode() === 'files'" (click)="targetMode.set('files')">Files</button>
                  <button type="button" [attr.aria-pressed]="targetMode() === 'db'" (click)="targetMode.set('db')">Database</button>
                </div>
              }</div>
            @if (targetMode() === 'db') { <app-table-picker name="target_table" label="Target table" side="target" [(picked)]="target" /> }
            @else { <app-file-drop name="target_schema" label="Target schema" accept=".sql,.csv" required /> }
          </section>
        </div>
        <section class="card pad stack">
          <div class="row"><span class="ti c-mute"><app-icon name="library" /></span><h2>Extra context <small class="muted">optional</small></h2></div>
          <div class="two wideset">
            <app-file-drop name="history" label="Past mappings" accept=".csv,.json" hint="Earlier mappings the agent can use as evidence" />
            <app-file-drop name="reference" label="Lookup file" accept=".csv" hint="Two columns: code and value" />
            <label class="field">Lookup table <input class="input" name="reference_name" placeholder="REF.REF_CUSTOMER_TYPE"></label>
            <label class="field" title="Short code for the source, such as CRM">System code <input class="input" name="source_system" placeholder="CRM"></label>
          </div>
        </section>
        <div><button class="btn primary" [disabled]="!complete()"><app-icon name="play" />Run agent</button></div>
      </form>
      </div>
    } @else {
      @let spec = s.spec()!;
      <div class="pagehead"><h1>Discover</h1>
        @if (s.canEdit()) { <button type="button" class="btn quiet" (click)="s.startNew()"><app-icon name="plus" />New job</button> }
        <button type="button" class="btn primary" (click)="s.go('map')">Review<app-icon name="arrow" /></button>
      </div>
      <div class="tiles">
        <div class="tile"><span class="ti"><app-icon name="rule" /></span><b>{{ spec.rows_profiled.toLocaleString() }}</b><span>Rows profiled</span></div>
        @if (s.joins().length) { <button type="button" class="tile" title="See how they are joined" (click)="s.openJoinsView()"><span class="ti"><app-icon name="join" /></span><b>{{ s.tables().length }}</b><span>Source tables</span></button> }
        <button type="button" class="tile" [attr.aria-pressed]="side() === 'source' && !onlySensitive()" (click)="show('source')"><span class="ti"><app-icon name="database" /></span><b>{{ profile().length }}</b><span>Source columns</span></button>
        <button type="button" class="tile" [attr.aria-pressed]="side() === 'target'" (click)="show('target')"><span class="ti"><app-icon name="columns" /></span><b>{{ spec.target_columns.length }}</b><span>Target columns</span></button>
        <button type="button" class="tile c-pii" [attr.aria-pressed]="onlySensitive()" title="Show only sensitive columns" (click)="show('source', !onlySensitive())"><span class="ti"><app-icon name="shield" /></span><b>{{ sensitive() }}</b><span>Sensitive</span></button>
      </div>
      <section class="card clip">
        <div class="cardhead"><h2>Columns</h2>
          <div class="seg" role="group" aria-label="Table">
            <button type="button" [attr.aria-pressed]="side() === 'source'" (click)="show('source')">Source</button>
            <button type="button" [attr.aria-pressed]="side() === 'target'" (click)="show('target')">Target</button>
          </div></div>
        <div class="scroll">
          @if (side() === 'source') {
            <table>
              <thead><tr><th scope="col">Column</th><th scope="col">Type</th><th scope="col" title="Share of empty values">Empty</th>
                <th scope="col" title="Share of distinct values">Distinct</th><th scope="col">Pattern</th><th scope="col">Class</th><th scope="col">Used</th></tr></thead>
              <tbody>@for (c of visible(); track c.name) {
                @if (c.first; as t) { <tr class="tablerow"><th colspan="7" scope="colgroup"><span class="row"><app-icon name="database" /><b class="mono">{{ t.name }}</b>
                  @if (t.alias === 'src') { <span class="chip c-acc">Main table</span> }<span class="muted num">{{ t.rows ? t.rows.toLocaleString() + ' sample rows' : 'No sample rows' }}</span></span></th></tr> }
                <tr class="pick" [class.on]="opened() === c.name" (click)="toggle(c.name)">
                  <td><button type="button" class="rowbtn row" [attr.aria-expanded]="opened() === c.name"><app-icon class="chev" name="chevron" />{{ column(c.name) }}</button></td><td class="mono muted">{{ c.p.data_type }}</td>
                  <td class="num">@if (c.p.rows_profiled) { {{ c.p.null_pct }}% } @else { <span class="muted" title="No sample rows">—</span> }</td>
                  <td>@if (c.p.rows_profiled) { <span class="conf c-acc"><span class="bar"><i [style.width.%]="c.p.distinct_pct"></i></span><b style="width: 36px">{{ c.p.distinct_pct }}</b></span> } @else { <span class="muted" title="No sample rows">—</span> }</td>
                  <td>@if (c.p.patterns.length) { <span class="chip sq" [title]="patterns(c.p)">{{ c.p.patterns[0].pattern }}</span> }</td>
                  <td>@if (c.p.pii_class; as k) { <span class="chip c-pii"><app-icon name="shield" />{{ k }}</span> }</td>
                  <td>@if (c.used) { <span class="flag c-ok" title="Used"><app-icon name="check" /><span class="sr">Used</span></span> }
                    @else { <span class="muted" title="Not used"><app-icon name="unused" /><span class="sr">Not used</span></span> }</td></tr>
                @if (opened() === c.name) {
                  <tr class="sub"><td colspan="7"><app-profile [p]="c.p" />
                    <div class="row wrap">@for (t of c.targets; track t) {
                      <button type="button" class="chip c-acc" title="Open mapping" (click)="s.openMapping(t)"><app-icon name="arrow" />{{ t }}</button>
                    } @empty { <span class="small muted">Not mapped to any target column</span> }</div></td></tr>
                }
              }</tbody>
            </table>
          } @else {
            <table>
              <thead><tr><th scope="col">Column</th><th scope="col">Type</th><th scope="col">Description</th><th scope="col">Required</th></tr></thead>
              <tbody>@for (c of spec.target_columns; track c.name) {
                <tr class="pick" title="Open mapping" (click)="s.openMapping(c.name)"><td><button type="button" class="rowbtn">{{ c.name }}</button></td><td class="mono muted">{{ c.data_type }}</td><td>{{ c.description }}</td>
                  <td>@if (c.identity) { <span class="chip sq"><app-icon name="key" />Identity</span> } @else if (!c.nullable) { <span class="chip sq c-acc">Required</span> }</td></tr>
              }</tbody>
            </table>
          }
        </div>
      </section>
    }
  </div>`,
})
export class DiscoverComponent {
  readonly s = inject(StudioStore);
  cancel(): void { if (this.s.spec()) this.s.newJob.set(false); else this.s.go('jobs'); }
  readonly mode = signal<'files' | 'db'>('files');
  readonly targetMode = signal<'files' | 'db'>('files');
  readonly sources = signal<string[]>([]);
  readonly target = signal<string[]>([]);
  /** File fields check themselves. */
  readonly complete = computed(() => (this.mode() === 'files' || (this.s.conns().length > 0 && this.sources().length > 0))
    && (this.targetMode() === 'files' || this.target().length > 0));
  readonly side = signal<'source' | 'target'>('source');
  readonly profile = computed(() => {
    const unused = new Set(this.s.unused());
    return Object.entries(this.s.spec()?.source_profile ?? {}).map(([name, p]) => ({ name, p, used: !unused.has(name),
      targets: this.s.mappings().filter(m => m.source_columns.includes(name)).map(m => m.target_column) }));
  });
  readonly onlySensitive = signal(false);
  readonly opened = signal<string | null>(null);
  readonly column = columnOf;
  /** Columns to list. The first one of each table carries the table, when there are several. */
  readonly visible = computed(() => {
    const tables = new Map(this.s.tables().map(t => [t.alias, t])), seen = new Set<string>();
    return this.profile().filter(c => !this.onlySensitive() || c.p.pii_class).map(c => {
      const alias = aliasOf(c.name), first = tables.size > 1 && !seen.has(alias) ? tables.get(alias) : undefined;
      seen.add(alias);
      return { ...c, first };
    });
  });
  show(side: 'source' | 'target', sensitive = false): void { this.side.set(side); this.onlySensitive.set(sensitive); this.opened.set(null); }
  toggle(name: string): void { this.opened.set(this.opened() === name ? null : name); }
  readonly sensitive = computed(() => this.profile().filter(c => c.p.pii_class).length);
  patterns(p: ColumnProfile): string { return p.patterns.map(x => `${x.pattern} ${x.pct}%`).join(', '); }

  submit(e: Event): void {
    e.preventDefault();
    const form = new FormData(e.target as HTMLFormElement);
    for (const f of FIELDS) {   // leave out fields the user did not fill in
      const v = form.get(f);
      if (v instanceof File ? !v.name : !v?.trim()) form.delete(f);
    }
    this.s.startJob(form);
  }
}
