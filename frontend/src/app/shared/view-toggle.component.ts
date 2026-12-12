import { ChangeDetectionStrategy, Component, inject } from '@angular/core';
import { MapView, StudioStore } from '../core/studio.store';
import { IconComponent, IconName } from './icon.component';

/** Switch between the three views of the Map page. */
@Component({
  selector: 'app-view-toggle',
  imports: [IconComponent],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `<div class="seg" role="group" aria-label="View">
    @for (v of views; track v.id) {
      <button type="button" [attr.aria-pressed]="s.view() === v.id" (click)="s.view.set(v.id)">
        <app-icon [name]="v.icon" />{{ v.label }}</button>
    }</div>`,
})
export class ViewToggleComponent {
  readonly s = inject(StudioStore);
  readonly views: { id: MapView; label: string; icon: IconName }[] = [
    { id: 'table', label: 'Table', icon: 'columns' },
    { id: 'lineage', label: 'Lineage', icon: 'map' },
    { id: 'document', label: 'Document', icon: 'rule' },
  ];
}
