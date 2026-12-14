import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { AuthStore } from '../core/auth.store';
import { IconComponent } from '../shared/icon.component';
import { PasswordFieldComponent } from '../shared/password-field.component';
import { ThemeSwitcherComponent } from '../shared/theme-switcher.component';

const TEXT = {
  login: { title: 'Sign in', sub: '', button: 'Sign in' },
  setup: { title: 'Create the admin account', sub: 'You are the first person here. This account adds everyone else.', button: 'Create account' },
  change: { title: 'Choose a new password', sub: 'You signed in with a temporary one.', button: 'Save and continue' },
};
const SOURCES = ['CUST_ID', 'FNAME', 'DOB', 'SSN_NO', 'ACCT_BAL'];
const TARGETS = ['CUSTOMER_ID', 'BIRTH_DATE', 'FIRST_NAME', 'ACCOUNT_BALANCE', 'MASKED_SSN'];
const LINKS = [[0, 0], [1, 2], [2, 1], [3, 4], [4, 3]];
const y = (i: number) => 24 + i * 56;

/** Sign in, create the first admin, or replace a temporary password. */
@Component({
  selector: 'app-login',
  imports: [IconComponent, PasswordFieldComponent, ThemeSwitcherComponent],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
  <div class="login">
    <section class="pitch">
      <div class="brand"><span class="mark"><app-icon name="logo" /></span><span><b>RAINAI</b><small>Data Mapping Studio</small></span></div>
      <svg viewBox="0 0 520 272" aria-hidden="true">
        @for (l of links; track $index) { <path class="flowline" [attr.d]="l" /><path class="pulse" [attr.d]="l" pathLength="100" [style.animation-delay.s]="$index * .9" /> }
        @for (n of sources; track n) { <g [attr.transform]="'translate(0 ' + (4 + $index * 56) + ')'"><rect width="150" height="40" rx="6" /><text x="14" y="25">{{ n }}</text></g> }
        @for (n of targets; track n) { <g [attr.transform]="'translate(350 ' + (4 + $index * 56) + ')'"><rect width="170" height="40" rx="6" /><text x="14" y="25">{{ n }}</text></g> }
      </svg>
      <p>Every column mapped, tested and signed by a person.</p>
    </section>

    <main class="signin">
      <div class="row"><span class="mark only"><app-icon name="logo" /></span><span class="grow"></span><app-theme-switcher /></div>
      @if (auth.state() === 'offline') {
        <div class="stack"><h1>The server cannot be reached</h1><p class="muted">Check that the app is running.</p>
          <div><button type="button" class="btn primary" (click)="auth.check()"><app-icon name="refresh" />Try again</button></div></div>
      } @else {
        <form class="stack" (submit)="submit($event)">
          <div><h1>{{ text().title }}</h1>@if (text().sub) { <p class="muted">{{ text().sub }}</p> }</div>
          @if (auth.expired() && mode() === 'login' && !error()) { <div class="banner c-acc" role="status"><app-icon name="clock" />Your session ended. Sign in to carry on where you were.</div> }
          @if (auth.created() && !error()) { <div class="banner c-ok" role="status"><app-icon name="check" />Account created. Sign in to continue.</div> }
          @if (error(); as e) { <div class="banner c-bad" role="alert"><app-icon name="gap" />{{ e }}</div> }

          @if (mode() === 'setup') {
            <label class="field">Your name <input class="input" name="name" autocomplete="name" required maxlength="80"></label>
          }
          @if (mode() !== 'change') {
            <label class="field">Username <input class="input" name="username" autocomplete="username" autocapitalize="none" spellcheck="false" required maxlength="64"
              [attr.pattern]="mode() === 'setup' ? '[A-Za-z0-9][A-Za-z0-9._@\\\\-]+' : null" title="Letters, numbers and . _ @ -"></label>
          } @else { <app-password-field name="current" label="Temporary password" /> }
          @if (mode() === 'login') { <app-password-field name="password" label="Password" /> }
          @else {
            <app-password-field name="password" label="New password" hint="At least 12 characters. A few unrelated words work well." fresh />
            <app-password-field name="again" label="Repeat the new password" fresh />
          }
          <button class="btn primary big" [disabled]="busy()">@if (busy()) { <span class="spin"></span> }{{ text().button }}</button>
          @if (mode() === 'login' && !auth.setup()) { <p class="small muted">Forgot your password? An admin can give you a new one.</p> }
          @if (mode() === 'login' && auth.setup()) {
            <div class="first"><span class="muted">No accounts yet</span><button type="button" class="btn" (click)="create(true)">Create the admin account</button></div> }
          @if (mode() === 'setup') { <button type="button" class="btn quiet" (click)="create(false)">Back to sign in</button> }
          @if (mode() === 'change') { <button type="button" class="btn quiet" (click)="auth.logout()">Sign out</button> }
        </form>
      }
      <span></span>
    </main>
  </div>`,
})
export class LoginComponent {
  readonly auth = inject(AuthStore);
  readonly sources = SOURCES;
  readonly targets = TARGETS;
  readonly links = LINKS.map(([a, b]) => `M150 ${y(a)}C250 ${y(a)} 250 ${y(b)} 350 ${y(b)}`);
  readonly busy = signal(false);
  readonly error = signal('');
  readonly mode = computed(() => { const s = this.auth.state(); return s === 'setup' || s === 'change' ? s : 'login'; });
  readonly text = computed(() => TEXT[this.mode()]);

  create(on: boolean): void { this.error.set(''); this.auth.creating.set(on); }

  async submit(e: Event): Promise<void> {
    e.preventDefault();
    const form = e.target as HTMLFormElement, data = new FormData(form), v = (k: string) => String(data.get(k) ?? '');
    const mode = this.mode();
    if (mode !== 'login' && v('password') !== v('again')) { this.error.set('The two new passwords are different.'); return; }
    this.busy.set(true); this.error.set('');
    try {
      if (mode === 'login') await this.auth.login(v('username'), v('password'));
      else if (mode === 'setup') await this.auth.createAdmin(v('username'), v('name'), v('password'));
      else await this.auth.changePassword(v('current'), v('password'));
    } catch (err) {
      this.error.set((err as Error).message);
      form.querySelector<HTMLInputElement>('input[name=password]')?.select();
    } finally { this.busy.set(false); }
  }
}
