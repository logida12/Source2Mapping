import { ChangeDetectionStrategy, Component, input } from '@angular/core';
import { Preview } from '../core/studio.store';

/** First rows of a loaded table. */
@Component({
  selector: 'app-preview-table',
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `<div class="scroll"><table>
    <thead><tr>@for (c of data().columns; track c) { <th scope="col">{{ c }}</th> }</tr></thead>
    <tbody>@for (r of data().rows; track $index) {
      <tr>@for (c of data().columns; track c) { <td class="mono">{{ r[c] ?? 'NULL' }}</td> }</tr>
    }</tbody></table></div>`,
})
export class PreviewTableComponent {
  readonly data = input.required<Preview>();
}
