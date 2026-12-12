import { ChangeDetectionStrategy, Component, input } from '@angular/core';

export const scoreTone = (n: number) => n >= 90 ? 'c-ok' : n >= 60 ? 'c-warn' : 'c-bad';

/** Confidence as a small bar with the number. */
@Component({
  selector: 'app-confidence',
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `<span class="conf {{ tone(value()) }}" title="Agent confidence: {{ value() }}%">
    <span class="bar"><i [style.width.%]="value()"></i></span><b>{{ value() }}</b></span>`,
})
export class ConfidenceComponent {
  readonly value = input.required<number>();
  readonly tone = scoreTone;
}
