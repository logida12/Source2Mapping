import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { toPySpark } from '../core/sql';
import { StudioStore } from '../core/studio.store';
import { CodeComponent } from '../shared/code.component';
import { EmptyComponent } from '../shared/empty.component';
import { IconComponent } from '../shared/icon.component';

/** Transform: the generated load code. */
@Component({
  selector: 'app-transform',
  imports: [CodeComponent, EmptyComponent, IconComponent],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
  <div class="page">
    <div class="pagehead"><h1>Transform</h1>
      @if (s.sql()) {
        <button type="button" class="btn quiet" title="Generate again" [disabled]="!!s.busy()" (click)="s.generate()"><app-icon name="refresh" />Redo</button>
        @if (s.problems().length) { <button type="button" class="btn primary" (click)="s.go('map')">Fix mapping</button> }
        @else { <button type="button" class="btn primary" (click)="s.go('validate')">Validate<app-icon name="arrow" /></button> }
      }
    </div>
    @if (s.busy() === 'generate') {
      <div class="card pad stack" role="status"><div class="row"><span class="spin"></span><h2>Writing SQL…</h2></div>
        @for (w of [40, 60, 75, 50, 65]; track w) { <div class="skel" [style.width.%]="w"></div> }</div>
    } @else if (!s.spec()) {
      <div class="card"><app-empty icon="transform" heading="No job yet" text="Run a job first."><button type="button" class="btn primary" (click)="s.go('discover')">New job</button></app-empty></div>
    } @else if (s.sql()) {
      @for (p of s.problems(); track p) { <div class="banner c-bad" role="alert"><app-icon name="gap" /><span class="sql">{{ p }}</span></div> }
      <section class="card clip">
        <div class="cardhead">
          <div class="seg" role="group" aria-label="Language">
            <button type="button" [attr.aria-pressed]="lang() === 'sql'" (click)="lang.set('sql')">SQL</button>
            <button type="button" [attr.aria-pressed]="lang() === 'py'" (click)="lang.set('py')">PySpark</button>
          </div>
          @if (lang() === 'sql') { <span class="chip" title="SQL dialect">{{ s.spec()!.dialect }}</span> }
          <span class="grow"></span>
          <button type="button" class="btn quiet sm" (click)="s.copy(code())"><app-icon name="copy" />Copy</button>
          <button type="button" class="btn quiet sm" (click)="save()"><app-icon name="download" />Download</button>
        </div>
        <div class="cardbody"><app-code [code]="code()" /></div>
      </section>
    } @else if (s.counts().open) {
      <div class="card"><app-empty icon="warn" [heading]="s.counts().open + ' to review'" text="Decide these mappings first.">
        <button type="button" class="btn primary" (click)="s.go('map')">Review</button></app-empty></div>
    } @else {
      <div class="card"><app-empty icon="transform" heading="Ready to generate" text="Turn the approved mappings into load SQL.">
        <button type="button" class="btn primary" (click)="s.generate()">Generate</button></app-empty></div>
    }
  </div>`,
})
export class TransformComponent {
  readonly s = inject(StudioStore);
  readonly lang = signal<'sql' | 'py'>('sql');
  readonly code = computed(() => this.lang() === 'sql' ? this.s.sql() ?? '' : toPySpark(this.s.spec()!));
  save(): void { this.s.download(`load_${this.s.fileStem()}.${this.lang()}`, this.code()); }
}
