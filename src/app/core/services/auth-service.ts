import { computed, inject, Injectable, signal } from '@angular/core';
import { api } from './api';
import { TaskService } from './task.service';
import { ContactService } from './contact.service';

@Injectable({ providedIn: 'root' })
export class AuthService {
  private tasks = inject(TaskService);
  private contacts = inject(ContactService);
  private name = signal<string | null>(null);
  readonly member = signal(false);
  readonly isLoggedIn = computed(() => this.name() !== null);
  readonly userName = computed(() => this.name() ?? 'Guest User');
  readonly userInitials = computed(() =>
    this.userName()
      .split(/\s+/)
      .slice(0, 2)
      .map((part) => part[0])
      .join('')
      .toUpperCase(),
  );
  readonly ready = this.restore();

  private async restore() {
    try {
      const session = await api<{ name: string | null; member: boolean }>('auth/session/');
      this.name.set(session.name);
      this.member.set(session.member);
    } catch {
      this.name.set(null);
    }
  }

  async login(email: string, password: string) {
    await this.startSession('login', { email, password });
  }

  async guestLogin() {
    await this.startSession('guest');
  }

  private async startSession(kind: string, body?: unknown) {
    await this.ready;
    await api('auth/session/');
    const session = await api<{ name: string }>(`auth/${kind}/`, 'POST', body);
    this.clearCaches();
    this.name.set(session.name);
    this.member.set(kind === 'login');
  }

  async signUp(email: string, password: string, name: string) {
    await api('auth/session/');
    await api('auth/signup/', 'POST', { email, password, name });
  }

  rename(name: string) {
    this.name.set(name);
  }
  async deleteAccount(password: string, confirmation: string) {
    await api('auth/delete/', 'POST', { password, confirmation });
    this.clearCaches();
    this.name.set(null);
  }

  async logout() {
    await api('auth/logout/', 'POST');
    this.clearCaches();
    this.name.set(null);
  }

  private clearCaches() {
    this.member.set(false);
    this.tasks.clearCache();
    this.contacts.clearCache();
  }

  async getUserName() {
    await this.ready;
    return this.userName();
  }
}
