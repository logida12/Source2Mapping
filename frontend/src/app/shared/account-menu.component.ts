import { ChangeDetectionStrategy, Component, ElementRef, computed, inject, signal, viewChild } from '@angular/core';
import { AuthStore, roleLabel } from '../core/auth.store';
import { StudioStore } from '../core/studio.store';
import { IconComponent } from './icon.component';
import { PasswordFieldComponent } from './password-field.component';

export const initials = (name: string) => name.split(/\s+/).filter(Boolean).map(w => w[0]).filter((_, i, a) => i === 0 || i === a.length - 1).join('').toUpperCase();

/** The signed-in user, with a menu to change the password or sign out. */
@Component({
  selector: 'app-account-menu',
  imports: [IconComponent, PasswordFieldComponent],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `@if (auth.user(); as u) {
    <button type="button" class="avatar" popovertarget="account" [attr.aria-label]="'Account: ' + u.name" [title]="u.name">{{ short() }}</button>
    <div #menu id="account" popover class="card menu">
      <div class="who"><span class="avatar" aria-hidden="true">{{ short() }}</span><span><b>{{ u.name }}</b><small class="muted">{{ u.username }} · {{ role() }}</small></span></div>
      <button type="button" class="btn quiet" (click)="open()"><app-icon name="key" />Change password</button>
      <button type="button" class="btn quiet" (click)="auth.logout()"><app-icon name="exit" />Sign out</button>
    </div>
    <dialog #box class="card" aria-labelledby="pw-title" (close)="shown.set(false)">
      @if (shown()) {
        <form class="stack" (submit)="save($event)">
          <h2 id="pw-title">Change password</h2>
          @if (error(); as e) { <div class="banner c-bad" role="alert"><app-icon name="gap" />{{ e }}</div> }
          <app-password-field name="current" label="Current password" />
          <app-password-field name="password" label="New password" hint="At least 12 characters. Other devices are signed out." fresh />
          <app-password-field name="again" label="Repeat the new password" fresh />
          <div class="row"><button class="btn primary" [disabled]="busy()">Save</button>
            <button type="button" class="btn quiet" (click)="box.close()">Cancel</button></div>
        </form>
      }
    </dialog>
  }`,
})
export class AccountMenuComponent {
  readonly auth = inject(AuthStore);
  private readonly s = inject(StudioStore);
  private readonly menu = viewChild<ElementRef<HTMLElement>>('menu');
  private readonly box = viewChild<ElementRef<HTMLDialogElement>>('box');
  readonly short = computed(() => initials(this.auth.user()?.name ?? ''));
  readonly role = computed(() => { const u = this.auth.user(); return u ? roleLabel(u.role) : ''; });
  readonly shown = signal(false);
  readonly busy = signal(false);
  readonly error = signal('');

  open(): void {
    this.menu()?.nativeElement.hidePopover();
    this.error.set(''); this.shown.set(true);
    this.box()?.nativeElement.showModal();
  }
  async save(e: Event): Promise<void> {
    e.preventDefault();
    const data = new FormData(e.target as HTMLFormElement), v = (k: string) => String(data.get(k) ?? '');
    if (v('password') !== v('again')) { this.error.set('The two new passwords are different.'); return; }
    this.busy.set(true); this.error.set('');
    try {
      await this.auth.changePassword(v('current'), v('password'));
      this.box()?.nativeElement.close();
      this.s.notify('Password changed');
    } catch (err) { this.error.set((err as Error).message); } finally { this.busy.set(false); }
  }
}
