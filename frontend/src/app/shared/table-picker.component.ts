import { ChangeDetectionStrategy, Component, OnInit, booleanAttribute, computed, inject, input, model, signal } from '@angular/core';
import { StudioStore, TableInfo } from '../core/studio.store';
import { IconComponent } from './icon.component';

const SHOWN = 100;

/** Choose tables of the connected database. Hidden inputs carry the choice, so it is sent with the form. */
@Component({
  selector: 'app-table-picker',
  imports: [IconComponent],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
  <div class="stack" style="gap: var(--s2)">
    @for (t of picked(); track t) { <input type="hidden" [name]="name()" [value]="t"> }
    <label class="field">{{ label() }}
      <input class="input" type="search" autocomplete="off" placeholder="Search tables" [value]="query()" (input)="query.set($any($event.target).value)" (keydown.enter)="$event.preventDefault()"></label>
    @if (picked().length) {
      <div class="row wrap">@for (t of picked(); track t) {
        <span class="chip sq mono c-acc">{{ t }}<button type="button" class="chipx" [attr.aria-label]="'Remove ' + t" title="Remove" (click)="toggle(t)"><app-icon name="close" /></button></span> }</div>
    }
    @if (error(); as e) {
      <div class="banner c-bad" role="alert"><app-icon name="gap" /><span class="grow">{{ e }}</span><button type="button" class="btn sm" (click)="load()">Try again</button></div>
    } @else if (!tables()) {
      <div class="row small muted" role="status"><span class="spin"></span>Reading tables. The warehouse may need a minute to start.</div>
    } @else {
      <div class="tablelist" role="group" [attr.aria-label]="label()">
        @for (t of found().slice(0, shown); track t.name) {
          <label class="pickrow" [title]="t.comment"><input [type]="multiple() ? 'checkbox' : 'radio'" [checked]="picked().includes(t.name)" (change)="toggle(t.name)"><span class="mono">{{ t.name }}</span></label>
        } @empty { <p class="small muted" style="padding: 12px">{{ tables()!.length ? 'No table matches' : 'No tables. Check the permissions of the connection.' }}</p> }
      </div>
      @if (found().length > shown) { <span class="small muted">Showing {{ shown }} of {{ found().length.toLocaleString() }}. Search to find others.</span> }
    }
  </div>`,
})
export class TablePickerComponent implements OnInit {
  private readonly s = inject(StudioStore);
  readonly name = input.required<string>();
  readonly label = input.required<string>();
  readonly side = input.required<'source' | 'target'>();
  readonly multiple = input(false, { transform: booleanAttribute });
  readonly picked = model<string[]>([]);
  readonly shown = SHOWN;
  readonly query = signal('');
  readonly error = signal('');
  readonly tables = signal<TableInfo[] | null>(null);
  readonly found = computed(() => {
    const parts = this.query().toLowerCase().split(/\s+/).filter(Boolean);
    return (this.tables() ?? []).filter(t => parts.every(p => `${t.name} ${t.comment}`.toLowerCase().includes(p)));
  });

  ngOnInit(): void { this.load(); }
  async load(): Promise<void> {
    this.error.set(''); this.tables.set(null);
    try { this.tables.set(await this.s.listTables(this.side())); }
    catch (e) { this.error.set(e instanceof Error ? e.message : 'Something went wrong'); }
  }
  toggle(t: string): void {
    this.picked.update(p => p.includes(t) ? p.filter(x => x !== t) : this.multiple() ? [...p, t] : [t]);
  }
}
