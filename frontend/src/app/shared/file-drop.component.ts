import { ChangeDetectionStrategy, Component, ElementRef, booleanAttribute, computed, inject, input, signal, viewChild } from '@angular/core';
import { StudioStore } from '../core/studio.store';
import { IconComponent } from './icon.component';

const size = (n: number) => n < 1024 ? `${n} B` : n < 1048576 ? `${(n / 1024).toFixed(1)} KB` : `${(n / 1048576).toFixed(1)} MB`;

/** File field that takes a click or dropped files. The real input covers the zone, so forms and keyboards work as usual. */
@Component({
  selector: 'app-file-drop',
  imports: [IconComponent],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `<div class="drop" [class.over]="over()" [class.has]="files().length">
    <span class="art"><app-icon [name]="files().length ? 'check' : 'upload'" /></span>
    <span class="grow"><b>{{ label() }}@if (!required()) { <small class="muted"> optional</small> }</b>
      <span class="small muted name" [title]="names()">{{ text() }}</span></span>
    <input #box type="file" [name]="name()" [accept]="accept()" [required]="required()" [multiple]="multiple()" [attr.aria-label]="label()" [title]="names() || hint()"
      (dragenter)="over.set(true)" (dragleave)="over.set(false)" (drop)="over.set(false)" (change)="changed()">
    @if (files().length) { <button type="button" class="btn quiet icon sm" [attr.aria-label]="'Remove ' + names()" title="Remove" (click)="clear()"><app-icon name="close" /></button> }
  </div>`,
})
export class FileDropComponent {
  private readonly s = inject(StudioStore);
  readonly box = viewChild.required<ElementRef<HTMLInputElement>>('box');
  readonly name = input.required<string>();
  readonly label = input.required<string>();
  readonly accept = input.required<string>();
  readonly hint = input('');
  readonly required = input(false, { transform: booleanAttribute });
  readonly multiple = input(false, { transform: booleanAttribute });
  readonly files = signal<File[]>([]);
  readonly over = signal(false);
  readonly names = computed(() => this.files().map(f => f.name).join(', '));
  readonly text = computed(() => {
    const fs = this.files(), what = this.multiple() ? 'files' : 'a file';
    if (!fs.length) return this.over() ? 'Drop here' : `Drop ${what} or browse (${this.accept().split(',').join(', ')})`;
    const total = size(fs.reduce((n, f) => n + f.size, 0));
    return fs.length === 1 ? `${fs[0].name} · ${total}` : `${fs.length} files · ${total} · ${this.names()}`;
  });

  changed(): void {
    const fs = Array.from(this.box().nativeElement.files ?? []), types = this.accept().split(',');
    // Browsers do not apply "accept" to dropped files.
    if (fs.some(f => !types.some(x => f.name.toLowerCase().endsWith(x)))) {
      this.clear();
      this.s.notify(`${this.label()} needs ${types.join(' or ')} files`);
      return;
    }
    this.files.set(fs);
  }
  clear(): void { this.box().nativeElement.value = ''; this.files.set([]); }
}
