import { Component, inject } from '@angular/core';
import { StudioStore } from '../core/studio.store';

/** Discover: inputs and source profile */
@Component({
  selector: 'app-discover',
  standalone: true,
  template: `<section class="panel"><h2>Discover: inputs and source profile</h2><!-- TODO --></section>`,
})
export class DiscoverComponent {
  readonly s = inject(StudioStore);
}
