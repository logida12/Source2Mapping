import { ChangeDetectionStrategy, Component, inject } from '@angular/core';
import { StudioStore } from '../core/studio.store';
import { EmptyComponent } from '../shared/empty.component';
import { IconComponent } from '../shared/icon.component';

/** Library: saved mappings. */
@Component({
  selector: 'app-library',
  imports: [EmptyComponent, IconComponent],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
  <div class="page">
    <div class="pagehead"><h1>Library @if (s.library().length) { <span class="chip c-acc">{{ s.library().length }}</span> }</h1>
      @if (s.unsaved().length && s.canEdit()) {
        <button type="button" class="btn primary" title="Save this job's approved mappings" [disabled]="!!s.busy()" (click)="s.saveLibrary()"><app-icon name="save" />Save {{ s.unsaved().length }}</button>
      }
    </div>
    <section class="card clip">
      @if (s.library().length) {
        <div class="scroll"><table>
          <thead><tr><th scope="col">Source</th><th scope="col">Target</th><th scope="col">Rule</th><th scope="col">Project</th></tr></thead>
          <tbody>@for (e of s.library(); track $index) {
            <tr><td class="mono">{{ e.source_column }}</td><td class="mono">{{ e.target_column }}</td><td class="mono sql wide">{{ e.rule }}</td><td class="small muted">{{ e.project }}</td></tr>
          }</tbody></table></div>
      } @else if (s.libraryLoading()) {
        <div class="card pad stack" role="status" aria-label="Loading">@for (w of [80, 60, 70]; track w) { <div class="skel" [style.width.%]="w"></div> }</div>
      } @else {
        <app-empty icon="library" heading="Nothing saved" [text]="s.unsaved().length ? 'Save the approved mappings from this job.' : 'Approved mappings can be saved here.'" />
      }
    </section>
  </div>`,
})
export class LibraryComponent {
  readonly s = inject(StudioStore);
}
