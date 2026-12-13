import { ChangeDetectionStrategy, Component, ElementRef, computed, effect, inject, input } from '@angular/core';
import { Token, tokenize } from '../core/sql';

/** Highlighted, read-only code. `mark` lights up a range of lines, counted from 0. */
@Component({
  selector: 'app-code',
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `<pre class="code" [class.dim]="mark()">@for (l of lines(); track $index) {<span class="ln" [class.hit]="hit($index)">@for (t of l; track $index) {<span [class]="t.cls">{{ t.text }}</span>}{{ '\\n' }}</span>}</pre>`,
})
export class CodeComponent {
  private readonly host = inject<ElementRef<HTMLElement>>(ElementRef);
  readonly code = input.required<string>();
  readonly mark = input<[number, number] | null>(null);
  readonly lines = computed(() => {
    const out: Token[][] = [[]];
    for (const t of tokenize(this.code().trimEnd())) {
      t.text.split('\n').forEach((text, i) => { if (i) out.push([]); if (text) out[out.length - 1].push({ text, cls: t.cls }); });
    }
    return out;
  });
  hit(i: number): boolean { const m = this.mark(); return !!m && i >= m[0] && i <= m[1]; }

  constructor() {
    effect(() => {
      if (this.mark()) setTimeout(() => this.host.nativeElement.querySelector('.hit')?.scrollIntoView({ block: 'nearest' }));
    });
  }
}
