import { Component, inject } from '@angular/core';
import { StudioStore } from './core/studio.store';
import { DiscoverComponent } from './pages/discover.component';
import { MapComponent } from './pages/map.component';
import { TransformComponent } from './pages/transform.component';
import { ValidateComponent } from './pages/validate.component';
import { DeployComponent } from './pages/deploy.component';
import { LibraryComponent } from './pages/library.component';
import { ApiPageComponent } from './pages/api-page.component';

@Component({
  selector: 'app-root',
  standalone: true,
  imports: [DiscoverComponent, MapComponent, TransformComponent, ValidateComponent,
            DeployComponent, LibraryComponent, ApiPageComponent],
  template: `
    <nav class="rail">
      @for (st of stages; track st) {
        <button [class.on]="s.stage() === st" (click)="s.stage.set(st)">{{ st }}</button>
      }
    </nav>
    <main>
      @switch (s.stage()) {
        @case ('discover') { <app-discover /> }
        @case ('map') { <app-map /> }
        @case ('transform') { <app-transform /> }
        @case ('validate') { <app-validate /> }
        @case ('deploy') { <app-deploy /> }
        @case ('library') { <app-library /> }
        @case ('api') { <app-api-page /> }
      }
    </main>`,
})
export class AppComponent {
  readonly s = inject(StudioStore);
  readonly stages = ['discover', 'map', 'transform', 'validate', 'deploy', 'library', 'api'] as const;
}
