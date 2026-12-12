import { Injectable, signal } from '@angular/core';

export const THEMES = [
  { id: 'ocean', label: 'Ocean' },
  { id: 'midnight', label: 'Midnight' },
  { id: 'sunset', label: 'Sunset' },
] as const;
export type Theme = (typeof THEMES)[number]['id'];

/** The inline script in index.html applies the saved theme before first render; this keeps it in step. */
@Injectable({ providedIn: 'root' })
export class ThemeService {
  readonly theme = signal<Theme>((document.documentElement.dataset['theme'] as Theme) || 'ocean');

  set(theme: Theme): void {
    this.theme.set(theme);
    document.documentElement.dataset['theme'] = theme;
    try { localStorage.setItem('rainai-theme', theme); } catch { /* storage blocked: theme lasts this visit */ }
  }
}
