import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { aliasOf, columnOf, mentions } from '../core/sql';
import { StudioStore, isDecided } from '../core/studio.store';
import { ColumnProfile, JoinKey, TableJoin } from '../models/spec';
import { initials } from '../shared/account-menu.component';
import { IconComponent } from '../shared/icon.component';
import { StatusComponent } from '../shared/status.component';

interface Draft { alias: string; keys: JoinKey[]; kind: TableJoin['kind']; latest_by: string; where: string; }

/** Text such as 03/04/2025 does not sort by time, so it cannot pick the latest row. The server checks this too. */
const SORTS = /^(DATE|TIMESTAMP|DATETIME|DEC|NUM|FLOAT|DOUBLE|REAL|(BIG|SMALL|TINY)?INT)/i;
const SORTED_TEXT = ['yyyyMMdd', 'yyyy-MM-dd', 'timestamp', 'placeholder 00000000'];
const sortable = (p: ColumnProfile) => SORTS.test(p.data_type) || (p.patterns.length > 0 && p.patterns.every(x => SORTED_TEXT.includes(x.pattern)));

/** Joins: how the source tables fit together. One card for each table joined to the main one. */
@Component({
  selector: 'app-joins',
  imports: [IconComponent, StatusComponent],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
  <div class="joins">
    <div class="jointable main"><span class="ti c-acc"><app-icon name="database" /></span>
      <div class="grow"><b class="mono">{{ main().name }}</b><span class="small muted">Each row becomes one target row. {{ main().why }}</span></div>
      <span class="chip c-acc">Main table</span></div>
    <ul>@for (j of s.joins(); track j.alias) {
      @let used = uses()[j.alias];
      <li class="jointable" [class.idle]="!used">
        <div class="row wrap top"><span class="ti {{ used ? 'c-acc' : 'c-mute' }}"><app-icon name="join" /></span>
          <div class="grow"><b class="mono">{{ j.table }}</b>
            <span class="small muted">{{ used ? used + (used === 1 ? ' target column uses' : ' target columns use') + ' this table' : 'Not used, so it is not joined' }}</span></div>
          @if (used || decided(j)) { <app-status [status]="j.status" /> }
        </div>

        @if (draft()?.alias === j.alias) {
          @let d = draft()!;
          <form class="stack" (submit)="save($event, j)">
            @if (error(); as e) { <div class="banner c-bad" role="alert"><app-icon name="gap" />{{ e }}</div> }
            <div class="stack" style="gap: var(--s2)"><h3>Key columns</h3>
              @for (k of d.keys; track $index; let n = $index) {
                <div class="keyrow">
                  <select class="input" [attr.aria-label]="'Joined to column, key ' + (n + 1)" (change)="setKey(n, 'left', $any($event.target).value)"><option value="" [selected]="!k.left">Choose a column</option>
                    @for (t of others(j); track t.name) { <optgroup [label]="t.name">@for (c of t.columns; track c) { <option [value]="c" [selected]="c === k.left">{{ full(c) }}</option> }</optgroup> }</select>
                  <span class="muted" aria-hidden="true">=</span>
                  <select class="input" [attr.aria-label]="j.table + ' column, key ' + (n + 1)" (change)="setKey(n, 'right', $any($event.target).value)"><option value="" [selected]="!k.right">Choose a column</option>
                    @for (c of own(j); track c) { <option [value]="c" [selected]="c === k.right">{{ full(c) }}</option> }</select>
                  @if (d.keys.length > 1) { <button type="button" class="btn quiet icon sm" title="Remove key" [attr.aria-label]="'Remove key ' + (n + 1)" (click)="patch({ keys: without(d.keys, n) })"><app-icon name="close" /></button> }
                </div>
              }
              <div class="row wrap"><button type="button" class="btn quiet sm" (click)="addKey()"><app-icon name="plus" />Add key</button>
                @for (o of j.alternatives; track $index) { <button type="button" class="chip sq mono" title="Use this key instead" (click)="patch({ keys: copy(o.keys) })">{{ describe(o.keys) }}</button> }</div></div>
            <div class="two">
              <label class="field">Rows without a match <select class="input" name="kind" (change)="patch({ kind: $any($event.target).value })">
                <option value="left" [selected]="d.kind === 'left'">Keep, with empty columns</option><option value="inner" [selected]="d.kind === 'inner'">Leave out of the load</option></select></label>
              <label class="field">If several rows match <select class="input" name="latest_by" (change)="patch({ latest_by: $any($event.target).value })">
                <option value="" [selected]="!d.latest_by">Use all of them (rows repeat)</option>
                @for (c of dates(j); track c) { <option [value]="c" [selected]="c === d.latest_by">Use the latest {{ name(c) }}</option> }</select></label>
              <label class="field">Only use rows where <input class="input mono" name="where" spellcheck="false" autocomplete="off" [placeholder]="hint(j)" [value]="d.where" (input)="patch({ where: $any($event.target).value })"></label>
            </div>
            <div class="row"><button class="btn primary" [disabled]="busy() || !complete()">@if (busy()) { <span class="spin"></span> }Save</button>
              <button type="button" class="btn quiet" (click)="draft.set(null)">Cancel</button></div>
          </form>
        } @else {
          @if (j.keys.length) {
            <p class="mono keys">@for (k of j.keys; track $index) { <span>{{ full(k.left) }} <b>=</b> {{ full(k.right) }}</span> }</p>
            <div class="row wrap facts">
              @if (j.match_pct !== null) {
                <span class="match" [title]="j.match_pct + '% of sample rows find a match'"><span class="bar {{ j.match_pct >= 95 ? 'c-ok' : j.match_pct >= 50 ? 'c-warn' : 'c-bad' }}"><i [style.width.%]="j.match_pct"></i></span><b class="num">{{ j.match_pct }}%</b> match</span>
              } @else { <span class="muted">{{ j.where ? 'Run the checks to measure the match' : 'Not measured' }}</span> }
              @if (j.max_rows) { <span>{{ j.latest_by || j.max_rows === 1 ? 'One row per key' : 'Up to ' + j.max_rows + ' rows per key' }}</span> }
              @if (j.declared) { <span class="chip sq"><app-icon name="key" />Foreign key</span> }
              @if (j.latest_by) { <span class="chip sq">Latest {{ name(j.latest_by) }}</span> }
              @if (j.where) { <span class="chip sq mono">{{ j.where }}</span> }
              @if (j.kind === 'inner') { <span class="chip sq">Matching rows only</span> }
            </div>
          } @else { <p class="muted small">{{ j.rationale }}</p> }
          @if (used && j.status !== 'rejected') { @for (w of j.warnings; track w) { <div class="banner c-warn"><app-icon name="warn" />{{ w }}</div> } }
          <div class="row wrap">
            @if (s.canEdit() && (used || decided(j))) {
              @if (decided(j)) { <button type="button" class="btn sm" [disabled]="busy()" (click)="undo(j)"><app-icon name="undo" />Undo</button> }
              @else {
                @if (j.keys.length) { <button type="button" class="btn tonal sm" [attr.aria-label]="'Approve the join to ' + j.table" [disabled]="busy()" (click)="decide(j, 'approved')"><app-icon name="check" />Approve</button> }
                <button type="button" class="btn sm" [attr.aria-label]="'Change the join to ' + j.table" (click)="edit(j)"><app-icon name="edit" />{{ j.keys.length ? 'Change' : 'Choose keys' }}</button>
                <button type="button" class="btn danger sm" [attr.aria-label]="'Do not join ' + j.table" [disabled]="busy()" (click)="decide(j, 'rejected')">Do not join</button>
              }
            }
            @if (j.reviewed_by) { <span class="who small"><span class="avatar sm" aria-hidden="true">{{ short(j.reviewed_by) }}</span>{{ j.status === 'rejected' ? 'Rejected' : 'Approved' }} by {{ j.reviewed_by }}</span> }
          </div>
        }
      </li>
    }</ul>
  </div>`,
})
export class JoinsComponent {
  readonly s = inject(StudioStore);
  readonly decided = isDecided;
  readonly short = initials;
  readonly name = columnOf;
  readonly draft = signal<Draft | null>(null);
  readonly error = signal('');
  readonly busy = signal(false);
  readonly main = computed(() => this.s.tables()[0]);
  /** How many target columns read each table, directly or on the way to another table. */
  readonly uses = computed<Record<string, number>>(() => {
    const needed = new Set(this.s.neededJoins().map(j => j.alias));
    return Object.fromEntries(this.s.joins().map(j => [j.alias, !needed.has(j.alias) ? 0
      : Math.max(1, this.s.mappings().filter(m => m.status !== 'rejected' && mentions([m.expression, ...m.joins].join(' '), j.alias)).length)]));
  });
  private readonly columns = computed(() => Object.entries(this.s.spec()?.source_profile ?? {}));
  readonly complete = computed(() => !!this.draft()?.keys.length && this.draft()!.keys.every(k => k.left && k.right));

  own(j: TableJoin): string[] { return this.columns().map(c => c[0]).filter(c => aliasOf(c) === j.alias); }
  dates(j: TableJoin): string[] { return this.columns().filter(([c, p]) => aliasOf(c) === j.alias && sortable(p)).map(c => c[0]); }
  others(j: TableJoin): { name: string; columns: string[] }[] {
    return this.s.tables().filter(t => t.alias !== j.alias).map(t => ({ name: t.name, columns: this.columns().map(c => c[0]).filter(c => aliasOf(c) === t.alias) }));
  }
  /** ORDERS.CUST_ID, so it is clear which table each side is in. */
  full(key: string): string { return `${this.s.tables().find(t => t.alias === aliasOf(key))?.name.split('.').pop() ?? ''}.${columnOf(key)}`; }
  describe(keys: JoinKey[]): string { return keys.map(k => `${this.full(k.left)} = ${columnOf(k.right)}`).join(', '); }
  hint(j: TableJoin): string { return `${columnOf(this.own(j).at(-1) ?? 'STATUS')} = 'A'`; }
  copy(keys: JoinKey[]): JoinKey[] { return keys.map(k => ({ left: k.left, right: k.right })); }
  without<T>(list: T[], n: number): T[] { return list.filter((_, i) => i !== n); }

  edit(j: TableJoin): void {
    this.error.set('');
    this.draft.set({ alias: j.alias, keys: j.keys.length ? this.copy(j.keys) : [{ left: '', right: '' }], kind: j.kind, latest_by: j.latest_by ?? '', where: j.where ?? '' });
  }
  patch(p: Partial<Draft>): void { this.draft.update(d => d && { ...d, ...p }); }
  addKey(): void { this.patch({ keys: [...this.draft()!.keys, { left: '', right: '' }] }); }
  setKey(n: number, side: 'left' | 'right', column: string): void {
    this.patch({ keys: this.draft()!.keys.map((k, i) => i === n ? { ...k, [side]: column } : k) });
  }

  private async send(j: TableJoin, patch: Partial<TableJoin>, text: string): Promise<string> {
    this.busy.set(true);
    const problem = await this.s.changeJoin(j.alias, patch, text);
    this.busy.set(false);
    return problem;
  }
  async save(e: Event, j: TableJoin): Promise<void> {
    e.preventDefault();
    const d = this.draft()!;
    const problem = await this.send(j, { keys: d.keys, kind: d.kind, latest_by: d.latest_by || null, where: d.where.trim() || null, status: 'approved' }, 'joined');
    this.error.set(problem);
    if (!problem) this.draft.set(null);
  }
  async decide(j: TableJoin, status: 'approved' | 'rejected'): Promise<void> {
    const problem = await this.send(j, { status }, status === 'approved' ? 'joined' : 'not joined');
    if (problem) this.s.notify(problem);
  }
  async undo(j: TableJoin): Promise<void> {
    const problem = await this.send(j, { status: 'review' }, 'reopened');
    if (problem) this.s.notify(problem);
  }
}
