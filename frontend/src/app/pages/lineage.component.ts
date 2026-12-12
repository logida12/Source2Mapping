import { ChangeDetectionStrategy, Component, computed, inject } from '@angular/core';
import { StudioStore } from '../core/studio.store';
import { IconComponent } from '../shared/icon.component';
import { statusTone } from '../shared/status.component';

const PITCH = 48;   // node height 40 + gap 8, as in styles.css
const mid = (i: number) => i * PITCH + 20;

/** Lineage: source to target columns. Nodes have a fixed height, so the links need no measuring. */
@Component({
  selector: 'app-lineage',
  imports: [IconComponent],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `<div class="scroll"><div class="lineage">
    <ul aria-label="Source columns">@for (c of sources(); track c.name) {
      <li class="node" [class.off]="!c.used" [title]="c.used ? c.name : c.name + ' (unused)'"><span class="grow">{{ c.name }}</span>
        @if (c.pii) { <app-icon class="flag c-pii" name="shield" /> }</li>
    }</ul>
    <svg class="links" [attr.viewBox]="'0 0 100 ' + height()" [style.height.px]="height()" preserveAspectRatio="none" aria-hidden="true">
      @for (l of links(); track l.d) { <path [attr.d]="l.d" [attr.class]="l.tone" /> }</svg>
    <ul aria-label="Target columns">@for (m of s.mappings(); track m.target_column) {
      <li><button type="button" class="node" [id]="'row-' + m.target_column" [title]="m.source_columns.join(', ') || 'No source column'"
        (click)="s.selected.set(m.target_column)"><i class="dot {{ tone(m.status) }}"></i><span>{{ m.target_column }}</span></button></li>
    }</ul>
  </div></div>`,
})
export class LineageComponent {
  readonly s = inject(StudioStore);
  readonly tone = statusTone;
  readonly sources = computed(() => {
    const spec = this.s.spec();
    return Object.entries(spec?.source_profile ?? {}).map(([name, p]) => ({ name, pii: !!p.pii_class, used: !spec!.unused_source_columns.includes(name) }));
  });
  readonly height = computed(() => Math.max(this.sources().length, this.s.mappings().length) * PITCH - 8);
  readonly links = computed(() => {
    const at = new Map(this.sources().map((c, i) => [c.name, i]));
    return this.s.mappings().flatMap((m, t) => m.source_columns.filter(c => at.has(c)).map(c => {
      const a = mid(at.get(c)!), b = mid(t);
      return { d: `M0 ${a}C50 ${a} 50 ${b} 100 ${b}`, tone: statusTone(m.status) };
    }));
  });
}
