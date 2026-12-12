import { ChangeDetectionStrategy, Component, computed, inject } from '@angular/core';
import { Res, StudioStore } from '../core/studio.store';
import { EmptyComponent } from '../shared/empty.component';
import { IconComponent, IconName } from '../shared/icon.component';
import { ResultComponent } from '../shared/result.component';

/** Validate: check results. */
@Component({
  selector: 'app-validate',
  imports: [EmptyComponent, IconComponent, ResultComponent],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
  <div class="page">
    <div class="pagehead"><h1>Validate
        @if (s.checks() && s.simulatedLoad()) { <span class="chip c-warn" title="No data was read or written. The mapping and SQL checks are real."><app-icon name="info" />Simulated load</span> }</h1>
      @if (s.checks()) {
        <button type="button" class="btn quiet" [disabled]="!!s.busy()" (click)="s.runChecks()"><app-icon name="refresh" />Rerun</button>
        @if (s.failed()) { <button type="button" class="btn primary" (click)="s.go('map')">Fix mapping</button> }
        @else { <button type="button" class="btn primary" (click)="s.go('deploy')">Deploy<app-icon name="arrow" /></button> }
      }
    </div>
    @if (s.busy() === 'checks') {
      <div class="card pad stack" role="status"><div class="row"><span class="spin"></span><h2>Running checks…</h2></div>
        @for (w of [80, 65, 75]; track w) { <div class="skel" [style.width.%]="w"></div> }</div>
    } @else if (s.checks()) {
      <div class="tiles">@for (t of tiles(); track t.label) {
        <div class="tile {{ t.tone }}"><span class="ti"><app-icon [name]="t.icon" /></span><b>{{ t.n }}</b><span>{{ t.label }}</span></div>
      }</div>
      <section class="card clip"><div class="scroll"><table>
        <thead><tr><th scope="col">Check</th><th scope="col">Area</th><th scope="col">Result</th><th scope="col">Detail</th></tr></thead>
        <tbody>@for (c of s.checks(); track c.name) {
          <tr><td style="font-weight: 500">{{ c.name }}</td><td class="muted">{{ c.scope }}</td><td><app-result [res]="c.res" /></td><td class="small wide">{{ c.detail }}</td></tr>
        }</tbody></table></div></section>
    } @else if (s.sql()) {
      <div class="card"><app-empty icon="validate" heading="Ready to check" text="Test the mapping and the SQL.">
        <button type="button" class="btn primary" (click)="s.runChecks()">Run checks</button></app-empty></div>
    } @else {
      <div class="card"><app-empty icon="validate" heading="No SQL yet" text="Generate the SQL first.">
        <button type="button" class="btn primary" (click)="s.go('transform')">Transform</button></app-empty></div>
    }
  </div>`,
})
export class ValidateComponent {
  readonly s = inject(StudioStore);
  readonly tiles = computed<{ n: number; label: string; tone: string; icon: IconName }[]>(() => {
    const n = (r: Res) => (this.s.checks() ?? []).filter(c => c.res === r).length;
    return [
      { n: n('Pass'), label: 'Passed', tone: 'c-ok', icon: 'check' },
      { n: n('Warning'), label: 'Warnings', tone: 'c-warn', icon: 'warn' },
      { n: n('Fail'), label: 'Failed', tone: 'c-bad', icon: 'gap' },
      { n: n('Skipped'), label: 'Skipped', tone: 'c-mute', icon: 'skip' },
    ];
  });
}
