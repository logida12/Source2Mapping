import { ChangeDetectionStrategy, Component, computed, input } from '@angular/core';
import { tokenize } from '../core/sql';

/** Highlighted, read-only code. */
@Component({
  selector: 'app-code',
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `<pre class="code">@for (t of tokens(); track $index) {<span [class]="t.cls">{{ t.text }}</span>}</pre>`,
})
export class CodeComponent {
  readonly code = input.required<string>();
  readonly tokens = computed(() => tokenize(this.code()));
}
