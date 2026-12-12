import { Component, inject } from '@angular/core';
import { StudioStore } from '../core/studio.store';

/** Map: proposed mappings with confidence */
@Component({
  selector: 'app-map',
  standalone: true,
  template: `<section class="panel"><h2>Map: proposed mappings with confidence</h2><!-- TODO --></section>`,
})
export class MapComponent {
  readonly s = inject(StudioStore);
}
