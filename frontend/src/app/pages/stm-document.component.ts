import { ChangeDetectionStrategy, Component, inject } from '@angular/core';
import { StudioStore } from '../core/studio.store';
import { RuleComponent } from '../shared/rule.component';
import { StatusComponent } from '../shared/status.component';

/** The full source-to-target mapping on one page. */
@Component({
  selector: 'app-stm-document',
  imports: [RuleComponent, StatusComponent],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `<div class="scroll"><table>
    <thead><tr><th scope="col">Target</th><th scope="col">Source</th><th scope="col">Rule</th><th scope="col">SQL</th><th scope="col">Status</th></tr></thead>
    <tbody>@for (m of s.mappings(); track m.target_column) {
      <tr class="pick" [class.on]="s.selected() === m.target_column" (click)="s.select(m.target_column)"><td><button type="button" class="rowbtn" [id]="'row-' + m.target_column">{{ m.target_column }}</button><br><span class="mono small muted">{{ m.target_type }}</span></td>
        <td class="mono">{{ m.source_columns.join(', ') || '—' }}</td><td><app-rule [type]="m.rule_type" /></td>
        <td class="mono sql wide">{{ m.expression ?? '—' }}</td><td><app-status [status]="m.status" /></td></tr>
    }</tbody></table></div>`,
})
export class StmDocumentComponent {
  readonly s = inject(StudioStore);
}
