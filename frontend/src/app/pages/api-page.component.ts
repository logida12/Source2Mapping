import { Component, inject } from '@angular/core';
import { StudioStore } from '../core/studio.store';

/** API explorer */
@Component({
  selector: 'app-api-page',
  standalone: true,
  template: `<section class="panel"><h2>API explorer</h2><!-- TODO --></section>`,
})
export class ApiPageComponent {
  readonly s = inject(StudioStore);
}
