import { ChangeDetectionStrategy, Component, ElementRef, computed, effect, inject, signal, untracked, viewChild } from '@angular/core';
import { sqlError } from '../core/sql';
import { StudioStore, isDecided } from '../core/studio.store';
import { CodeComponent } from './code.component';
import { ConfidenceComponent, scoreTone } from './confidence.component';
import { IconComponent } from './icon.component';
import { RuleComponent } from './rule.component';
import { StatusComponent } from './status.component';

/** Drawer for one mapping: rule, signals, and the agent's reasons on demand. */
@Component({
  selector: 'app-mapping-detail',
  imports: [CodeComponent, ConfidenceComponent, IconComponent, RuleComponent, StatusComponent],
  changeDetection: ChangeDetectionStrategy.OnPush,
  host: { '(keydown.escape)': 'close()' },
  template: `
  @if (s.current(); as m) {
    <div class="scrim" (click)="close()"></div>
    <aside class="card drawer" aria-label="Mapping details">
      <header>
        <div class="row">
          <h2 #title tabindex="-1" class="mono grow" style="font-size: 15px">{{ m.target_column }}</h2>
          <button type="button" class="btn quiet icon sm" aria-label="Close" title="Close" (click)="close()"><app-icon name="close" /></button>
        </div>
        <div class="row wrap">
          <app-status [status]="m.status" /><app-rule [type]="m.rule_type" />
          @if (m.pii) { <span class="chip c-pii" title="Contains personal data"><app-icon name="shield" />PII</span> }
        </div>
      </header>
      <div class="actions" role="group" aria-label="Decision">
        @if (editing()) {
          <button type="button" class="btn tonal grow" [disabled]="!draft().trim() || !!error()" (click)="s.saveEdit(m, draft().trim())">Save</button>
          @if (m.status !== 'gap') { <button type="button" class="btn quiet" (click)="mode.set(null)">Cancel</button> }
        } @else if (rejecting()) {
          <button type="button" class="btn danger grow" (click)="s.reject(m, reason().trim())">Reject</button>
          <button type="button" class="btn quiet" (click)="mode.set(null)">Cancel</button>
        } @else if (decided()) {
          <button type="button" class="btn grow" (click)="s.undo(m)"><app-icon name="undo" />Undo</button>
        } @else {
          <button type="button" class="btn tonal grow" (click)="s.approve(m)"><app-icon name="check" />Approve</button>
          <button type="button" class="btn" (click)="mode.set('edit')">Edit</button>
          <button type="button" class="btn danger" (click)="mode.set('reject')">Reject</button>
        }
      </div>

      <div class="inner">
        @for (w of m.warnings; track w) { <div class="banner c-warn"><app-icon name="warn" />{{ w }}</div> }

        <section>
          <div class="row wrap mono">
            @if (m.source_columns.length) { {{ m.source_columns.join(', ') }} <app-icon class="muted" name="arrow" /> }
            {{ m.target_column }} <span class="muted small">{{ m.target_type }}</span>
          </div>
          <p class="muted small">{{ m.business_rule }}</p>
        </section>

        @if (editing()) {
          <section>
            <label class="field">SQL
              <textarea class="input" spellcheck="false" placeholder="CASE WHEN … END" [value]="draft()" (input)="draft.set($any($event.target).value)"></textarea>
            </label>
            @if (error(); as e) { <span class="small flag c-bad" role="alert">{{ e }}</span> }
            <div class="row wrap">
              @for (t of templates(); track t.label) {
                <button type="button" class="chip" [title]="t.sql" (click)="draft.set(t.sql)">{{ t.label }}</button>
              }
            </div>
          </section>
        } @else if (rejecting()) {
          <label class="field">Reason
            <input class="input" placeholder="Optional" [value]="reason()" (input)="reason.set($any($event.target).value)">
          </label>
        } @else if (m.expression) {
          <section><h3>SQL</h3><app-code [code]="m.expression" /></section>
        }

        @if (signals().length) {
          <section>
            <div class="row"><h3 class="grow">Signals</h3><app-confidence [value]="m.confidence" /></div>
            <div class="signals">
              @for (x of signals(); track x.label) {
                <span [title]="x.tip">{{ x.label }}</span>
                <span class="bar {{ tone(x.value) }}"><i [style.width.%]="x.value"></i></span><span class="num mono">{{ x.value }}</span>
              }
            </div>
          </section>
        }

        <details>
          <summary>Why<app-icon class="chev" name="chevron" /></summary>
          <p class="more small">{{ m.rationale }}</p>
        </details>
        @if (m.evidence.length) {
          <details>
            <summary>Evidence <span class="chip">{{ m.evidence.length }}</span><app-icon class="chev" name="chevron" /></summary>
            <ul class="more small">@for (e of m.evidence; track e) { <li>{{ e }}</li> }</ul>
          </details>
        }
        @if (m.alternatives.length) {
          <details>
            <summary>Alternatives <span class="chip">{{ m.alternatives.length }}</span><app-icon class="chev" name="chevron" /></summary>
            <ul class="more">@for (a of m.alternatives; track a.source) {
              <li class="row"><span class="grow"><code>{{ a.source }}</code><br><span class="small muted">{{ a.why_not }}</span></span><app-confidence [value]="a.score" /></li>
            }</ul>
          </details>
        }
        @if (m.joins.length) {
          <details>
            <summary>Joins <span class="chip">{{ m.joins.length }}</span><app-icon class="chev" name="chevron" /></summary>
            <div class="more">@for (j of m.joins; track j) { <app-code [code]="j" /> }</div>
          </details>
        }
      </div>

    </aside>
  }`,
})
export class MappingDetailComponent {
  readonly s = inject(StudioStore);
  readonly title = viewChild<ElementRef<HTMLElement>>('title');
  readonly mode = signal<'edit' | 'reject' | null>(null);
  readonly draft = signal('');
  readonly reason = signal('');
  readonly tone = scoreTone;

  readonly decided = computed(() => { const m = this.s.current(); return !!m && isDecided(m); });
  /** A gap has nothing to approve, so it opens ready to write. */
  readonly editing = computed(() => this.mode() === 'edit' || this.s.current()?.status === 'gap');
  readonly rejecting = computed(() => this.mode() === 'reject');
  readonly error = computed(() => sqlError(this.draft()));
  readonly signals = computed(() => {
    const g = this.s.current()?.signals ?? {};
    return ([['Name', g.name, 'How alike the names are'], ['Meaning', g.meaning, 'How alike the descriptions are'],
      ['Data fit', g.data_fit, 'Whether the data fits the target type'], ['History', g.history, 'Approved before in other projects']] as const)
      .filter(x => x[1] != null).map(([label, v, tip]) => ({ label, tip, value: Math.round(v! * 100) }));
  });
  readonly templates = computed(() => {
    const t = this.s.spec()?.target_columns.find(c => c.name === this.s.selected());
    return [
      { label: 'Fixed value', sql: "'UNKNOWN'" },
      { label: 'CASE', sql: "CASE\n  WHEN src.COLUMN = 'A' THEN 'HIGH'\n  ELSE 'LOW'\nEND" },
      ...(t?.nullable === false ? [] : [{ label: 'Empty', sql: 'NULL' }]),
    ];
  });

  constructor() {
    effect(() => {
      const column = this.s.selected();
      untracked(() => {
        this.mode.set(null);
        this.reason.set('');
        this.draft.set(this.s.current()?.expression ?? '');
        if (column) setTimeout(() => this.title()?.nativeElement.focus({ preventScroll: true }));
      });
    });
  }

  close(): void {
    const id = `row-${this.s.selected()}`;
    this.s.selected.set(null);
    setTimeout(() => document.getElementById(id)?.focus());
  }
}
