import { Component, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { Router, RouterLink, ActivatedRoute } from '@angular/router';
import { AuthService } from '../core/services/auth-service';
import { api } from '../core/services/api';

@Component({
  selector: 'app-account',
  imports: [FormsModule, RouterLink],
  templateUrl: './account.html',
  styleUrl: './account.scss',
})
export class Account {
  auth = inject(AuthService);
  router = inject(Router);
  mode = inject(ActivatedRoute).snapshot.routeConfig?.path;
  name = this.auth.userName();
  email = '';
  completed = signal(false);
  private fragment = inject(ActivatedRoute).snapshot.fragment;
  password = '';
  confirmation = '';
  busy = signal(false);
  message = signal('');
  removing = signal(false);

  async submit(action: string) {
    if (this.busy()) return;
    this.busy.set(true);
    this.message.set('');
    try {
      await this.auth.ready;
      if (action === 'forgot') {
        await api('auth/forgot/', 'POST', { email: this.email.trim() });
        this.message.set(
          'If an active account matches, a link will arrive by email. It expires in one hour.',
        );
        this.completed.set(true);
      } else if (action === 'reset' || action === 'verify') {
        const [uid, token] = this.fragment?.split('/') ?? [];
        await api('auth/' + action + '/', 'POST', { uid, token, password: this.password });
        if (action === 'reset') await this.auth.afterReset();
        this.password = this.confirmation = '';
        this.completed.set(true);
        this.message.set(
          action === 'reset'
            ? 'Password changed. Log in with your new password.'
            : 'Email confirmed. You can now log in.',
        );
        history.replaceState(history.state, '', location.pathname);
      } else if (action === 'profile') {
        const result = await api<{ name: string }>('auth/profile/', 'POST', { name: this.name });
        this.auth.rename(result.name);
        this.message.set('Name saved.');
      } else if (action === 'delete') {
        await this.auth.deleteAccount(this.password, this.confirmation);
        await this.router.navigateByUrl('/login', { replaceUrl: true });
      }
    } catch (error) {
      const passwordProblem = (error as { body?: { password?: string[] } }).body?.password?.[0];
      this.message.set(
        passwordProblem
          ? passwordProblem
          : (error as { status?: number }).status === 429
            ? 'Too many attempts. Try again later.'
            : (error as { status?: number }).status === 409
              ? 'In Workspaces, delete solo teams and transfer ownership if only viewers would remain.'
              : action === 'delete'
                ? 'Check your password and type DELETE to confirm.'
                : action === 'profile'
                  ? 'Could not save your name. Please try again.'
                  : action === 'forgot'
                    ? 'Check your email address and try again.'
                    : (error as { status?: number }).status === 400
                      ? 'Invalid or expired link. Request a new one.'
                      : 'Connection failed. Please try again.',
      );
    } finally {
      this.busy.set(false);
    }
  }
}
