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
      if (action === 'profile') {
        const result = await api<{ name: string }>('auth/profile/', 'POST', { name: this.name });
        this.auth.rename(result.name);
        this.message.set('Name saved.');
      } else if (action === 'delete') {
        await this.auth.deleteAccount(this.password, this.confirmation);
        await this.router.navigateByUrl('/login', { replaceUrl: true });
      }
    } catch (error) {
      this.message.set(
        (error as { status?: number }).status === 429
          ? 'Too many attempts. Try again later.'
          : action === 'delete'
            ? 'Check your password and type DELETE to confirm.'
            : 'Could not save your name. Please try again.',
      );
    } finally {
      this.busy.set(false);
    }
  }
}
