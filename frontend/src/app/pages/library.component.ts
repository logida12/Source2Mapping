import { Component, inject } from '@angular/core';
import { StudioStore } from '../core/studio.store';

/** Knowledge Library: saved mappings used as evidence */
@Component({
  selector: 'app-library',
  standalone: true,
  template: `<section class="panel"><h2>Knowledge Library: saved mappings used as evidence</h2><!-- TODO --></section>`,
})
export class LibraryComponent {
  readonly s = inject(StudioStore);
}
