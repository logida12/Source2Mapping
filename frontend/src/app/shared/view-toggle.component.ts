import { ChangeDetectionStrategy, Component, computed, inject } from '@angular/core';
import { MapView, StudioStore } from '../core/studio.store';
import { IconComponent, IconName } from './icon.component';

/** Switch between the views of the Map page. */
@Component({
  selector: 'app-view-toggle',
  imports: [IconComponent],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `<div class="seg" role="group" aria-label="View">
    @for (v of views(); track v.id) {
      <button type="button" [attr.aria-pressed]="s.view() === v.id" (click)="s.view.set(v.id)">
        <app-icon [name]="v.icon" />{{ v.label }}@if (v.id === 'joins' && s.counts().joins) { <span class="badge">{{ s.counts().joins }}</span> }</button>
    }</div>`,
})
export class ViewToggleComponent {
  readonly s = inject(StudioStore);
  readonly views = computed<{ id: MapView; label: string; icon: IconName }[]>(() => [
    ...(this.s.joins().length ? [{ id: 'joins', label: 'Joins', icon: 'join' } as const] : []),
    { id: 'table', label: 'Table', icon: 'columns' },
    { id: 'lineage', label: 'Lineage', icon: 'map' },
    { id: 'document', label: 'Document', icon: 'rule' },
  ]);
}
