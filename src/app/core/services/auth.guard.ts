import { readOnly, unavailable } from './workspace';
import { inject } from '@angular/core';
import { CanActivateFn, Router } from '@angular/router';
import { AuthService } from './auth-service';

/** Route guard that allows navigation only for authenticated users, redirecting to /login otherwise. */
export const authGuard: CanActivateFn = async (route) => {
  const authService = inject(AuthService);
  const router = inject(Router);

  await authService.ready;
  const isLoggedIn = authService.isLoggedIn();

  if (isLoggedIn) {
    if (unavailable()) return router.createUrlTree(['/workspaces']);
    if (route.routeConfig?.path === 'add-task' && readOnly())
      return router.createUrlTree(['/board']);
    return true;
  }

  return router.createUrlTree(['/login']);
};
