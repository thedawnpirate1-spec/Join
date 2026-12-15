import { readOnly } from '../core/services/workspace';
import { Component, inject } from '@angular/core';
import { RouterLink, RouterLinkActive } from '@angular/router';
import { AuthService } from '../core/services/auth-service';

/** Side navigation with links to the main authenticated pages. */
@Component({
  selector: 'app-navbar',
  imports: [RouterLink, RouterLinkActive],
  templateUrl: './navbar.html',
  styleUrl: './navbar.scss',
})
export class Navbar {
  readonly readOnly = readOnly;
  authService = inject(AuthService);
}
