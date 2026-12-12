import { ChangeDetectionStrategy, Component, inject } from '@angular/core';
import { THEMES, ThemeService } from '../core/theme.service';

/** Three color dots, one per theme. */
@Component({
  selector: 'app-theme-switcher',
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `<div class="themes" role="group" aria-label="Color theme">
    @for (o of themes; track o.id) {
      <button type="button" [attr.aria-pressed]="t.theme() === o.id" [attr.aria-label]="o.label"
        [title]="o.label" (click)="t.set(o.id)"><i [style.background]="'var(--dot-' + o.id + ')'"></i></button>
    }</div>`,
})
export class ThemeSwitcherComponent {
  readonly t = inject(ThemeService);
  readonly themes = THEMES;
}
