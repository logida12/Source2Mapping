import { Component, inject } from '@angular/core';
import { StudioStore } from '../core/studio.store';

/** Result panel */
@Component({
  selector: 'app-result',
  standalone: true,
  template: `<section class="panel"><h2>Result panel</h2><!-- TODO --></section>`,
})
export class ResultComponent {
  readonly s = inject(StudioStore);
}
