import { ChangeDetectionStrategy, Component, ElementRef, computed, inject, signal, viewChild } from '@angular/core';
import { StudioStore } from '../core/studio.store';
import { IconComponent } from '../shared/icon.component';
import { statusTone } from '../shared/status.component';

const PITCH = 48;   // node height 40 + gap 8, as in styles.css
const mid = (i: number) => i * PITCH + 20;
const curve = (x: number, a: number, b: number) => `M0 ${a}C${x / 2} ${a} ${x / 2} ${b} ${x} ${b}`;

/** Lineage: hover to trace a column; drag a source onto a target, or click one then the other, to remap. */
@Component({
  selector: 'app-lineage',
  imports: [IconComponent],
  changeDetection: ChangeDetectionStrategy.OnPush,
  host: { '(keydown.escape)': 'cancel()' },
  template: `
  <div class="hint small" [class.on]="picked()" role="status">
    @if (picked(); as p) { <span>Choose a target for <code>{{ p }}</code></span>
      <button type="button" class="btn quiet sm" (click)="cancel()">Cancel</button>
    } @else if (s.canEdit()) { Drag a source column onto a target to remap it, or click one and then the other. }
    @else { Hover over a column to trace it. Click a target to see its mapping. }</div>
  <div class="scroll"><div class="lineage" [class.focus]="lit()" [class.picking]="picked()">
    <ul aria-label="Source columns">@for (c of sources(); track c.name) {
      <li><button type="button" class="node src" [class.off]="!c.used" [class.lit]="lit()?.s?.has(c.name)" [attr.aria-pressed]="picked() === c.name"
        [title]="c.used ? c.name : c.name + ' (unused)'" (mouseenter)="hover.set({ side: 's', name: c.name })" (mouseleave)="hover.set(null)"
        (pointerdown)="down($event, c.name)" (pointermove)="move($event)" (pointerup)="up($event)" (pointercancel)="cancel()" (click)="pick(c.name)">
        <app-icon class="muted grip" name="grip" /><span class="grow">{{ c.name }}</span>
        @if (c.pii) { <app-icon class="flag c-pii" name="shield" /> }</button></li>
    }</ul>
    <svg #svg class="links" [attr.viewBox]="'0 0 100 ' + height()" [style.height.px]="height()" preserveAspectRatio="none" aria-hidden="true">
      @for (l of links(); track l.id) { <path [attr.d]="l.d" [class]="l.tone" [class.lit]="lit()?.t?.has(l.target) && lit()?.s?.has(l.source)" /> }
      @if (wire(); as w) { <path class="wire c-acc" [attr.d]="w" /> }</svg>
    <ul aria-label="Target columns">@for (m of s.mappings(); track m.target_column) {
      <li><button type="button" class="node" [id]="'row-' + m.target_column" [attr.data-target]="m.target_column"
        [class.lit]="lit()?.t?.has(m.target_column)" [class.over]="over() === m.target_column" [class.sel]="s.selected() === m.target_column"
        [title]="m.source_columns.join(', ') || 'No source column'" (mouseenter)="hover.set({ side: 't', name: m.target_column })" (mouseleave)="hover.set(null)"
        (click)="target(m.target_column)"><i class="dot {{ tone(m.status) }}"></i><span>{{ m.target_column }}</span></button></li>
    }</ul>
  </div></div>`,
})
export class LineageComponent {
  readonly s = inject(StudioStore);
  readonly tone = statusTone;
  readonly svg = viewChild.required<ElementRef<SVGElement>>('svg');

  readonly hover = signal<{ side: 's' | 't'; name: string } | null>(null);
  readonly picked = signal<string | null>(null);
  readonly over = signal<string | null>(null);
  readonly wire = signal<string | null>(null);
  private start: { x: number; y: number; name: string } | null = null;
  private dragged = false;

  readonly sources = computed(() => {
    const unused = new Set(this.s.unused());
    return Object.entries(this.s.spec()?.source_profile ?? {}).map(([name, p]) => ({ name, pii: !!p.pii_class, used: !unused.has(name) }));
  });
  readonly height = computed(() => Math.max(this.sources().length, this.s.mappings().length) * PITCH - 8);
  readonly links = computed(() => {
    const at = new Map(this.sources().map((c, i) => [c.name, i]));
    return this.s.mappings().flatMap((m, t) => m.source_columns.filter(c => at.has(c)).map(c => (
      { id: `${c}>${m.target_column}`, source: c, target: m.target_column, d: curve(100, mid(at.get(c)!), mid(t)), tone: statusTone(m.status) })));
  });
  /** Columns on the hovered path; everything else fades. */
  readonly lit = computed(() => {
    const h = this.hover();
    if (!h || this.picked()) return null;
    const on = this.links().filter(l => (h.side === 's' ? l.source : l.target) === h.name);
    if (!on.length) return null;
    return { s: new Set(h.side === 's' ? [h.name] : on.map(l => l.source)), t: new Set(h.side === 't' ? [h.name] : on.map(l => l.target)) };
  });

  // Click one, then the other: works with touch and keyboard.
  pick(name: string): void {
    if (this.dragged || !this.s.canEdit()) return;   // the click that ends a drag
    this.picked.set(this.picked() === name ? null : name);
  }
  target(column: string): void {
    const source = this.picked();
    this.cancel();
    if (source) this.s.propose(column, source); else this.s.select(column);
  }
  cancel(): void { this.picked.set(null); this.wire.set(null); this.over.set(null); this.start = null; }

  // Drag with a mouse or pen; a finger scrolls the page instead.
  down(e: PointerEvent, name: string): void {
    this.dragged = false;
    if (e.button || e.pointerType === 'touch' || !this.s.canEdit()) return;
    this.start = { x: e.clientX, y: e.clientY, name };
    (e.currentTarget as HTMLElement).setPointerCapture(e.pointerId);
  }
  move(e: PointerEvent): void {
    if (!this.start) return;
    if (!this.dragged && Math.hypot(e.clientX - this.start.x, e.clientY - this.start.y) < 6) return;
    this.dragged = true;
    const name = this.start.name;
    this.picked.set(name);
    const box = this.svg().nativeElement.getBoundingClientRect();
    const x = Math.min(100, Math.max(0, 100 * (e.clientX - box.left) / box.width));
    this.wire.set(curve(x, mid(this.sources().findIndex(c => c.name === name)), e.clientY - box.top));
    this.over.set(this.under(e));
  }
  up(e: PointerEvent): void {
    if (!this.start) return;
    const { name } = this.start;
    this.start = null;
    if (!this.dragged) return;   // a plain click: pick() handles it
    const column = this.under(e);
    this.cancel();
    if (column) this.s.propose(column, name);
    setTimeout(() => this.dragged = false);
  }
  private under(e: PointerEvent): string | null {
    return document.elementFromPoint(e.clientX, e.clientY)?.closest<HTMLElement>('[data-target]')?.dataset['target'] ?? null;
  }
}
