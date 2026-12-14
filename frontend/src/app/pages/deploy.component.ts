import { ChangeDetectionStrategy, Component, computed, inject, linkedSignal } from '@angular/core';
import { ENVS, Env, Run, StudioStore } from '../core/studio.store';
import { EmptyComponent } from '../shared/empty.component';
import { IconComponent } from '../shared/icon.component';
import { PreviewTableComponent } from '../shared/preview-table.component';
import { ResultComponent } from '../shared/result.component';

/** Deploy: DEV, then TEST, then PROD. */
@Component({
  selector: 'app-deploy',
  imports: [EmptyComponent, IconComponent, PreviewTableComponent, ResultComponent],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
  <div class="page">
    <div class="pagehead"><h1>Deploy</h1>
      @if (ready()) {
        @if (s.canRelease()) { <button type="button" class="btn primary" [disabled]="!!s.busy() || !!blocked(s.env())"
          [title]="blocked(s.env())" (click)="s.deploy()">
          @if (s.busy() === 'deploy') { <span class="spin"></span> } @else { <app-icon name="deploy" /> }Deploy {{ s.env() }}</button> }
        @else { <span class="small muted">A release manager can deploy this.</span> }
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
            <span class="grow"><b>{{ e }}</b><span class="small muted">{{ label(e) }}</span>@if (info(e)?.live) { <span class="small mono target">{{ info(e)!.catalog }}</span> }</span>
            @if (s.deployed().has(e)) { <span class="flag c-ok"><app-icon name="check" /></span> }</button>
        }
      </div>
      @if (s.busy() === 'deploy' && info(s.env())?.live) { <div class="banner c-acc" role="status"><app-icon name="clock" />Loading. The warehouse may need a minute to start. Keep this page open.</div> }
      @let o = s.occupied();
      @if (o && o.env === s.env() && s.busy() !== 'deploy') {
        <section class="card pad stack" role="alertdialog" aria-labelledby="occupied">
          <div class="row"><span class="ti c-warn"><app-icon name="warn" /></span><div><h2 id="occupied">{{ o.existing_rows.toLocaleString() }} {{ o.existing_rows === 1 ? 'row is' : 'rows are' }} already in {{ o.target_table }}</h2><span class="small muted">Nothing is loaded yet. What should happen to them?</span></div></div>
          <div class="row wrap"><button type="button" class="btn primary" (click)="s.deploy('append')"><app-icon name="plus" />Keep them and add</button>
            <button type="button" class="btn danger" (click)="s.deploy('replace')">Replace all rows</button>
            <button type="button" class="btn quiet" (click)="s.occupied.set(null)">Cancel</button></div>
        </section>
      }
      <section class="card clip"><div class="cardhead"><h2>Runs</h2></div>
        @if (s.runs().length) {
          <div class="scroll"><table>
            <thead><tr><th scope="col">Run</th><th scope="col">Env</th><th scope="col">By</th><th scope="col">Started</th><th scope="col">Rows</th><th scope="col">Result</th></tr></thead>
            <tbody>@for (r of s.runs(); track r.run_id) {
              <tr class="pick" [class.on]="opened() === r.run_id" (click)="opened.set(opened() === r.run_id ? null : r.run_id)">
                <td><button type="button" class="rowbtn row" [attr.aria-expanded]="opened() === r.run_id"><app-icon class="chev" name="chevron" />{{ r.run_id }}</button></td><td>{{ r.env }}</td><td>{{ r.approved_by ?? '—' }}</td><td class="num">{{ time(r.started_at) }}</td><td class="num">{{ r.rows_written.toLocaleString() }}</td>
                <td>@if (r.simulated) { <span class="chip c-warn" title="No SQL was run and no data was loaded"><app-icon name="info" />Simulated</span> } @else { <app-result [res]="r.passed ? 'Pass' : 'Fail'" /> }</td></tr>
              @if (opened() === r.run_id) {
                <tr class="sub"><td colspan="6">
                  <ul class="stack">@for (c of r.checks; track c.name) { <li class="row wrap"><app-result [res]="c.res" /><b>{{ c.name }}</b><span class="small muted wrapany">{{ c.detail }}</span></li> }</ul>
                  <p class="small muted">@if (r.approved_by) { Deployed by {{ r.approved_by }}. } @if (!r.simulated) { <span class="mono">{{ r.target_table }}</span>, {{ r.duration_s }} s }</p></td></tr>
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
  info(env: Env) { return this.s.envs().find(e => e.name === env); }
  /** Expanded run; a new run opens by itself. */
  readonly opened = linkedSignal<string | undefined, string | null>({ source: () => this.s.runs()[0]?.run_id, computation: id => id ?? null });
  readonly ready = computed(() => !!this.s.checks() && !this.s.failed());

  /** Why this environment cannot be deployed to yet; empty when it can. */
  blocked(env: Env): string {
    if (!this.info(env)?.configured) return 'Not configured';
    const before = ENVS[ENVS.indexOf(env) - 1];
    return before && !this.s.deployed().has(before) ? `${before} first` : '';
  }
  label(env: Env): string {
    const run: Run | undefined = this.s.deployed().has(env) ? this.s.runs().find(r => r.env === env && r.passed) : undefined;
    return run ? (run.simulated ? 'Simulated ' : 'Loaded ') + this.time(run.started_at) : this.blocked(env) || 'Ready';
  }
  time(iso: string): string { return new Date(iso).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }); }
}
