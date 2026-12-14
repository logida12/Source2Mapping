import { ChangeDetectionStrategy, Component, inject, signal } from '@angular/core';
import { StudioStore } from '../core/studio.store';
import { IconComponent } from '../shared/icon.component';

interface Endpoint { method: 'GET' | 'POST' | 'PUT' | 'DELETE'; path: string; what: string; }

/** API: endpoints, with a live call for the read-only ones. */
@Component({
  selector: 'app-api-page',
  imports: [IconComponent],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
  <div class="page">
    <div class="pagehead"><h1>API</h1>
      @if (s.api.live) { <a class="btn primary" href="/docs" target="_blank" rel="noopener">Open docs<app-icon name="arrow" /></a> }</div>
    <section class="card clip"><div class="scroll"><table>
      <thead><tr><th scope="col">Method</th><th scope="col">Path</th><th scope="col">Purpose</th><th scope="col"><span class="sr">Try</span></th></tr></thead>
      <tbody>@for (e of endpoints; track e.method + e.path) {
        <tr><td><span class="chip sq {{ tones[e.method] }}">{{ e.method }}</span></td><td class="mono">/v1{{ e.path }}</td><td class="muted">{{ e.what }}</td>
          <td>@if (e.method === 'GET') { <button type="button" class="btn sm" [disabled]="!s.api.live || (needsJob(e) && !s.job())"
            [title]="needsJob(e) && !s.job() ? 'Needs a job' : 'Call it now'" (click)="call(e)">Try</button> }</td></tr>
      }</tbody></table></div></section>
    @if (out(); as o) {
      <section class="card clip"><div class="cardhead"><h2>Response</h2><code class="muted">{{ o.path }}</code></div>
        <div class="cardbody"><pre class="code" tabindex="0" style="max-height: 360px; overflow: auto">{{ o.body }}</pre></div></section>
    }
  </div>`,
})
export class ApiPageComponent {
  readonly s = inject(StudioStore);
  readonly out = signal<{ path: string; body: string } | null>(null);
  readonly tones = { GET: 'c-ok', POST: 'c-acc', PUT: 'c-warn', DELETE: 'c-bad' };
  readonly endpoints: Endpoint[] = [
    { method: 'GET', path: '/connections', what: 'Connections' },
    { method: 'GET', path: '/connections/Databricks/tables', what: 'Tables to choose from' },
    { method: 'GET', path: '/mapping-jobs', what: 'List jobs' },
    { method: 'POST', path: '/mapping-jobs', what: 'Start job' },
    { method: 'GET', path: '/mapping-jobs/{job_id}', what: 'Job, decisions and runs' },
    { method: 'DELETE', path: '/mapping-jobs/{job_id}', what: 'Delete job' },
    { method: 'POST', path: '/mapping-jobs/{job_id}/samples', what: 'Add sample rows again' },
    { method: 'GET', path: '/specs/{job_id}', what: 'Mapping spec' },
    { method: 'PUT', path: '/specs/{job_id}/review', what: 'Save review progress' },
    { method: 'POST', path: '/specs/{job_id}/reviews', what: 'Send decisions, get SQL' },
    { method: 'POST', path: '/specs/{job_id}/validation-runs', what: 'Run checks' },
    { method: 'GET', path: '/environments', what: 'Environments' },
    { method: 'POST', path: '/deployments', what: 'Deploy' },
    { method: 'GET', path: '/library', what: 'Saved mappings' },
    { method: 'POST', path: '/library', what: 'Save mappings' },
    { method: 'GET', path: '/history', what: 'Who did what' },
    { method: 'GET', path: '/auth/me', what: 'Signed-in user' },
    { method: 'POST', path: '/auth/login', what: 'Sign in' },
    { method: 'POST', path: '/auth/logout', what: 'Sign out' },
  ];
  needsJob(e: Endpoint): boolean { return e.path.includes('{job_id}'); }
  async call(e: Endpoint): Promise<void> {
    const path = e.path.replace('{job_id}', this.s.job() ?? '');
    try { this.out.set({ path: '/v1' + path, body: JSON.stringify(await this.s.api.get(path), null, 2) }); }
    catch (err) { this.s.notify((err as Error).message); }
  }
}
