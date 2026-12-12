import { Component, inject } from '@angular/core';
import { StudioStore } from '../core/studio.store';

/** Preview table */
@Component({
  selector: 'app-preview-table',
  standalone: true,
  template: `<section class="panel"><h2>Preview table</h2><!-- TODO --></section>`,
})
export class PreviewTableComponent {
  readonly s = inject(StudioStore);
}
