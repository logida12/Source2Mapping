import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { StudioStore } from '../core/studio.store';
import { ColumnProfile } from '../models/spec';
import { EmptyComponent } from '../shared/empty.component';
import { IconComponent } from '../shared/icon.component';

const FIELDS = ['source_schema', 'source_sample', 'source_connection', 'source_table', 'target_schema', 'history',
  'reference', 'reference_name', 'source_system'];

/** Discover: start a job, then see the source profile. */
@Component({
  selector: 'app-discover',
  imports: [EmptyComponent, IconComponent],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
  <div class="page">
    @if (s.busy() === 'job') {
      <div class="pagehead"><h1>Discover</h1></div>
      <div class="card pad stack" role="status">
        <div class="row"><span class="spin"></span><h2>Profiling and matching…</h2></div>
        @for (w of [90, 70, 80, 55, 75]; track w) { <div class="skel" [style.width.%]="w"></div> }
      </div>
    } @else if (!s.api.live && !s.spec()) {
      <div class="pagehead"><h1>Discover</h1></div>
      <div class="card"><app-empty icon="api" heading="Server offline" text="Start the server, then reload this page." /></div>
    } @else if (!s.spec() || s.newJob()) {
      <div class="pagehead"><h1>New job</h1>
        @if (s.spec()) { <button type="button" class="btn quiet" (click)="s.newJob.set(false)">Cancel</button> }
      </div>
      <form class="card pad stack" style="gap: var(--s4); max-width: 800px" (submit)="submit($event)">
        <div class="row wrap"><h2 class="grow row"><app-icon name="database" />Source</h2>
          <div class="seg" role="group" aria-label="Source type">
            <button type="button" [attr.aria-pressed]="mode() === 'files'" (click)="mode.set('files')">Files</button>
            <button type="button" [attr.aria-pressed]="mode() === 'db'" (click)="mode.set('db')">Database</button>
          </div></div>
        @if (mode() === 'files') {
          <div class="two">
            <label class="field">Schema <input class="input" type="file" name="source_schema" accept=".sql,.csv" required></label>
            <label class="field" title="Recommended: lets the agent profile real values">Sample rows <input class="input" type="file" name="source_sample" accept=".csv"></label>
          </div>
        } @else {
          <div class="two">
            <label class="field">Connection <select class="input" name="source_connection" required>
              @for (c of s.conns(); track c) { <option>{{ c }}</option> }</select></label>
            <label class="field">Table <input class="input" name="source_table" placeholder="CUSTOMER_MASTER" required></label>
          </div>
        }
        <h2 class="row"><app-icon name="columns" />Target</h2>
        <div class="two"><label class="field">Schema <input class="input" type="file" name="target_schema" accept=".sql,.csv" required></label></div>
        <details>
          <summary>Options<app-icon class="chev" name="chevron" /></summary>
          <div class="more two">
            <label class="field" title="Earlier mappings the agent can use as evidence">Past mappings <input class="input" type="file" name="history" accept=".csv,.json"></label>
            <label class="field" title="Short code for the source, such as CRM">System code <input class="input" name="source_system" placeholder="CRM"></label>
            <label class="field" title="Two columns: code and value">Lookup file <input class="input" type="file" name="reference" accept=".csv"></label>
            <label class="field">Lookup table <input class="input" name="reference_name" placeholder="REF.REF_CUSTOMER_TYPE"></label>
          </div>
        </details>
        <div><button class="btn primary"><app-icon name="play" />Run agent</button></div>
      </form>
    } @else {
      @let spec = s.spec()!;
      <div class="pagehead"><h1>Discover</h1>
        <button type="button" class="btn quiet" (click)="s.newJob.set(true)"><app-icon name="plus" />New job</button>
        <button type="button" class="btn primary" (click)="s.go('map')">Review<app-icon name="arrow" /></button>
      </div>
      <div class="card pad row wrap" style="gap: var(--s3)">
        <span class="chip c-acc"><app-icon name="database" />Source</span><code>{{ spec.source_table }}</code>
        <app-icon class="muted" name="arrow" />
        <span class="chip c-acc"><app-icon name="columns" />Target</span><code>{{ spec.target_table }}</code>
      </div>
      <div class="tiles">
        <div class="tile"><span class="ti"><app-icon name="rule" /></span><b>{{ spec.rows_profiled.toLocaleString() }}</b><span>Rows profiled</span></div>
        <div class="tile"><span class="ti"><app-icon name="database" /></span><b>{{ profile().length }}</b><span>Source columns</span></div>
        <div class="tile"><span class="ti"><app-icon name="columns" /></span><b>{{ spec.target_columns.length }}</b><span>Target columns</span></div>
        <div class="tile c-pii"><span class="ti"><app-icon name="shield" /></span><b>{{ sensitive() }}</b><span>Sensitive</span></div>
      </div>
      <section class="card clip">
        <div class="cardhead"><h2>Columns</h2>
          <div class="seg" role="group" aria-label="Table">
            <button type="button" [attr.aria-pressed]="side() === 'source'" (click)="side.set('source')">Source</button>
            <button type="button" [attr.aria-pressed]="side() === 'target'" (click)="side.set('target')">Target</button>
          </div></div>
        <div class="scroll">
          @if (side() === 'source') {
            <table>
              <thead><tr><th scope="col">Column</th><th scope="col">Type</th><th scope="col" title="Share of empty values">Empty</th>
                <th scope="col" title="Share of distinct values">Distinct</th><th scope="col">Pattern</th><th scope="col">Class</th><th scope="col">Used</th></tr></thead>
              <tbody>@for (c of profile(); track c.name) {
                <tr><td class="mono">{{ c.name }}</td><td class="mono muted">{{ c.p.data_type }}</td>
                  <td class="num">{{ c.p.null_pct }}%</td>
                  <td><span class="conf c-acc"><span class="bar"><i [style.width.%]="c.p.distinct_pct"></i></span><b style="width: 36px">{{ c.p.distinct_pct }}</b></span></td>
                  <td>@if (c.p.patterns.length) { <span class="chip sq" [title]="patterns(c.p)">{{ c.p.patterns[0].pattern }}</span> }</td>
                  <td>@if (c.p.pii_class; as k) { <span class="chip c-pii"><app-icon name="shield" />{{ k }}</span> }</td>
                  <td>@if (c.used) { <span class="flag c-ok" title="Used"><app-icon name="check" /><span class="sr">Used</span></span> }
                    @else { <span class="muted" title="Not used"><app-icon name="unused" /><span class="sr">Not used</span></span> }</td></tr>
              }</tbody>
            </table>
          } @else {
            <table>
              <thead><tr><th scope="col">Column</th><th scope="col">Type</th><th scope="col">Description</th><th scope="col">Required</th></tr></thead>
              <tbody>@for (c of spec.target_columns; track c.name) {
                <tr><td class="mono">{{ c.name }}</td><td class="mono muted">{{ c.data_type }}</td><td>{{ c.description }}</td>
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
  readonly mode = signal<'files' | 'db'>('files');
  readonly side = signal<'source' | 'target'>('source');
  readonly profile = computed(() => {
    const spec = this.s.spec();
    return Object.entries(spec?.source_profile ?? {}).map(([name, p]) => ({ name, p, used: !spec!.unused_source_columns.includes(name) }));
  });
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
