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
        @if (s.canEdit()) { <button type="button" class="btn quiet" title="Generate again" [disabled]="!!s.busy()" (click)="s.generate()"><app-icon name="refresh" />Redo</button> }
        @if (s.problems().length) { <button type="button" class="btn primary" (click)="s.go('map')">Fix mapping</button> }
        @else { <button type="button" class="btn primary" (click)="s.go('validate')">Validate<app-icon name="arrow" /></button> }
      }
    </div>
    @if (s.busy() === 'generate') {
      <div class="card pad stack" role="status"><div class="row"><span class="spin"></span><h2>Writing SQL…</h2></div>
        @for (w of [40, 60, 75, 50, 65]; track w) { <div class="skel" [style.width.%]="w"></div> }</div>
    } @else if (!s.spec()) {
      <div class="card"><app-empty icon="transform" heading="No job yet" text="Open a job first."><button type="button" class="btn primary" (click)="s.go('jobs')">Jobs</button></app-empty></div>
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
        <div class="cardbody codeview">
          <ul class="picklist" aria-label="Find a column in the code">@for (m of cols(); track m.target_column) {
            <li><button type="button" class="mono" [class.lit]="col() === m.target_column" [attr.aria-pressed]="pinned() === m.target_column" (mouseenter)="peek.set(m.target_column)" (mouseleave)="peek.set(null)"
              (click)="pinned.set(pinned() === m.target_column ? null : m.target_column)">{{ m.target_column }}</button>
              @if (pinned() === m.target_column) { <button type="button" class="btn quiet icon sm" [attr.aria-label]="'Open mapping ' + m.target_column" title="Open mapping" (click)="s.openMapping(m.target_column)"><app-icon name="edit" /></button> }</li>
          }</ul>
          <app-code [code]="code()" [mark]="mark()" /></div>
      </section>
    } @else if (s.counts().open) {
      <div class="card"><app-empty icon="warn" [heading]="s.counts().open + ' to review'" text="Decide these mappings first.">
        <button type="button" class="btn primary" (click)="s.go('map')">Review</button></app-empty></div>
    } @else {
      <div class="card"><app-empty icon="transform" heading="Ready to generate" [text]="s.canEdit() ? 'Turn the approved mappings into load SQL.' : 'A reviewer can generate the SQL now.'">
        @if (s.canEdit()) { <button type="button" class="btn primary" (click)="s.generate()">Generate</button> }</app-empty></div>
    }
  </div>`,
})
export class TransformComponent {
  readonly s = inject(StudioStore);
  readonly lang = signal<'sql' | 'py'>('sql');
  readonly code = computed(() => this.lang() === 'sql' ? this.s.sql() ?? '' : toPySpark(this.s.spec()!));
  /** Columns in the load; hover to find one in the code, click to keep it lit. */
  readonly cols = computed(() => this.s.mappings().filter(m => m.expression && m.rule_type !== 'generated' && (m.status === 'approved' || m.status === 'recommended')));
  readonly peek = signal<string | null>(null);
  readonly pinned = signal<string | null>(null);
  readonly col = computed(() => this.peek() ?? this.pinned());
  readonly mark = computed<[number, number] | null>(() => {
    const m = this.cols().find(x => x.target_column === this.col());
    if (!m) return null;
    const code = this.code(), find = this.lang() === 'sql' ? `${m.expression} AS ${m.target_column}` : `.alias("${m.target_column}")`;
    const at = code.indexOf(find);
    if (at < 0) return null;
    const line = code.slice(0, at).split('\n').length - 1;
    return [line, line + find.split('\n').length - 1];
  });
  save(): void { this.s.download(`load_${this.s.fileStem()}.${this.lang()}`, this.code()); }
}
