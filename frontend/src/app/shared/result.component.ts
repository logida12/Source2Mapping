import { ChangeDetectionStrategy, Component, computed, input } from '@angular/core';
import { Res } from '../core/studio.store';
import { IconComponent, IconName } from './icon.component';

const RESULT: Record<Res, { tone: string; icon: IconName }> = {
  Pass: { tone: 'c-ok', icon: 'check' },
  Warning: { tone: 'c-warn', icon: 'warn' },
  Fail: { tone: 'c-bad', icon: 'gap' },
  Info: { tone: 'c-acc', icon: 'info' },
  Skipped: { tone: 'c-mute', icon: 'skip' },
};

/** Check result chip. */
@Component({
  selector: 'app-result',
  imports: [IconComponent],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `<span class="chip {{ v().tone }}"><app-icon [name]="v().icon" />{{ res() }}</span>`,
})
export class ResultComponent {
  readonly res = input.required<Res>();
  readonly v = computed(() => RESULT[this.res()]);
}
