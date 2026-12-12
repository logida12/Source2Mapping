import { Component, inject } from '@angular/core';
import { StudioStore } from '../core/studio.store';

/** Validate: test load and reconciliation */
@Component({
  selector: 'app-validate',
  standalone: true,
  template: `<section class="panel"><h2>Validate: test load and reconciliation</h2><!-- TODO --></section>`,
})
export class ValidateComponent {
  readonly s = inject(StudioStore);
}
