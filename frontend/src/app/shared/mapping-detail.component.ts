import { Component, inject } from '@angular/core';
import { StudioStore } from '../core/studio.store';

/** Mapping detail: rationale, signals, alternatives */
@Component({
  selector: 'app-mapping-detail',
  standalone: true,
  template: `<section class="panel"><h2>Mapping detail: rationale, signals, alternatives</h2><!-- TODO --></section>`,
})
export class MappingDetailComponent {
  readonly s = inject(StudioStore);
}
