import { ChangeDetectionStrategy, Component, computed, input } from '@angular/core';
import { Status } from '../models/spec';
import { IconComponent, IconName } from './icon.component';

const STATUS: Record<Status, { label: string; tone: string; icon: IconName; tip: string }> = {
  recommended: { label: 'Ready', tone: 'c-ok', icon: 'check', tip: 'Recommended: the agent is confident' },
  review: { label: 'Review', tone: 'c-warn', icon: 'warn', tip: 'Needs a person to check it' },
  gap: { label: 'Gap', tone: 'c-bad', icon: 'gap', tip: 'No source found: write a rule' },
  approved: { label: 'Approved', tone: 'c-acc', icon: 'check', tip: 'Approved by a reviewer' },
  rejected: { label: 'Rejected', tone: 'c-mute', icon: 'close', tip: 'Left out of the load' },
};
export const statusTone = (s: Status) => STATUS[s].tone;

/** Colored status chip. */
@Component({
  selector: 'app-status',
  imports: [IconComponent],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `<span class="chip {{ v().tone }}" [title]="v().tip"><app-icon [name]="v().icon" />{{ v().label }}</span>`,
})
export class StatusComponent {
  readonly status = input.required<Status>();
  readonly v = computed(() => STATUS[this.status()]);
}
