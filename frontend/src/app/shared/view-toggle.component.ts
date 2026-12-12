import { Component, inject } from '@angular/core';
import { StudioStore } from '../core/studio.store';

/** View toggle */
@Component({
  selector: 'app-view-toggle',
  standalone: true,
  template: `<section class="panel"><h2>View toggle</h2><!-- TODO --></section>`,
})
export class ViewToggleComponent {
  readonly s = inject(StudioStore);
}
