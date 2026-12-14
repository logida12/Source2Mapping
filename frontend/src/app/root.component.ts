import { ChangeDetectionStrategy, Component, inject } from '@angular/core';
import { AppComponent } from './app.component';
import { AuthStore } from './core/auth.store';
import { LoginComponent } from './pages/login.component';

/** Shows the app to signed-in users and the sign-in page to everyone else. */
@Component({
  selector: 'app-root',
  imports: [AppComponent, LoginComponent],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `@switch (auth.state()) {
    @case ('in') { <app-shell /> }
    @case ('loading') {}
    @default { <app-login /> }
  }`,
})
export class RootComponent {
  readonly auth = inject(AuthStore);
}
