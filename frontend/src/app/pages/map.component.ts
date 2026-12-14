import { ChangeDetectionStrategy, Component, computed, inject, linkedSignal } from '@angular/core';
import { MapFilter, SortKey, StudioStore, canApprove, isOpen } from '../core/studio.store';
import { Status } from '../models/spec';
import { ConfidenceComponent } from '../shared/confidence.component';
import { EmptyComponent } from '../shared/empty.component';
import { IconComponent, IconName } from '../shared/icon.component';
import { MappingDetailComponent } from '../shared/mapping-detail.component';
import { RuleComponent } from '../shared/rule.component';
import { StatusComponent } from '../shared/status.component';
import { ViewToggleComponent } from '../shared/view-toggle.component';
import { JoinsComponent } from './joins.component';
import { LineageComponent } from './lineage.component';
import { StmDocumentComponent } from './stm-document.component';

interface Tile { id: MapFilter; n: number; label: string; icon: IconName; tone: string; tip: string; }

/** Map: summary tiles, mappings and the detail drawer. */
@Component({
  selector: 'app-map',
  imports: [ConfidenceComponent, EmptyComponent, IconComponent, MappingDetailComponent, RuleComponent, StatusComponent,
    ViewToggleComponent, JoinsComponent, LineageComponent, StmDocumentComponent],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
  <div class="page">
    <div class="pagehead"><h1>Map</h1>
      @if (s.spec()) {
        <button type="button" class="btn quiet" title="Download the mapping as CSV" (click)="s.exportCsv()"><app-icon name="download" />Export</button>
        @if (s.counts().recommended && s.canEdit()) {
          <button type="button" class="btn primary" title="Approve every recommended mapping" (click)="s.approveAll()"><app-icon name="check" />Approve all {{ s.counts().recommended + s.readyJoins().length }}</button>
        } @else if (s.counts().open && s.canEdit()) {
          <button type="button" class="btn primary" title="Open the next one that needs you" (click)="next()">Next open<app-icon name="arrow" /></button>
        } @else {
          <button type="button" class="btn primary" (click)="s.go('transform')">Transform<app-icon name="arrow" /></button>
        }
      }
    </div>
    @if (!s.spec()) {
      <div class="card"><app-empty icon="map" heading="No mappings yet" text="Open a job to see its mappings.">
        <button type="button" class="btn primary" (click)="s.go('jobs')">Jobs</button></app-empty></div>
    } @else {
      <div class="tiles" role="group" aria-label="Filter mappings">
        @for (t of tiles(); track t.id) {
          <button type="button" class="tile {{ t.tone }}" [attr.aria-pressed]="s.filter() === t.id" [title]="t.tip" (click)="pick(t.id)">
            <span class="ti"><app-icon [name]="t.icon" /></span><b>{{ t.n }}</b><span>{{ t.label }}</span></button>
        }
      </div>
      <div class="progress">
        <span class="mix" role="progressbar" aria-label="Decided" aria-valuemin="0" [attr.aria-valuemax]="s.counts().total" [attr.aria-valuenow]="s.counts().decided">
          @for (x of mix(); track x.label) { <i class="{{ x.tone }}" [style.flex-grow]="x.n" [title]="x.n + ' ' + x.label"></i> }</span>
        <span class="num">{{ s.counts().decided }} / {{ s.counts().total }} decided</span>
      </div>

      @if (s.counts().joins && s.view() !== 'joins') {
        <div class="banner c-warn alert"><app-icon name="join" /><span class="grow">{{ s.counts().joins === 1 ? s.openJoins()[0].table + ' needs its join checked' : s.counts().joins + ' joins need checking' }}</span>
          <button type="button" class="btn sm" (click)="s.openJoinsView()">Check {{ s.counts().joins === 1 ? 'it' : 'them' }}</button></div>
      }
      <div class="split" [class.open]="s.current()">
        <section class="card clip">
          <div class="cardhead"><app-view-toggle /><span class="grow"></span>
            @if (s.view() === 'table' && s.filter() !== 'unused') {
              <div class="search"><app-icon name="search" /><input class="input" type="search" placeholder="Search" aria-label="Search mappings"
                [value]="s.query()" (input)="s.query.set($any($event.target).value)"></div>
            }
          </div>
          @if (checked().size && s.view() === 'table' && s.filter() !== 'unused') {
            <div class="bulk" role="group" aria-label="Selected rows"><b class="grow">{{ checked().size }} selected</b>
              <button type="button" class="btn tonal sm" (click)="bulk(true)"><app-icon name="check" />Approve</button>
              <button type="button" class="btn danger sm" (click)="bulk(false)">Reject</button>
              <button type="button" class="btn quiet sm" (click)="checked.set(none)">Clear</button></div>
          }
          @if (s.view() === 'joins') { <app-joins /> }
          @else if (s.view() === 'lineage') { <app-lineage /> }
          @else if (s.view() === 'document') { <app-stm-document /> }
          @else if (s.filter() === 'unused') {
            @if (unused().length) {
              <table><thead><tr><th scope="col">Source column</th><th scope="col">Type</th><th scope="col">Class</th></tr></thead>
                <tbody>@for (c of unused(); track c.name) {
                  <tr><td class="mono">{{ c.name }}</td><td class="mono muted">{{ c.type }}</td>
                    <td>@if (c.pii) { <span class="chip c-pii"><app-icon name="shield" />{{ c.pii }}</span> }</td></tr>
                }</tbody></table>
            } @else { <app-empty icon="check" heading="All columns used" /> }
          } @else if (!s.rows().length) {
            <app-empty [icon]="s.query() ? 'search' : 'check'" [heading]="s.query() ? 'No matches' : 'All clear'"
              [text]="s.query() ? 'Try another name.' : 'Nothing left in this group.'">
              <button type="button" class="btn" (click)="showAll()">Show all</button></app-empty>
          } @else {
            <div class="scroll"><table>
              <thead><tr>
                @if (s.canEdit()) { <th scope="col" class="tickcell"><input type="checkbox" aria-label="Select all" [checked]="allChecked()" [indeterminate]="!!checked().size && !allChecked()" (change)="checkAll()"></th> }
                @for (h of heads; track h.label) {
                  @if (h.key; as k) {
                    <th scope="col" [attr.aria-sort]="s.sort()?.key === k ? (s.sort()!.desc ? 'descending' : 'ascending') : null">
                      <button type="button" class="sort" [class.desc]="s.sort()?.desc" (click)="s.toggleSort(k)">{{ h.label }}<app-icon name="chevron" /></button></th>
                  } @else { <th scope="col">{{ h.label }}</th> }
                }
                <th scope="col"><span class="sr">Flags and actions</span></th></tr></thead>
              <tbody>@for (m of s.rows(); track m.target_column) {
                <tr class="pick" [class.on]="s.selected() === m.target_column" (click)="s.select(m.target_column)">
                  @if (s.canEdit()) { <td class="tickcell" (click)="$event.stopPropagation()"><input type="checkbox" [attr.aria-label]="'Select ' + m.target_column" [checked]="checked().has(m.target_column)" (change)="check(m.target_column)"></td> }
                  <td><button type="button" class="rowbtn" [id]="'row-' + m.target_column" [attr.aria-expanded]="s.selected() === m.target_column">{{ m.target_column }}</button></td>
                  <td class="mono">@if (m.source_columns.length) { {{ m.source_columns.join(', ') }} } @else { <span class="muted" title="No source column">—</span> }</td>
                  <td><app-rule [type]="m.rule_type" /></td>
                  <td><app-confidence [value]="m.confidence" /></td>
                  <td><span class="row"><app-status [status]="m.status" />@if (m.reviewer_decision === 'edit') { <app-icon class="muted" name="edit" title="Edited by a reviewer" /> }</span></td>
                  <td><span class="row">
                    @if (m.pii) { <span class="flag c-pii" title="Personal data"><app-icon name="shield" /><span class="sr">Personal data</span></span> }
                    @if (m.warnings.length) { <span class="flag c-warn" [title]="m.warnings.join(' ')"><app-icon name="warn" /><span class="sr">Warning</span></span> }
                    @if (m.joins.length) { <span class="muted" [title]="m.joins.join(' ')"><app-icon name="join" /><span class="sr">Join</span></span> }
                    @if (s.canEdit() && (open(m) || m.status === 'recommended')) {
                      <span class="quick" (click)="$event.stopPropagation()">
                        @if (can(m)) { <button type="button" class="btn quiet icon sm c-ok" [attr.aria-label]="'Approve ' + m.target_column" title="Approve" (click)="one(m.target_column, true)"><app-icon name="check" /></button> }
                        @else { <button type="button" class="btn quiet icon sm" [attr.aria-label]="'Write a rule for ' + m.target_column" title="Write a rule" (click)="s.select(m.target_column)"><app-icon name="edit" /></button> }
                        <button type="button" class="btn quiet icon sm c-bad" [attr.aria-label]="'Reject ' + m.target_column" title="Reject" (click)="one(m.target_column, false)"><app-icon name="close" /></button>
                      </span>
                    }
                  </span></td>
                </tr>
              }</tbody>
            </table></div>
          }
        </section>
        <app-mapping-detail />
      </div>
    }
  </div>`,
})
export class MapComponent {
  readonly s = inject(StudioStore);
  readonly tiles = computed<Tile[]>(() => {
    const c = this.s.counts();
    return [
      { id: 'all', n: c.total, label: 'Target columns', icon: 'columns', tone: 'c-acc', tip: 'Show all' },
      { id: 'recommended', n: c.recommended, label: 'Recommended', icon: 'check', tone: 'c-ok', tip: 'The agent is confident' },
      { id: 'review', n: c.review, label: 'Review', icon: 'warn', tone: 'c-warn', tip: 'Needs a person to check' },
      { id: 'gap', n: c.gap, label: 'Gap', icon: 'gap', tone: 'c-bad', tip: 'No source found' },
      { id: 'unused', n: c.unused, label: 'Unused source', icon: 'unused', tone: 'c-mute', tip: 'Source columns that are not loaded' },
    ];
  });
  /** Share of columns in each state. */
  readonly mix = computed(() => {
    const n = (...st: Status[]) => this.s.mappings().filter(m => st.includes(m.status)).length;
    return [{ label: 'approved', tone: 'c-acc', n: n('approved') }, { label: 'recommended', tone: 'c-ok', n: n('recommended') },
      { label: 'to review', tone: 'c-warn', n: n('review') }, { label: 'without a source', tone: 'c-bad', n: n('gap') },
      { label: 'rejected', tone: 'c-mute', n: n('rejected') }].filter(x => x.n);
  });
  readonly unused = computed(() => {
    const profiles = new Map(Object.entries(this.s.spec()?.source_profile ?? {}));
    return this.s.unused().map(name => ({ name, type: profiles.get(name)?.data_type, pii: profiles.get(name)?.pii_class }));
  });
  readonly open = isOpen;
  readonly can = canApprove;
  readonly heads: { label: string; key?: SortKey }[] = [{ label: 'Target', key: 'target' }, { label: 'Source', key: 'source' },
    { label: 'Rule' }, { label: 'Confidence', key: 'confidence' }, { label: 'Status', key: 'status' }];

  /** Ticked rows; cleared when the filter or search changes, so a hidden row is never approved. */
  readonly none: ReadonlySet<string> = new Set();
  readonly checked = linkedSignal<unknown, ReadonlySet<string>>({
    source: () => [this.s.filter(), this.s.query(), this.s.job()], computation: () => this.none });
  readonly allChecked = computed(() => this.s.rows().length > 0 && this.s.rows().every(m => this.checked().has(m.target_column)));
  check(column: string): void {
    const next = new Set(this.checked());
    if (!next.delete(column)) next.add(column);
    this.checked.set(next);
  }
  checkAll(): void { this.checked.set(this.allChecked() ? this.none : new Set(this.s.rows().map(m => m.target_column))); }
  bulk(approve: boolean): void { this.s.decideMany(new Set(this.checked()), approve); this.checked.set(this.none); }
  one(column: string, approve: boolean): void {
    this.s.decideMany(new Set([column]), approve);
    if (this.checked().has(column)) this.check(column);
  }
  pick(id: MapFilter): void {
    const next = this.s.filter() === id ? 'all' : id;
    this.showAll();
    this.s.filter.set(next);
  }
  showAll(): void { this.s.view.set('table'); this.s.filter.set('all'); this.s.query.set(''); }
  next(): void { this.s.openNext(); }
}
