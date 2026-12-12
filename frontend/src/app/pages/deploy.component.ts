import { Component, inject } from '@angular/core';
import { StudioStore } from '../core/studio.store';

/** Deploy: DEV, TEST, PROD with approval */
@Component({
  selector: 'app-deploy',
  standalone: true,
  template: `<section class="panel"><h2>Deploy: DEV, TEST, PROD with approval</h2><!-- TODO --></section>`,
})
export class DeployComponent {
  readonly s = inject(StudioStore);
}
