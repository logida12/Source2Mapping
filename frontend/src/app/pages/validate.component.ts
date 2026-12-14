import { ChangeDetectionStrategy, Component, computed, inject, linkedSignal } from '@angular/core';
import { Res, StudioStore } from '../core/studio.store';
import { EmptyComponent } from '../shared/empty.component';
import { FileDropComponent } from '../shared/file-drop.component';
import { IconComponent, IconName } from '../shared/icon.component';
import { PreviewTableComponent } from '../shared/preview-table.component';
import { ResultComponent } from '../shared/result.component';

/** Validate: check results. */
@Component({
  selector: 'app-validate',
  imports: [EmptyComponent, FileDropComponent, IconComponent, PreviewTableComponent, ResultComponent],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
  <div class="page">
    <div class="pagehead"><h1>Validate
        @if (s.checks() && !s.testLoad()?.tested) { <span class="chip c-warn" title="The mapping and SQL were checked, but no rows were loaded"><app-icon name="info" />Load not tested</span> }</h1>
      @if (s.checks()) {
        @if (s.canEdit()) { <button type="button" class="btn quiet" [disabled]="!!s.busy()" (click)="s.runChecks()"><app-icon name="refresh" />Rerun</button> }
        @if (s.failed()) { <button type="button" class="btn primary" (click)="s.go('map')">Fix mapping</button> }
        @else { <button type="button" class="btn primary" (click)="s.go('deploy')">Deploy<app-icon name="arrow" /></button> }
      }
    </div>
    @if (s.busy() === 'checks') {
      <div class="card pad stack" role="status"><div class="row"><span class="spin"></span><h2>Running checks…</h2></div>
        @for (w of [80, 65, 75]; track w) { <div class="skel" [style.width.%]="w"></div> }</div>
    } @else if (s.checks()) {
      @if (s.testLoad(); as l) {
        @if (l.tested) {
          <section class="card pad loadbox" aria-label="Test load">
            <span class="ti {{ l.rows_rejected ? 'c-bad' : 'c-ok' }}"><app-icon name="database" /></span>
            <div class="grow"><h2>{{ l.rows_loaded.toLocaleString() }} of {{ l.rows_read.toLocaleString() }} sample rows loaded</h2>
              <p class="small muted">Into a test copy of <code>{{ s.spec()!.target_table }}</code> in {{ l.duration_s }} s</p></div>
            <span class="mix" aria-hidden="true">@if (l.rows_loaded) { <i class="c-ok" [style.flex-grow]="l.rows_loaded"></i> }@if (l.rows_rejected) { <i class="c-bad" [style.flex-grow]="l.rows_rejected"></i> }</span>
            @if (l.rows_filtered) { <span class="chip" title="Left out by a join that only keeps rows with a match">{{ l.rows_filtered.toLocaleString() }} left out</span> }
            @if (l.rows_rejected) { <span class="chip c-bad">{{ l.rows_rejected.toLocaleString() }} failed</span> }
          </section>
        } @else if (l.needs.length && s.canEdit()) {
          <form class="card pad stack" (submit)="add($event)">
            <div class="row"><span class="ti c-warn"><app-icon name="database" /></span><div><h2>Add files to test the load</h2>
              <p class="small muted">{{ l.reason || 'Uploaded rows are only kept until the app restarts.' }}</p></div></div>
            <div class="two wideset">
              @if (l.needs.includes('source_sample')) { <app-file-drop name="source_sample" label="Sample rows" accept=".csv" [multiple]="s.joins().length > 0" required /> }
              @if (l.needs.includes('reference')) { <app-file-drop name="reference" label="Lookup file" accept=".csv" required /> }
            </div>
            <div><button class="btn tonal"><app-icon name="play" />Test load</button></div>
          </form>
        }
      }
      <div class="tiles">@for (t of tiles(); track t.label) {
        <button type="button" class="tile {{ t.tone }}" [disabled]="!t.n" [attr.aria-pressed]="only() === t.res" (click)="only.set(only() === t.res ? null : t.res)">
          <span class="ti"><app-icon [name]="t.icon" /></span><b>{{ t.n }}</b><span>{{ t.label }}</span></button>
      }</div>
      <section class="card clip"><div class="scroll"><table>
        <thead><tr><th scope="col">Check</th><th scope="col">Area</th><th scope="col">Result</th><th scope="col">Detail</th></tr></thead>
        <tbody>@for (c of rows(); track c.name) {
          <tr><td style="font-weight: 500">{{ c.name }}</td><td class="muted">{{ c.scope }}</td><td><app-result [res]="c.res" /></td><td class="small wide">{{ c.detail }}
            @if (c.links.length) { <div class="row wrap links-to">@for (t of c.links; track t) {
              <button type="button" class="chip" title="Open mapping" (click)="s.openMapping(t)">{{ t }}<app-icon name="arrow" /></button> }</div> }</td></tr>
        }</tbody></table></div></section>
      @if (s.loaded(); as p) {
        <section class="card clip"><div class="cardhead"><h2>Loaded rows</h2><span class="small muted">First {{ p.rows.length }}, not saved</span></div><app-preview-table [data]="p" /></section>
      }
    } @else if (s.sql()) {
      <div class="card"><app-empty icon="validate" heading="Ready to check" text="Check the mapping and load the sample rows into a test table.">
        @if (s.canEdit()) { <button type="button" class="btn primary" (click)="s.runChecks()">Run checks</button> }</app-empty></div>
    } @else {
      <div class="card"><app-empty icon="validate" heading="No SQL yet" text="Generate the SQL first.">
        <button type="button" class="btn primary" (click)="s.go('transform')">Transform</button></app-empty></div>
    }
  </div>`,
})
export class ValidateComponent {
  readonly s = inject(StudioStore);
  add(e: Event): void { e.preventDefault(); this.s.addSamples(new FormData(e.target as HTMLFormElement)); }
  /** Result to show; resets when the checks run again. */
  readonly only = linkedSignal<unknown, Res | null>({ source: () => this.s.checks(), computation: () => null });
  /** Checks, with the mappings each warning or failure is about. */
  readonly rows = computed(() => (this.s.checks() ?? []).filter(c => !this.only() || c.res === this.only()).map(c => ({ ...c,
    links: c.res === 'Warning' || c.res === 'Fail' ? this.s.mappings().map(m => m.target_column).filter(t => new RegExp(`\\b${t}\\b`).test(c.detail)) : [] })));
  readonly tiles = computed<{ n: number; res: Res; label: string; tone: string; icon: IconName }[]>(() => {
    const n = (r: Res) => (this.s.checks() ?? []).filter(c => c.res === r).length;
    return [
      { n: n('Pass'), res: 'Pass', label: 'Passed', tone: 'c-ok', icon: 'check' },
      { n: n('Warning'), res: 'Warning', label: 'Warnings', tone: 'c-warn', icon: 'warn' },
      { n: n('Fail'), res: 'Fail', label: 'Failed', tone: 'c-bad', icon: 'gap' },
      { n: n('Skipped'), res: 'Skipped', label: 'Skipped', tone: 'c-mute', icon: 'skip' },
    ];
  });
}
