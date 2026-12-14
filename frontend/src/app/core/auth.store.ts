import { Injectable, computed, inject, signal } from '@angular/core';
import { ApiService } from './api.service';

export type Role = 'viewer' | 'reviewer' | 'releaser' | 'admin';
export interface User {
  username: string; name: string; role: Role; active: boolean; must_change: boolean; created_at: string; last_login: string | null;
}
/** Each role can do everything the ones before it can. The server enforces this; the UI only hides what would be refused. */
export const ROLES: { id: Role; label: string; can: string }[] = [
  { id: 'viewer', label: 'Viewer', can: 'See jobs, mappings and history' },
  { id: 'reviewer', label: 'Reviewer', can: 'Also start jobs, decide mappings and run checks' },
  { id: 'releaser', label: 'Release manager', can: 'Also deploy and delete jobs' },
  { id: 'admin', label: 'Admin', can: 'Also manage users' },
];
export const roleLabel = (role: Role) => ROLES.find(r => r.id === role)!.label;

/** Who is signed in. The session itself is a cookie that scripts cannot read. */
@Injectable({ providedIn: 'root' })
export class AuthStore {
  private readonly api = inject(ApiService);
  readonly user = signal<User | null>(null);
  /** There are no accounts yet. */
  readonly setup = signal(false);
  /** The form for the first account is open. The sign-in page always comes first. */
  readonly creating = signal(false);
  readonly created = signal(false);
  private readonly checked = signal(false);
  readonly unreachable = signal(false);
  /** The app has been shown, so signing in again must reload it. */
  private opened = false;

  readonly state = computed<'loading' | 'offline' | 'setup' | 'login' | 'change' | 'in'>(() => {
    if (!this.api.live) return 'in';   // demo mode has no server and no users
    if (this.unreachable()) return 'offline';
    if (!this.checked()) return 'loading';
    const user = this.user();
    if (!user || this.api.signedOut()) return this.setup() && this.creating() ? 'setup' : 'login';
    return user.must_change ? 'change' : 'in';
  });
  readonly expired = computed(() => this.api.signedOut());

  constructor() { if (this.api.live) this.check(); }

  async check(): Promise<void> {
    this.unreachable.set(false);
    try {
      const r = await this.api.get<{ user: User | null; setup: boolean }>('/auth/me');
      this.setup.set(r.setup); this.checked.set(true); this.enter(r.user);
    } catch { this.unreachable.set(true); }
  }

  can(role: Role): boolean {
    const user = this.user(), rank = (r: Role) => ROLES.findIndex(x => x.id === r);
    return !this.api.live || (!!user && rank(user.role) >= rank(role));
  }

  async login(username: string, password: string): Promise<void> {
    this.enter(await this.api.postJson<User>('/auth/login', { username, password }));
  }
  async createAdmin(username: string, name: string, password: string): Promise<void> {
    await this.api.postJson<User>('/auth/setup', { username, name, password });
    this.setup.set(false); this.creating.set(false); this.created.set(true);
  }
  async changePassword(current: string, next: string): Promise<void> {
    this.enter(await this.api.postJson<User>('/auth/password', { current, new: next }), false);
  }
  async logout(): Promise<void> {
    await this.api.postJson('/auth/logout', {});
    history.replaceState(null, '', location.pathname);   // the next person starts from their own jobs
    location.reload();
  }

  private enter(user: User | null, reload = true): void {
    if (reload && this.opened) { location.reload(); return; }
    this.user.set(user);
    this.api.signedOut.set(false);
    if (user && !user.must_change) this.opened = true;
  }
}
