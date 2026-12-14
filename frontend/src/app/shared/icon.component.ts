import { ChangeDetectionStrategy, Component, computed, input } from '@angular/core';

/** 24x24 stroke icons, one path string each. */
const PATHS = {
  logo: 'M4 7h4c7 0 1 10 8 10h4M4 17h4M16 7h4',
  jobs: 'M12 3l9 4.500-9 4.500-9-4.500zM3 12l9 4.500 9-4.500M3 16.500L12 21l9-4.500',
  discover: 'M11 3.500a7.500 7.500 0 1 0 0 15 7.500 7.500 0 0 0 0-15zM16.500 16.500L21 21M8 13v-2M11 13V8M14 13v-3.500',
  map: 'M3 4h6v5H3zM3 15h6v5H3zM15 9.500h6v5h-6zM9 6.500c4 0 2 5.500 6 5.500M9 17.500c4 0 2-5.500 6-5.500',
  transform: 'M3 5h18v14H3zM9.500 9.500L7 12l2.500 2.500M14.500 9.500L17 12l-2.500 2.500',
  validate: 'M9 4h6v3H9zM9 5.5H6V20h12V5.5h-3M9 13.5l2 2 4-4',
  deploy: 'M8 18H7a4.500 4.500 0 0 1-.4-9 6 6 0 0 1 11.400 1.600A3.800 3.800 0 0 1 17.500 18H16M12 20.500V12M9 14.500l3-3 3 3',
  rail: 'M4 5h16v14H4zM9.500 5v14M16 9.500L13.500 12l2.500 2.500',
  library: 'M5 4h4v16H5zM9 4h4v16H9zM14 5l4-1 3 15-4 1z',
  api: 'M9 3v5M15 3v5M6 8h12v3a6 6 0 0 1-12 0zM12 17v4',
  columns: 'M4 5h16v14H4zM4 10h16M10 5v14',
  check: 'M5 12.5l4.5 4.5L19 7',
  warn: 'M12 4L2.5 20h19zM12 10v4M12 17v.01',
  gap: 'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM12 7.5v5M12 16v.01',
  unused: 'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM6 6l12 12',
  shield: 'M12 3l8 3v6c0 5-3.5 8-8 9.5C7.500 20 4 17 4 12V6zM9 12l2 2 4-4',
  join: 'M9 6a6 6 0 1 0 0 12A6 6 0 0 0 9 6zM15 6a6 6 0 1 0 0 12 6 6 0 0 0 0-12z',
  arrow: 'M4 12h16M14 6l6 6-6 6',
  trim: 'M6 4a2.500 2.500 0 1 0 0 5 2.500 2.500 0 0 0 0-5zM6 15a2.500 2.500 0 1 0 0 5 2.500 2.500 0 0 0 0-5zM8 8l12 10M8 16L20 6',
  cast: 'M4 8h15M15 4l4 4-4 4M20 16H5M9 12l-4 4 4 4',
  mask: 'M3 12s3.500-6 9-6 9 6 9 6-3.500 6-9 6-9-6-9-6zM4 4l16 16',
  constant: 'M5 9h14M5 15h14',
  clock: 'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM12 7v5l3 2',
  key: 'M8 11a4 4 0 1 0 0 8 4 4 0 0 0 0-8zM11 12l8-8M16 7l3 3',
  rule: 'M6 3h9l4 4v14H6zM9 12h7M9 16h5',
  close: 'M6 6l12 12M18 6L6 18',
  chevron: 'M6 9l6 6 6-6',
  search: 'M11 4a7 7 0 1 0 0 14 7 7 0 0 0 0-14zM16 16l5 5',
  download: 'M12 4v11M7.500 10.500L12 15l4.500-4.500M4 20h16',
  copy: 'M9 9h11v11H9zM5 15H4V4h11v1',
  refresh: 'M20 12a8 8 0 1 1-2.500-5.800M20 4v5h-5',
  edit: 'M4 20l1-4L16 5l3 3L8 19zM14 7l3 3',
  undo: 'M4 9h10a5 5 0 0 1 0 10h-3M8 5L4 9l4 4',
  upload: 'M12 16V5M7.500 9.500L12 5l4.500 4.500M4 20h16',
  grip: 'M9 6v.01M15 6v.01M9 12v.01M15 12v.01M9 18v.01M15 18v.01',
  back: 'M14 6l-6 6 6 6',
  next: 'M10 6l6 6-6 6',
  trash: 'M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13M10 11v5M14 11v5',
  plus: 'M12 5v14M5 12h14',
  users: 'M9 4.500a3.500 3.500 0 1 0 0 7 3.500 3.500 0 0 0 0-7zM2.500 20c0-4 2.800-6 6.500-6s6.500 2 6.500 6zM16 4.800a3.500 3.500 0 0 1 0 6.400M18 14.500c2.200.8 3.500 2.600 3.500 5.500',
  exit: 'M14 4H5v16h9M10 12h11M17 8l4 4-4 4',
  play: 'M8 5l11 7-11 7z',
  save: 'M6 4h12v17l-6-4-6 4z',
  info: 'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM12 11v6M12 7.500v.01',
  database: 'M12 3c4.500 0 7 1.300 7 3s-2.500 3-7 3-7-1.300-7-3 2.500-3 7-3zM5 6v12c0 1.700 2.500 3 7 3s7-1.300 7-3V6M5 12c0 1.700 2.500 3 7 3s7-1.300 7-3',
  skip: 'M5 5l8 7-8 7zM18 5v14',
};
/** Shapes tinted behind the strokes, so the main icons read as solid objects. */
const TINTS: Partial<Record<IconName, string>> = {
  jobs: 'M12 3l9 4.500-9 4.500-9-4.500z',
  discover: 'M11 3.500a7.500 7.500 0 1 0 0 15 7.500 7.500 0 0 0 0-15z',
  map: 'M3 4h6v5H3zM3 15h6v5H3zM15 9.500h6v5h-6z',
  transform: 'M3 5h18v14H3z',
  validate: 'M6 5.500h12V20H6z',
  deploy: 'M7 18a4.500 4.500 0 0 1-.4-9 6 6 0 0 1 11.400 1.600A3.800 3.800 0 0 1 17.500 18z',
  users: 'M9 4.500a3.500 3.500 0 1 0 0 7 3.500 3.500 0 0 0 0-7zM2.500 20c0-4 2.800-6 6.500-6s6.500 2 6.500 6z',
  clock: 'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18z',
  library: 'M5 4h8v16H5zM14 5l4-1 3 15-4 1z',
  api: 'M6 8h12v3a6 6 0 0 1-12 0z',
  database: 'M5 6c0 4 14 4 14 0v12c0 4-14 4-14 0z',
  columns: 'M4 5h16v5H4z',
};
export type IconName = keyof typeof PATHS;

@Component({
  selector: 'app-icon',
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"
    stroke-linejoin="round" aria-hidden="true">@if (tint(); as t) { <path [attr.d]="t" fill="currentColor" stroke="none" opacity=".26" /> }<path [attr.d]="d()" /></svg>`,
})
export class IconComponent {
  readonly name = input.required<IconName>();
  readonly d = computed(() => PATHS[this.name()]);
  readonly tint = computed(() => TINTS[this.name()]);
}
