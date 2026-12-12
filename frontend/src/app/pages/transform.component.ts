import { Component, inject } from '@angular/core';
import { StudioStore } from '../core/studio.store';

/** Transform: rules and generated SQL */
@Component({
  selector: 'app-transform',
  standalone: true,
  template: `<section class="panel"><h2>Transform: rules and generated SQL</h2><!-- TODO --></section>`,
})
export class TransformComponent {
  readonly s = inject(StudioStore);
}
