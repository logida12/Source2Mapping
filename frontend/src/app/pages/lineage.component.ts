import { Component, inject } from '@angular/core';
import { StudioStore } from '../core/studio.store';

/** Lineage: source to target columns */
@Component({
  selector: 'app-lineage',
  standalone: true,
  template: `<section class="panel"><h2>Lineage: source to target columns</h2><!-- TODO --></section>`,
})
export class LineageComponent {
  readonly s = inject(StudioStore);
}
