import { ChangeDetectionStrategy, Component, ElementRef, computed, effect, inject, signal, untracked, viewChild } from '@angular/core';
import { columnsIn, masks, mentions, ref, sqlError } from '../core/sql';
import { StudioStore, isDecided } from '../core/studio.store';
import { initials } from './account-menu.component';
import { CodeComponent } from './code.component';
import { ConfidenceComponent, scoreTone } from './confidence.component';
import { IconComponent } from './icon.component';
import { ProfileComponent } from './profile.component';
import { RuleComponent } from './rule.component';
import { StatusComponent, statusTone } from './status.component';

/** Drawer for one mapping: rule, signals, and the agent's reasons on demand. */
@Component({
  selector: 'app-mapping-detail',
  imports: [CodeComponent, ConfidenceComponent, IconComponent, ProfileComponent, RuleComponent, StatusComponent],
  changeDetection: ChangeDetectionStrategy.OnPush,
  host: { '(keydown.escape)': 'close()' },
  template: `
  @if (s.current(); as m) {
    <div class="scrim" (click)="close()"></div>
    <aside class="card drawer" aria-label="Mapping details">
      <header>
        <div class="row">
          <h2 #title tabindex="-1" class="mono grow" style="font-size: 15px">{{ m.target_column }}</h2>
          @if (at() >= 0) {
            <span class="small muted num">{{ at() + 1 }} / {{ s.rows().length }}</span>
            <button type="button" class="btn quiet icon sm" aria-label="Previous mapping" title="Previous" [disabled]="at() === 0" (click)="step(-1)"><app-icon name="back" /></button>
            <button type="button" class="btn quiet icon sm" aria-label="Next mapping" title="Next" [disabled]="at() === s.rows().length - 1" (click)="step(1)"><app-icon name="next" /></button>
          }
          <button type="button" class="btn quiet icon sm" aria-label="Close" title="Close" (click)="close()"><app-icon name="close" /></button>
        </div>
        <div class="row wrap">
          <app-status [status]="m.status" /><app-rule [type]="m.rule_type" />
          @if (m.pii) { <span class="chip c-pii" title="Contains personal data"><app-icon name="shield" />PII</span> }
        </div>
      </header>
      @if (s.canEdit()) { <div class="actions" role="group" aria-label="Decision">
        @if (editing()) {
          <button type="button" class="btn tonal grow" [disabled]="!draft().trim() || !!error()" (click)="s.saveEdit(m, draft().trim())">Save</button>
          @if (m.status !== 'gap' || s.proposal()) { <button type="button" class="btn quiet" (click)="cancelEdit()">Cancel</button> }
          @else { <button type="button" class="btn danger" title="Leave this column out of the load" (click)="mode.set('reject')">Reject</button> }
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
      </div> }

      <div class="inner">
        @if (decided() && m.reviewed_by) {
          <div class="who"><span class="avatar" aria-hidden="true">{{ short(m.reviewed_by) }}</span><span><b>{{ m.status === 'rejected' ? 'Rejected' : m.reviewer_decision === 'edit' ? 'Edited and approved' : 'Approved' }} by {{ m.reviewed_by }}</b>
            <small class="muted">{{ when(m.reviewed_at!) }}@if (m.reviewer_comment) { · {{ m.reviewer_comment }} }</small></span></div>
        }
        @for (w of m.warnings; track w) { <div class="banner c-warn"><app-icon name="warn" />{{ w }}</div> }

        @if (s.proposal(); as p) {
          <div class="banner c-acc"><app-icon name="info" /><span>New source: <b class="mono">{{ p.source }}</b>. Check the SQL, then save.</span></div>
        }
        @if (exposed(); as c) {
          <div class="banner c-pii"><app-icon name="shield" /><span class="grow"><b class="mono">{{ c }}</b> is sensitive. Validate fails unless it is masked.</span>
            <button type="button" class="btn sm" (click)="draft.set('SHA2(' + ref(c) + ', 256)')">Mask</button></div>
        }

        <section>
          <div class="row wrap mono">
            @if (m.source_columns.length) { {{ m.source_columns.join(', ') }} <app-icon class="muted" name="arrow" /> }
            {{ m.target_column }} <span class="muted small">{{ m.target_type }}</span>
          </div>
          <p class="muted small">{{ m.business_rule }}</p>
          @for (j of tables(); track j.alias) {
            <button type="button" class="chip sq" title="See the join" (click)="s.openJoinsView()"><app-icon name="join" />{{ j.table }}<i class="dot {{ statusTone(j.status) }}"></i></button> }
        </section>

        @if (editing()) {
          <section>
            <label class="field">SQL
              <textarea #sql class="input" spellcheck="false" placeholder="CASE WHEN … END" [value]="draft()" (input)="draft.set($any($event.target).value)"></textarea>
            </label>
            @if (error(); as e) { <span class="small flag c-bad" role="alert">{{ e }}</span> }
            <div class="row wrap">
              @for (t of templates(); track t.label) {
                <button type="button" class="chip" [title]="t.sql" (click)="draft.set(t.sql)">{{ t.label }}</button>
              }
            </div>
            @if (columns().length) {
              <h3>Insert a column</h3>
              <div class="row wrap picks">@for (c of columns(); track c) {
                <button type="button" class="chip sq" [class.c-acc]="reads().includes(c)" (click)="insert(ref(c))">{{ c }}</button> }</div>
            }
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

        @for (p of profiles(); track p.name) {
          <details>
            <summary><span>Data in <code>{{ p.name }}</code></span><app-icon class="chev" name="chevron" /></summary>
            <div class="more"><app-profile [p]="p.profile" /></div>
          </details>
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
              <li class="row"><span class="grow"><code>{{ a.source }}</code><br><span class="small muted">{{ a.why_not }}</span></span><app-confidence [value]="a.score" />
                @if (s.canEdit()) { <button type="button" class="btn sm" [attr.aria-label]="'Use ' + a.source" (click)="s.propose(m.target_column, a.source)">Use</button> }</li>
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
  readonly sql = viewChild<ElementRef<HTMLTextAreaElement>>('sql');
  readonly mode = signal<'edit' | 'reject' | null>(null);
  readonly draft = signal('');
  readonly reason = signal('');
  readonly tone = scoreTone;
  readonly statusTone = statusTone;
  readonly ref = ref;
  /** Joined tables this column reads. */
  readonly tables = computed(() => this.s.joins().filter(j => mentions(this.s.current()?.expression ?? '', j.alias)));
  readonly short = initials;
  when(iso: string): string { return new Date(iso).toLocaleString([], { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' }); }

  readonly decided = computed(() => { const m = this.s.current(); return !!m && isDecided(m); });
  /** A gap has nothing to approve, so it opens ready to write. */
  readonly editing = computed(() => this.s.canEdit() && (this.mode() === 'edit' || (this.s.current()?.status === 'gap' && this.mode() !== 'reject')));
  readonly rejecting = computed(() => this.mode() === 'reject');
  readonly error = computed(() => sqlError(this.draft()));
  readonly at = computed(() => this.s.rows().findIndex(m => m.target_column === this.s.selected()));
  readonly columns = computed(() => Object.keys(this.s.spec()?.source_profile ?? {}));
  /** Source columns the draft reads. */
  readonly reads = computed(() => columnsIn(this.draft(), this.columns()));
  readonly exposed = computed(() => {
    const profile = this.s.spec()?.source_profile ?? {};
    return this.editing() && !masks(this.draft()) ? this.reads().find(c => profile[c].pii_class === 'PII') : undefined;
  });
  readonly profiles = computed(() => {
    const profile = this.s.spec()?.source_profile ?? {};
    return (this.s.current()?.source_columns ?? []).filter(c => profile[c]).map(name => ({ name, profile: profile[name] }));
  });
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
      const column = this.s.selected(), proposal = this.s.proposal();
      untracked(() => {
        this.mode.set(proposal ? 'edit' : null);
        this.reason.set('');
        this.draft.set(proposal?.sql ?? this.s.current()?.expression ?? '');
        if (column) setTimeout(() => this.title()?.nativeElement.focus({ preventScroll: true }));
      });
    });
  }

  step(by: number): void { this.s.select(this.s.rows()[this.at() + by]?.target_column ?? null); }
  cancelEdit(): void {
    this.s.proposal.set(null);
    this.mode.set(null);
    this.draft.set(this.s.current()?.expression ?? '');
  }
  /** Put text at the cursor, replacing any selection. */
  insert(text: string): void {
    const box = this.sql()?.nativeElement;
    if (!box) return;
    box.setRangeText(text, box.selectionStart, box.selectionEnd, 'end');
    this.draft.set(box.value);
    box.focus();
  }

  close(): void {
    const id = `row-${this.s.selected()}`;
    this.s.select(null);
    setTimeout(() => document.getElementById(id)?.focus());
  }
}
