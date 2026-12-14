import { ChangeDetectionStrategy, Component, booleanAttribute, input, signal } from '@angular/core';

/** Password box with a button to show what was typed. The input is a normal form field. */
@Component({
  selector: 'app-password-field',
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `<label class="field" [attr.for]="'pw-' + name()">{{ label() }}</label>
    <span class="pw"><input class="input" [id]="'pw-' + name()" [name]="name()" [type]="shown() ? 'text' : 'password'" required maxlength="256"
      [attr.minlength]="fresh() ? 12 : null" [autocomplete]="fresh() ? 'new-password' : 'current-password'" [attr.aria-describedby]="hint() ? 'hint-' + name() : null">
      <button type="button" class="btn quiet sm" [attr.aria-label]="(shown() ? 'Hide ' : 'Show ') + label().toLowerCase()" (click)="shown.set(!shown())">{{ shown() ? 'Hide' : 'Show' }}</button></span>
    @if (hint()) { <span class="small muted" [id]="'hint-' + name()">{{ hint() }}</span> }`,
})
export class PasswordFieldComponent {
  readonly name = input.required<string>();
  readonly label = input.required<string>();
  readonly hint = input('');
  /** A new password, as opposed to an existing one. */
  readonly fresh = input(false, { transform: booleanAttribute });
  readonly shown = signal(false);
}
