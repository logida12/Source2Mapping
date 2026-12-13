import { ChangeDetectionStrategy, Component, input } from '@angular/core';
import { ColumnProfile } from '../models/spec';

/** What the data in one source column looks like. */
@Component({
  selector: 'app-profile',
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `@let d = p();
  <div class="profile">
    @if (d.rows_profiled) { <div class="facts">
      <span>Empty <b>{{ d.null_pct }}%</b></span><span>Distinct <b>{{ d.distinct_pct }}%</b></span>
      @if (d.max_length != null) { <span>Longest <b>{{ d.max_length }}</b></span> }
      @if (d.min != null) { <span>Min <b class="mono">{{ d.min }}</b></span> }
      @if (d.max != null) { <span>Max <b class="mono">{{ d.max }}</b></span> }
    </div> } @else { <span class="small muted">No sample rows. Add some to a new job to see the data.</span> }
    @if (d.patterns.length) {
      <div class="signals c-acc">@for (x of d.patterns; track x.pattern) {
        <span>{{ x.pattern }}</span><span class="bar"><i [style.width.%]="x.pct"></i></span><span class="num mono">{{ x.pct }}%</span>
      }</div>
    }
    @if (d.distinct_codes?.length) {
      <div class="row wrap">@for (c of d.distinct_codes; track c) { <span class="chip sq mono">{{ c }}</span> }</div>
    }
  </div>`,
})
export class ProfileComponent {
  readonly p = input.required<ColumnProfile>();
}
