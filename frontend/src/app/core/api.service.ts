import { Injectable, signal } from '@angular/core';

declare global { interface Window { STM_API: string | null; } }

/** Thin fetch wrapper around the /v1 API. `live` is false in demo mode. */
@Injectable({ providedIn: 'root' })
export class ApiService {
  readonly base = window.STM_API;
  /** False after a request could not reach the server, until one does. */
  readonly online = signal(true);
  get live(): boolean { return !!this.base; }

  async get<T = any>(path: string): Promise<T> { return this.req<T>(path); }
  async postJson<T = any>(path: string, body: unknown): Promise<T> {
    return this.req<T>(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
  }
  async putJson(path: string, body: unknown): Promise<void> {
    await this.req(path, { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
  }
  async delete(path: string): Promise<void> { await this.req(path, { method: 'DELETE' }); }
  async postForm<T = any>(path: string, form: FormData): Promise<T> {
    return this.req<T>(path, { method: 'POST', body: form });
  }

  private async req<T>(path: string, init?: RequestInit): Promise<T> {
    let r: Response;
    try { r = await fetch(`${this.base}${path}`, init); }
    catch { this.online.set(false); throw new Error('The server cannot be reached'); }
    this.online.set(true);
    if (!r.ok) throw new Error(this.reason(await r.json().catch(() => null)) || r.statusText || `Error ${r.status}`);
    return r.status === 204 ? undefined as T : r.json();
  }
  /** FastAPI sends a string, or a list with one entry for each field it refused. */
  private reason(body: { detail?: string | { loc: (string | number)[]; msg: string }[] } | null): string {
    const d = body?.detail;
    return Array.isArray(d) ? d.map(x => `${x.loc.at(-1)}: ${x.msg}`).join('. ') : d ?? '';
  }
}
