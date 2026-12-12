import { Injectable, inject, signal } from '@angular/core';
import { ApiService } from './api.service';
import { Spec } from '../models/spec';

export type Stage = 'discover' | 'map' | 'transform' | 'validate' | 'deploy' | 'library' | 'api';

/** App state shared by all pages: current job, spec, stage. */
@Injectable({ providedIn: 'root' })
export class StudioStore {
  readonly api = inject(ApiService);
  readonly stage = signal<Stage>('discover');
  readonly spec = signal<Spec | null>(null);
  readonly job = signal<string | null>(null);

  constructor() { if (!this.api.live) this.loadDemo(); }

  loadDemo(): void {
    const el = document.getElementById('spec-data');
    const spec = el?.textContent ? JSON.parse(el.textContent) : null;
    if (spec) this.spec.set(spec);
  }

  async startJob(form: FormData): Promise<void> {
    const res = await this.api.postForm<{ job_id: string; spec: Spec }>('/mapping-jobs', form);
    this.job.set(res.job_id); this.spec.set(res.spec); this.stage.set('discover');
  }
}
