import { ChangeDetectionStrategy, Component, inject, signal } from '@angular/core';
import { ApiService } from '../core/api.service';
import { AuthStore, ROLES, Role, User } from '../core/auth.store';
import { StudioStore } from '../core/studio.store';
import { initials } from '../shared/account-menu.component';
import { IconComponent } from '../shared/icon.component';

const LETTERS = 'abcdefghijkmnpqrstuvwxyz23456789';   // 32 characters that are hard to confuse
/** Random temporary password, such as k7mf-92qd-x3ht-w8pn. */
const temporary = () => [...crypto.getRandomValues(new Uint8Array(16))].map((b, i) => (i && i % 4 === 0 ? '-' : '') + LETTERS[b % 32]).join('');

/** Users: add people, set their role and remove their access. Admins only. */
@Component({
  selector: 'app-users',
  imports: [IconComponent],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
  <div class="page">
    <div class="pagehead"><h1>Users</h1>
      @if (!adding()) { <button type="button" class="btn primary" (click)="adding.set(true); given.set(null)"><app-icon name="plus" />Add user</button> }</div>

    @if (given(); as g) {
      <div class="card pad stack" role="status">
        <div class="row"><span class="ti c-ok"><app-icon name="key" /></span><div><h2>Temporary password for {{ g.name }}</h2>
          <p class="small muted">Pass it on safely. It is shown only once, and {{ g.name }} replaces it when signing in as <b>{{ g.username }}</b>.</p></div></div>
        <div class="row wrap"><code class="secret">{{ g.password }}</code>
          <button type="button" class="btn sm" (click)="s.copy(g.password)"><app-icon name="copy" />Copy</button>
          <button type="button" class="btn quiet sm" (click)="given.set(null)">Done</button></div>
      </div>
    }
    @if (adding()) {
      <form class="card pad stack" (submit)="add($event)">
        <h2>Add user</h2>
        <div class="two">
          <label class="field">Name <input class="input" name="name" required maxlength="80" autocomplete="off"></label>
          <label class="field">Username <input class="input" name="username" required maxlength="64" autocomplete="off" autocapitalize="none" spellcheck="false"
            pattern="[A-Za-z0-9][A-Za-z0-9._@\\-]+" title="Letters, numbers and . _ @ -"></label>
          <label class="field">Role <select class="input" name="role" (change)="picked.set($any($event.target).value)">
            @for (r of roles; track r.id) { <option [value]="r.id" [selected]="r.id === 'reviewer'">{{ r.label }}</option> }</select>
            <span class="small muted" style="font-weight: 400">{{ about(picked()) }}</span></label>
        </div>
        <div class="row"><button class="btn primary" [disabled]="busy()">Add user</button>
          <button type="button" class="btn quiet" (click)="adding.set(false)">Cancel</button></div>
      </form>
    }

    <section class="card clip"><div class="scroll"><table>
      <thead><tr><th scope="col">Name</th><th scope="col">Role</th><th scope="col">Last sign-in</th><th scope="col">Access</th><th scope="col"><span class="sr">Actions</span></th></tr></thead>
      <tbody>@for (u of users(); track u.username) {
        <tr><td><span class="who"><span class="avatar" [class.off]="!u.active" aria-hidden="true">{{ short(u.name) }}</span><span><b>{{ u.name }}</b><small class="muted">{{ u.username }}</small></span></span></td>
          <td><select #role class="input slim" [attr.aria-label]="'Role of ' + u.name" [disabled]="me(u) || busy()" [title]="me(u) ? 'You cannot change your own role' : about(u.role)" (change)="setRole(u, role)">
            @for (r of roles; track r.id) { <option [value]="r.id" [selected]="r.id === u.role">{{ r.label }}</option> }</select></td>
          <td class="small muted num">{{ u.last_login ? when(u.last_login) : 'Never' }}</td>
          <td>@if (!u.active) { <span class="chip c-mute">Removed</span> } @else if (u.must_change) { <span class="chip c-warn" title="Has not replaced the temporary password yet">Invited</span> } @else { <span class="chip c-ok"><app-icon name="check" />Active</span> }</td>
          <td><span class="row" style="justify-content: flex-end">
            @if (me(u)) { <span class="small muted">You</span> }
            @else if (removing() === u.username) {
              <button type="button" class="btn danger sm" (click)="change(u, { active: false }, u.name + ' can no longer sign in')">Remove access</button>
              <button type="button" class="btn quiet sm" (click)="removing.set(null)">Keep</button>
            } @else if (u.active) {
              <button type="button" class="btn quiet sm" (click)="reset(u)"><app-icon name="key" />New password</button>
              <button type="button" class="btn quiet icon sm" title="Remove access" [attr.aria-label]="'Remove access for ' + u.name" (click)="removing.set(u.username)"><app-icon name="close" /></button>
            } @else { <button type="button" class="btn quiet sm" (click)="change(u, { active: true }, u.name + ' can sign in again')">Restore</button> }
          </span></td></tr>
      }</tbody></table></div></section>
  </div>`,
})
export class UsersComponent {
  readonly s = inject(StudioStore);
  private readonly api = inject(ApiService);
  private readonly auth = inject(AuthStore);
  readonly roles = ROLES;
  readonly short = initials;
  readonly users = signal<User[]>([]);
  readonly adding = signal(false);
  readonly picked = signal<Role>('reviewer');
  readonly busy = signal(false);
  readonly removing = signal<string | null>(null);
  /** A temporary password to pass on. It exists only on this page. */
  readonly given = signal<{ name: string; username: string; password: string } | null>(null);

  constructor() { this.load(); }
  me(u: User): boolean { return u.username === this.auth.user()?.username; }
  about(role: Role): string { return ROLES.find(r => r.id === role)!.can; }
  when(iso: string): string { return new Date(iso).toLocaleString([], { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' }); }

  private async run(work: () => Promise<unknown>): Promise<boolean> {
    this.busy.set(true);
    try { await work(); return true; } catch (e) { this.s.notify((e as Error).message); return false; } finally { this.busy.set(false); }
  }
  private load(): Promise<boolean> { return this.run(async () => this.users.set(await this.api.get<User[]>('/users'))); }

  async add(e: Event): Promise<void> {
    e.preventDefault();
    const data = new FormData(e.target as HTMLFormElement), password = temporary();
    const body = { name: String(data.get('name')), username: String(data.get('username')), role: String(data.get('role')), password };
    const ok = await this.run(() => this.api.postJson('/users', body));
    if (!ok) return;
    this.adding.set(false); this.picked.set('reviewer');
    this.given.set({ name: body.name, username: body.username, password });
    await this.load();
  }
  async change(u: User, patch: Partial<User>, text: string): Promise<boolean> {
    this.removing.set(null);
    const ok = await this.run(() => this.api.patchJson(`/users/${encodeURIComponent(u.username)}`, patch));
    if (ok) { this.s.notify(text); await this.load(); }
    return ok;
  }
  async setRole(u: User, box: HTMLSelectElement): Promise<void> {
    const role = ROLES.find(r => r.id === box.value)!;
    if (!await this.change(u, { role: role.id }, `${u.name} is now ${role.label}`)) box.value = u.role;
  }
  async reset(u: User): Promise<void> {
    const password = temporary();
    const ok = await this.run(() => this.api.patchJson(`/users/${encodeURIComponent(u.username)}`, { password }));
    if (!ok) return;
    this.given.set({ name: u.name, username: u.username, password });
    await this.load();
    window.scrollTo(0, 0);
  }
}
