import { ChangeDetectionStrategy, Component, computed, inject } from '@angular/core';
import { Stage, StudioStore } from './core/studio.store';
import { ApiPageComponent } from './pages/api-page.component';
import { DeployComponent } from './pages/deploy.component';
import { DiscoverComponent } from './pages/discover.component';
import { LibraryComponent } from './pages/library.component';
import { MapComponent } from './pages/map.component';
import { TransformComponent } from './pages/transform.component';
import { ValidateComponent } from './pages/validate.component';
import { IconComponent, IconName } from './shared/icon.component';
import { ThemeSwitcherComponent } from './shared/theme-switcher.component';

interface NavItem { id: Stage; label: string; icon: IconName; }

@Component({
  selector: 'app-root',
  imports: [DiscoverComponent, MapComponent, TransformComponent, ValidateComponent, DeployComponent, LibraryComponent,
    ApiPageComponent, IconComponent, ThemeSwitcherComponent],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <a class="skip" href="#main" (click)="$event.preventDefault(); main.focus()">Skip to content</a>
    <header class="topbar">
      <div class="brand"><span class="mark"><app-icon name="logo" /></span><span>RAINAI <small class="muted">Data Mapping Studio</small></span></div>
      <span class="grow"></span>
      <span class="sr" role="status">{{ status().label }}</span>
      <button type="button" class="jobpill" [title]="s.spec() ? 'Go to the next step' : 'Start a job'" (click)="resume()"><i class="dot {{ status().tone }}"></i>{{ status().label }}
        @if (s.job()) { <span class="id mono muted">{{ s.job() }}</span> }</button>
      <app-theme-switcher />
    </header>

    <div class="shell">
      <nav class="sidebar" aria-label="Main">
        <ol class="steps">
          @for (i of steps; track i.id; let n = $index) {
            <li [class.reached]="s.done()[i.id] || s.stage() === i.id">
              <button type="button" class="nav" [class.done]="s.done()[i.id]" [attr.aria-current]="s.stage() === i.id ? 'step' : null"
                [attr.aria-label]="(n + 1) + '. ' + i.label + (s.done()[i.id] ? ', done' : '')" [title]="i.label" (click)="s.go(i.id)">
                <span class="ico"><app-icon [name]="i.icon" />
                  @if (s.done()[i.id]) { <span class="tick"><app-icon name="check" /></span> }</span>
                <span class="lbl grow">{{ i.label }}</span>@if (i.id === 'map' && s.counts().open) { <span class="badge" title="Mappings to review">{{ s.counts().open }}</span> } @else { <span class="n">{{ n + 1 }}</span> }
              </button>
            </li>
          }
        </ol>
        <hr>
        <ul>
          @for (i of extras; track i.id) {
            <li><button type="button" class="nav plain" [attr.aria-current]="s.stage() === i.id ? 'page' : null"
              [attr.aria-label]="i.label" [title]="i.label" (click)="s.go(i.id)">
              <span class="ico"><app-icon [name]="i.icon" /></span><span class="lbl">{{ i.label }}</span></button></li>
          }
        </ul>
      </nav>

      <main #main id="main" tabindex="-1">
        @switch (s.stage()) {
          @case ('discover') { <app-discover /> }
          @case ('map') { <app-map /> }
          @case ('transform') { <app-transform /> }
          @case ('validate') { <app-validate /> }
          @case ('deploy') { <app-deploy /> }
          @case ('library') { <app-library /> }
          @case ('api') { <app-api-page /> }
        }
      </main>
    </div>

    <div class="toasts" aria-live="polite">
      @if (s.toast(); as t) {
        <div class="toast">{{ t.text }}@if (t.undo) { <button type="button" (click)="t.undo()">Undo</button> }</div>
      }
    </div>`,
})
export class AppComponent {
  readonly s = inject(StudioStore);
  readonly steps: NavItem[] = [
    { id: 'discover', label: 'Discover', icon: 'discover' },
    { id: 'map', label: 'Map', icon: 'map' },
    { id: 'transform', label: 'Transform', icon: 'transform' },
    { id: 'validate', label: 'Validate', icon: 'validate' },
    { id: 'deploy', label: 'Deploy', icon: 'deploy' },
  ];
  readonly extras: NavItem[] = [
    { id: 'library', label: 'Library', icon: 'library' },
    { id: 'api', label: 'API', icon: 'api' },
  ];
  /** Jump to whatever needs doing next. */
  resume(): void {
    if (this.s.spec() && this.s.counts().open) { this.s.openNext(); return; }
    this.s.go(this.steps.find(i => !this.s.done()[i.id])?.id ?? 'deploy');
  }
  readonly status = computed(() => {
    const s = this.s;
    if (!s.api.live) return { label: 'Offline', tone: 'c-bad' };
    if (s.busy()) return { label: 'Working…', tone: 'c-warn' };
    if (!s.spec()) return { label: 'No job', tone: '' };
    if (s.counts().open) return { label: `${s.counts().open} to review`, tone: 'c-warn' };
    return { label: s.sql() ? 'Generated' : 'Reviewed', tone: 'c-ok' };
  });
}
