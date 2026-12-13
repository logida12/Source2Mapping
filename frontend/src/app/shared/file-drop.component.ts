import { ChangeDetectionStrategy, Component, ElementRef, booleanAttribute, computed, inject, input, signal, viewChild } from '@angular/core';
import { StudioStore } from '../core/studio.store';
import { IconComponent } from './icon.component';

/** File field that takes a click or a dropped file. The real input covers the zone, so forms and keyboards work as usual. */
@Component({
  selector: 'app-file-drop',
  imports: [IconComponent],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `<div class="drop" [class.over]="over()" [class.has]="file()">
    <span class="art"><app-icon [name]="file() ? 'check' : 'upload'" /></span>
    <span class="grow"><b>{{ label() }}@if (!required()) { <small class="muted"> optional</small> }</b>
      <span class="small muted name">{{ text() }}</span></span>
    <input #box type="file" [name]="name()" [accept]="accept()" [required]="required()" [attr.aria-label]="label()" [title]="hint()"
      (dragenter)="over.set(true)" (dragleave)="over.set(false)" (drop)="over.set(false)" (change)="changed()">
    @if (file(); as f) { <button type="button" class="btn quiet icon sm" [attr.aria-label]="'Remove ' + f.name" title="Remove" (click)="clear()"><app-icon name="close" /></button> }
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
  readonly file = signal<File | null>(null);
  readonly over = signal(false);
  readonly text = computed(() => {
    const f = this.file();
    if (!f) return this.over() ? 'Drop it here' : `Drop a file or browse (${this.accept().split(',').join(', ')})`;
    const n = f.size;
    return `${f.name} · ${n < 1024 ? `${n} B` : n < 1048576 ? `${(n / 1024).toFixed(1)} KB` : `${(n / 1048576).toFixed(1)} MB`}`;
  });

  changed(): void {
    const f = this.box().nativeElement.files?.[0] ?? null;
    const types = this.accept().split(',');
    // Browsers do not apply "accept" to dropped files.
    if (f && !types.some(x => f.name.toLowerCase().endsWith(x))) {
      this.clear();
      this.s.notify(`${this.label()} needs a ${types.join(' or ')} file`);
      return;
    }
    this.file.set(f);
  }
  clear(): void { this.box().nativeElement.value = ''; this.file.set(null); }
}
