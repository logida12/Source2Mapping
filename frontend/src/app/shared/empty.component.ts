import { ChangeDetectionStrategy, Component, input } from '@angular/core';
import { IconComponent, IconName } from './icon.component';

/** Friendly empty state; put an optional button inside. */
@Component({
  selector: 'app-empty',
  imports: [IconComponent],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `<div class="empty"><span class="art"><app-icon [name]="icon()" /></span>
    <h2>{{ heading() }}</h2>@if (text()) { <p>{{ text() }}</p> }<ng-content /></div>`,
})
export class EmptyComponent {
  readonly icon = input.required<IconName>();
  readonly heading = input.required<string>();
  readonly text = input('');
}
