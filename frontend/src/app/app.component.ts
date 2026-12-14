import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { ENVS, Stage, StudioStore } from './core/studio.store';
import { ApiPageComponent } from './pages/api-page.component';
import { DeployComponent } from './pages/deploy.component';
import { DiscoverComponent } from './pages/discover.component';
import { HistoryComponent } from './pages/history.component';
import { JobsComponent } from './pages/jobs.component';
import { LibraryComponent } from './pages/library.component';
import { MapComponent } from './pages/map.component';
import { TransformComponent } from './pages/transform.component';
import { UsersComponent } from './pages/users.component';
import { ValidateComponent } from './pages/validate.component';
import { AccountMenuComponent } from './shared/account-menu.component';
import { IconComponent, IconName } from './shared/icon.component';
import { ThemeSwitcherComponent } from './shared/theme-switcher.component';

function localStorageGet(key: string): string | null { try { return localStorage.getItem(key); } catch { return null; } }

interface NavItem { id: Stage; label: string; icon: IconName; }

@Component({
  selector: 'app-shell',
  imports: [JobsComponent, DiscoverComponent, MapComponent, TransformComponent, ValidateComponent, DeployComponent, LibraryComponent,
    HistoryComponent, UsersComponent, ApiPageComponent, AccountMenuComponent, IconComponent, ThemeSwitcherComponent],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <a class="skip" href="#main" (click)="$event.preventDefault(); main.focus()">Skip to content</a>
    <div class="shell" [class.mini]="mini()">
      <nav class="sidebar" aria-label="Main">
        <div class="brand"><span class="mark"><app-icon name="logo" /></span><span class="lbl"><b>RAINAI</b><small>Data Mapping Studio</small></span></div>
        <button type="button" class="nav" [attr.aria-current]="s.stage() === 'jobs' ? 'page' : null" aria-label="Jobs" title="Jobs" (click)="s.go('jobs')">
          <span class="ico"><app-icon name="jobs" /></span><span class="lbl"><b>Jobs</b></span>
          @if (s.jobs().length) { <span class="n">{{ s.jobs().length }}</span> }</button>

        <h2 class="group"><span class="lbl">Workflow</span></h2>
        <ol class="steps">
          @for (i of steps; track i.id; let n = $index) {
            @let on = s.stage() === i.id;
            <li [class.reached]="s.done()[i.id] || on">
              <button type="button" class="nav" [class.done]="s.done()[i.id]" [attr.aria-current]="on ? 'step' : null"
                [attr.aria-label]="(n + 1) + '. ' + i.label + ', ' + notes()[i.id]" [title]="i.label" (click)="s.go(i.id)">
                <span class="ico"><app-icon [name]="i.icon" />
                  @if (s.done()[i.id]) { <span class="tick"><app-icon name="check" /></span> }</span>
                <span class="lbl"><b>{{ i.label }}</b><small>{{ notes()[i.id] }}</small></span>
                @if (i.id === 'map' && s.counts().open) { <span class="badge">{{ s.counts().open }}</span> }
              </button>
            </li>
          }
        </ol>

        <h2 class="group"><span class="lbl">Resources</span></h2>
        <ul>
          @for (i of extras(); track i.id) {
            <li><button type="button" class="nav" [attr.aria-current]="s.stage() === i.id ? 'page' : null"
              [attr.aria-label]="i.label" [title]="i.label" (click)="s.go(i.id)">
              <span class="ico"><app-icon [name]="i.icon" /></span><span class="lbl"><b>{{ i.label }}</b></span>
              @if (i.id === 'library' && s.library().length) { <span class="n">{{ s.library().length }}</span> }</button></li>
          }
        </ul>
        @if (!narrow()) {
          <button type="button" class="nav fold" [attr.aria-expanded]="!mini()" [attr.aria-label]="mini() ? 'Expand menu' : 'Collapse menu'" [title]="mini() ? 'Expand menu' : 'Collapse menu'" (click)="fold()">
            <span class="ico"><app-icon name="rail" /></span><span class="lbl">Collapse</span></button>
        }
      </nav>

      <div class="body">
      <header class="topbar">
        <div class="crumbs">
          @if (s.spec(); as x) {
            <button type="button" class="crumb" (click)="s.go('jobs')">Jobs</button><app-icon class="muted" name="next" />
            <button type="button" class="crumb flow mono" [title]="x.source_table + ' to ' + x.target_table" (click)="s.go('discover')"><span>{{ x.source_table }}{{ s.joins().length ? ' +' + s.joins().length : '' }}</span><app-icon name="arrow" /><span>{{ x.target_table }}</span></button>
            @if (s.job()) { <span class="id mono muted">{{ s.job() }}</span> }
          } @else { <span class="muted">No job open</span> }
        </div>
        <span class="sr" role="status">{{ status().label }}</span>
        <button type="button" class="jobpill" [title]="s.spec() ? 'Go to the next step' : 'Go to jobs'" (click)="resume()"><i class="dot {{ status().tone }}"></i>{{ status().label }}</button>
        <app-theme-switcher />
        <app-account-menu />
      </header>

      <main #main id="main" tabindex="-1">
        @switch (s.stage()) {
          @case ('jobs') { <app-jobs /> }
          @case ('discover') { <app-discover /> }
          @case ('map') { <app-map /> }
          @case ('transform') { <app-transform /> }
          @case ('validate') { <app-validate /> }
          @case ('deploy') { <app-deploy /> }
          @case ('library') { <app-library /> }
          @case ('history') { <app-history /> }
          @case ('users') { @if (s.auth.can('admin')) { <app-users /> } }
          @case ('api') { <app-api-page /> }
        }
      </main>
      </div>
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
  readonly extras = computed<NavItem[]>(() => [
    { id: 'library', label: 'Library', icon: 'library' },
    ...(this.s.api.live ? [{ id: 'history', label: 'History', icon: 'clock' } as const] : []),
    ...(this.s.api.live && this.s.auth.can('admin') ? [{ id: 'users', label: 'Users', icon: 'users' } as const] : []),
    { id: 'api', label: 'API', icon: 'api' },
  ]);
  /** Where each step stands, shown under its name. */
  readonly notes = computed<Partial<Record<Stage, string>>>(() => {
    const s = this.s, c = s.counts(), spec = s.spec(), checks = s.checks();
    if (!spec) return { discover: 'Add your files', map: 'Match columns', transform: 'Generate SQL', validate: 'Run checks', deploy: 'Release' };
    return {
      discover: `${Object.keys(spec.source_profile ?? {}).length} source columns`,
      map: c.open ? `${c.open} to review` : 'All reviewed',
      transform: !s.sql() ? 'Not generated' : s.problems().length ? 'SQL has errors' : 'SQL ready',
      validate: !checks ? 'Not run' : s.failed() ? `${s.failed()} failed` : s.testLoad()?.tested ? 'Passed' : 'Load not tested',
      deploy: s.deployed().size ? ENVS.filter(e => s.deployed().has(e)).join(', ') + (s.runs().some(r => r.simulated) ? ' (simulated)' : '') : 'Not deployed',
    };
  });

  /** The menu shrinks to icons on small screens, or when the user collapses it. */
  private readonly small = matchMedia('(max-width: 960px)');
  readonly narrow = signal(this.small.matches);
  readonly folded = signal(localStorageGet('rainai-menu') === 'mini');
  readonly mini = computed(() => this.narrow() || this.folded());
  constructor() { this.small.addEventListener('change', e => this.narrow.set(e.matches)); }
  fold(): void {
    this.folded.update(x => !x);
    try { localStorage.setItem('rainai-menu', this.folded() ? 'mini' : 'full'); } catch { /* storage blocked: lasts this visit */ }
  }

  /** Jump to whatever needs doing next. */
  resume(): void {
    if (!this.s.spec()) { this.s.go('jobs'); return; }
    if (this.s.counts().open) { this.s.openNext(); return; }
    this.s.go(this.steps.find(i => !this.s.done()[i.id])?.id ?? 'deploy');
  }
  readonly status = computed(() => {
    const s = this.s;
    if (!s.api.live || !s.api.online()) return { label: 'Offline', tone: 'c-bad' };
    if (s.busy()) return { label: 'Working…', tone: 'c-warn' };
    if (!s.spec()) return { label: 'Connected', tone: 'c-ok' };
    if (s.counts().open) return { label: `${s.counts().open} to review`, tone: 'c-warn' };
    return { label: s.sql() ? 'Generated' : 'Reviewed', tone: 'c-ok' };
  });
}
