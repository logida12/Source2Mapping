import { ChangeDetectionStrategy, Component, computed, inject, linkedSignal, signal } from '@angular/core';
import { ENVS, Env, StudioStore } from '../core/studio.store';
import { EmptyComponent } from '../shared/empty.component';
import { IconComponent } from '../shared/icon.component';
import { PreviewTableComponent } from '../shared/preview-table.component';
import { ResultComponent } from '../shared/result.component';

/** Deploy: DEV, then TEST, then PROD with an approver. */
@Component({
  selector: 'app-deploy',
  imports: [EmptyComponent, IconComponent, PreviewTableComponent, ResultComponent],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
  <div class="page">
    <div class="pagehead"><h1>Deploy</h1>
      @if (ready()) {
        @if (needsApprover()) { <input class="input" style="width: 200px" placeholder="Approver" aria-label="Approver" [value]="approver()" (input)="approver.set($any($event.target).value)"> }
        <button type="button" class="btn primary" [disabled]="!!s.busy() || !!blocked(s.env()) || (needsApprover() && !approver().trim())"
          [title]="blocked(s.env())" (click)="s.deploy(needsApprover() ? approver().trim() : '')">
          @if (s.busy() === 'deploy') { <span class="spin"></span> } @else { <app-icon name="deploy" /> }Deploy {{ s.env() }}</button>
      }
    </div>
    @if (!ready()) {
      <div class="card"><app-empty icon="deploy" [heading]="s.failed() ? 'Checks failed' : 'Not ready yet'" [text]="s.failed() ? 'Fix the failed checks first.' : 'Run the checks first.'">
        <button type="button" class="btn primary" (click)="s.go('validate')">Validate</button></app-empty></div>
    } @else {
      <div class="envs" role="group" aria-label="Environment">
        @for (e of envs; track e) {
          @if (!$first) { <app-icon class="link" [class.on]="!blocked(e)" name="arrow" /> }
          <button type="button" class="card env" [attr.aria-pressed]="s.env() === e" (click)="s.env.set(e)">
            <span class="grow"><b>{{ e }}</b><span class="small muted">{{ label(e) }}</span></span>
            @if (s.deployed().has(e)) { <span class="flag c-ok"><app-icon name="check" /></span> }</button>
        }
      </div>
      <section class="card clip"><div class="cardhead"><h2>Runs</h2></div>
        @if (s.runs().length) {
          <div class="scroll"><table>
            <thead><tr><th scope="col">Run</th><th scope="col">Env</th><th scope="col">Started</th><th scope="col">Rows</th><th scope="col">Result</th></tr></thead>
            <tbody>@for (r of s.runs(); track r.run_id) {
              <tr class="pick" [class.on]="opened() === r.run_id" (click)="opened.set(opened() === r.run_id ? null : r.run_id)">
                <td><button type="button" class="rowbtn row" [attr.aria-expanded]="opened() === r.run_id"><app-icon class="chev" name="chevron" />{{ r.run_id }}</button></td><td>{{ r.env }}</td><td class="num">{{ time(r.started_at) }}</td><td class="num">{{ r.rows_written.toLocaleString() }}</td>
                <td>@if (r.simulated) { <span class="chip c-warn" title="No SQL was run and no data was loaded"><app-icon name="info" />Simulated</span> } @else { <app-result [res]="r.passed ? 'Pass' : 'Fail'" /> }</td></tr>
              @if (opened() === r.run_id) {
                <tr class="sub"><td colspan="5">
                  <ul class="stack">@for (c of r.checks; track c.name) { <li class="row wrap"><app-result [res]="c.res" /><b>{{ c.name }}</b><span class="small muted">{{ c.detail }}</span></li> }</ul>
                  @if (r.approved_by) { <p class="small muted">Approved by {{ r.approved_by }}</p> }</td></tr>
              }
            }</tbody></table></div>
        } @else { <app-empty icon="clock" heading="No runs yet" text="Start with DEV." /> }
      </section>
      @if (s.runs()[0]; as r) { @if (r.preview.rows.length) {
        <section class="card clip"><div class="cardhead"><h2>Preview</h2><span class="chip">{{ r.env }}</span></div><app-preview-table [data]="r.preview" /></section>
      } }
    }
  </div>`,
})
export class DeployComponent {
  readonly s = inject(StudioStore);
  readonly envs = ENVS;
  readonly approver = signal('');
  /** Expanded run; a new run opens by itself. */
  readonly opened = linkedSignal<string | undefined, string | null>({ source: () => this.s.runs()[0]?.run_id, computation: id => id ?? null });
  readonly ready = computed(() => !!this.s.checks() && !this.s.failed());
  readonly needsApprover = computed(() => !!this.s.envs().find(e => e.name === this.s.env())?.needs_approver && !this.blocked(this.s.env()));

  /** Why this environment cannot be deployed to yet; empty when it can. */
  blocked(env: Env): string {
    if (!this.s.envs().find(e => e.name === env)?.configured) return 'Not configured';
    const before = ENVS[ENVS.indexOf(env) - 1];
    return before && !this.s.deployed().has(before) ? `${before} first` : '';
  }
  label(env: Env): string {
    const run = this.s.runs().find(r => r.env === env && r.passed);
    return run ? (run.simulated ? 'Simulated ' : 'Live ') + this.time(run.started_at) : this.blocked(env) || 'Ready';
  }
  time(iso: string): string { return new Date(iso).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }); }
}
