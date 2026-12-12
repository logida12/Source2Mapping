import { Component, inject } from '@angular/core';
import { StudioStore } from '../core/studio.store';

/** STM document export */
@Component({
  selector: 'app-stm-document',
  standalone: true,
  template: `<section class="panel"><h2>STM document export</h2><!-- TODO --></section>`,
})
export class StmDocumentComponent {
  readonly s = inject(StudioStore);
}
