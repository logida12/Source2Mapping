import { Component, inject } from '@angular/core';
import { StudioStore } from '../core/studio.store';

/** Status chip */
@Component({
  selector: 'app-status',
  standalone: true,
  template: `<section class="panel"><h2>Status chip</h2><!-- TODO --></section>`,
})
export class StatusComponent {
  readonly s = inject(StudioStore);
}
