import { Injectable } from '@angular/core';

declare global { interface Window { STM_API: string | null; } }

/** Thin fetch wrapper around the /v1 API. `live` is false in demo mode. */
@Injectable({ providedIn: 'root' })
export class ApiService {
  readonly base = window.STM_API;
  get live(): boolean { return !!this.base; }

  async get<T = any>(path: string): Promise<T> { return this.req<T>(path); }
  async postJson<T = any>(path: string, body: unknown): Promise<T> {
    return this.req<T>(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
  }
  async postForm<T = any>(path: string, form: FormData): Promise<T> {
    return this.req<T>(path, { method: 'POST', body: form });
  }

  private async req<T>(path: string, init?: RequestInit): Promise<T> {
    const r = await fetch(`${this.base}${path}`, init);
    if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail ?? r.statusText);
    return r.json();
  }
}
