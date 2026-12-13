import { ChangeDetectionStrategy, Component, computed, input } from '@angular/core';

/** 24x24 stroke icons, one path string each. */
const PATHS = {
  logo: 'M4 7h4c7 0 1 10 8 10h4M4 17h4M16 7h4',
  discover: 'M11 4a7 7 0 1 0 0 14 7 7 0 0 0 0-14zM16 16l5 5',
  map: 'M4 6h5M4 12h5M4 18h5M15 6h5M15 12h5M15 18h5M9 6c3 0 3 6 6 6M9 12c3 0 3 6 6 6',
  transform: 'M8 6l-5 6 5 6M16 6l5 6-5 6M13.5 4l-3 16',
  validate: 'M9 4h6v3H9zM9 5.5H6V20h12V5.5h-3M9 13.5l2 2 4-4',
  deploy: 'M12 15V4M7.5 8.5L12 4l4.5 4.5M4 15v5h16v-5',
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
  plus: 'M12 5v14M5 12h14',
  play: 'M8 5l11 7-11 7z',
  save: 'M6 4h12v17l-6-4-6 4z',
  info: 'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM12 11v6M12 7.500v.01',
  database: 'M12 3c4.500 0 7 1.300 7 3s-2.500 3-7 3-7-1.300-7-3 2.500-3 7-3zM5 6v12c0 1.700 2.500 3 7 3s7-1.300 7-3V6M5 12c0 1.700 2.500 3 7 3s7-1.300 7-3',
  skip: 'M5 5l8 7-8 7zM18 5v14',
};
export type IconName = keyof typeof PATHS;

@Component({
  selector: 'app-icon',
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"
    stroke-linejoin="round" aria-hidden="true"><path [attr.d]="d()" /></svg>`,
})
export class IconComponent {
  readonly name = input.required<IconName>();
  readonly d = computed(() => PATHS[this.name()]);
}
