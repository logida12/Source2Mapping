import { ChangeDetectionStrategy, Component, computed, inject } from '@angular/core';
import { MapFilter, StudioStore } from '../core/studio.store';
import { ConfidenceComponent } from '../shared/confidence.component';
import { EmptyComponent } from '../shared/empty.component';
import { IconComponent, IconName } from '../shared/icon.component';
import { MappingDetailComponent } from '../shared/mapping-detail.component';
import { RuleComponent } from '../shared/rule.component';
import { StatusComponent } from '../shared/status.component';
import { ViewToggleComponent } from '../shared/view-toggle.component';
import { LineageComponent } from './lineage.component';
import { StmDocumentComponent } from './stm-document.component';

interface Tile { id: MapFilter; n: number; label: string; icon: IconName; tone: string; tip: string; }

/** Map: summary tiles, mappings and the detail drawer. */
@Component({
  selector: 'app-map',
  imports: [ConfidenceComponent, EmptyComponent, IconComponent, MappingDetailComponent, RuleComponent, StatusComponent,
    ViewToggleComponent, LineageComponent, StmDocumentComponent],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
  <div class="page">
    <div class="pagehead"><h1>Map</h1>
      @if (s.spec()) {
        <button type="button" class="btn quiet" title="Download the mapping as CSV" (click)="s.exportCsv()"><app-icon name="download" />Export</button>
        @if (s.counts().recommended) {
          <button type="button" class="btn primary" title="Approve every recommended mapping" (click)="s.approveAll()"><app-icon name="check" />Approve all {{ s.counts().recommended }}</button>
        } @else if (s.counts().open) {
          <button type="button" class="btn primary" title="Open the next mapping that needs you" (click)="next()">Next open<app-icon name="arrow" /></button>
        } @else {
          <button type="button" class="btn primary" (click)="s.go('transform')">Transform<app-icon name="arrow" /></button>
        }
      }
    </div>
    @if (!s.spec()) {
      <div class="card"><app-empty icon="map" heading="No mappings yet" text="Run a job to see suggestions here.">
        <button type="button" class="btn primary" (click)="s.go('discover')">New job</button></app-empty></div>
    } @else {
      <div class="tiles" role="group" aria-label="Filter mappings">
        @for (t of tiles(); track t.id) {
          <button type="button" class="tile {{ t.tone }}" [attr.aria-pressed]="s.filter() === t.id" [title]="t.tip" (click)="pick(t.id)">
            <span class="ti"><app-icon [name]="t.icon" /></span><b>{{ t.n }}</b><span>{{ t.label }}</span></button>
        }
      </div>
      <div class="progress c-acc" title="Mappings approved or rejected">
        <span class="bar" role="progressbar" aria-label="Decided" aria-valuemin="0" [attr.aria-valuemax]="s.counts().total" [attr.aria-valuenow]="s.counts().decided">
          <i [style.width.%]="100 * s.counts().decided / s.counts().total"></i></span>
        <span class="num">{{ s.counts().decided }} / {{ s.counts().total }} decided</span>
      </div>

      <div class="split" [class.open]="s.current()">
        <section class="card clip">
          <div class="cardhead"><app-view-toggle /><span class="grow"></span>
            @if (s.view() === 'table' && s.filter() !== 'unused') {
              <div class="search"><app-icon name="search" /><input class="input" type="search" placeholder="Search" aria-label="Search mappings"
                [value]="s.query()" (input)="s.query.set($any($event.target).value)"></div>
            }
          </div>
          @if (s.view() === 'lineage') { <app-lineage /> }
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
              <thead><tr><th scope="col">Target</th><th scope="col">Source</th><th scope="col">Rule</th>
                <th scope="col">Confidence</th><th scope="col">Status</th><th scope="col"><span class="sr">Flags</span></th></tr></thead>
              <tbody>@for (m of s.rows(); track m.target_column) {
                <tr class="pick" [class.on]="s.selected() === m.target_column" (click)="s.selected.set(m.target_column)">
                  <td><button type="button" class="rowbtn" [id]="'row-' + m.target_column" [attr.aria-expanded]="s.selected() === m.target_column">{{ m.target_column }}</button></td>
                  <td class="mono">@if (m.source_columns.length) { {{ m.source_columns.join(', ') }} } @else { <span class="muted" title="No source column">—</span> }</td>
                  <td><app-rule [type]="m.rule_type" /></td>
                  <td><app-confidence [value]="m.confidence" /></td>
                  <td><app-status [status]="m.status" /></td>
                  <td><span class="row">
                    @if (m.pii) { <span class="flag c-pii" title="Personal data"><app-icon name="shield" /><span class="sr">Personal data</span></span> }
                    @if (m.warnings.length) { <span class="flag c-warn" [title]="m.warnings.join(' ')"><app-icon name="warn" /><span class="sr">Warning</span></span> }
                    @if (m.joins.length) { <span class="muted" [title]="m.joins.join(' ')"><app-icon name="join" /><span class="sr">Join</span></span> }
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
  readonly unused = computed(() => {
    const spec = this.s.spec();
    const profiles = new Map(Object.entries(spec?.source_profile ?? {}));
    return (spec?.unused_source_columns ?? []).map(name => ({ name, type: profiles.get(name)?.data_type, pii: profiles.get(name)?.pii_class }));
  });
  pick(id: MapFilter): void {
    const next = this.s.filter() === id ? 'all' : id;
    this.showAll();
    this.s.filter.set(next);
  }
  showAll(): void { this.s.view.set('table'); this.s.filter.set('all'); this.s.query.set(''); }
  next(): void { this.showAll(); this.s.selected.set(this.s.rows()[0].target_column); }
}
