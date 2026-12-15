import { computed, inject, Injectable, signal } from '@angular/core';
import { selectTeam, activeTeam, Team, activeBoard, Project, updateBoard } from './workspace';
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
  private channel =
    typeof BroadcastChannel === 'undefined' ? null : new BroadcastChannel('join-session');

  constructor() {
    // Tabs share cookies but keep separate board caches. Re-check the route with a fresh session.
    if (this.channel)
      this.channel.onmessage = (event) => {
        if (event.data === 'changed' || (activeTeam() && event.data === activeTeam())) {
          // Keep the team ID until restore detects revoked access and redirects deep links.
          if (event.data === 'changed') selectTeam();
          location.reload();
        }
      };
  }

  async afterReset() {
    this.clearCaches();
    await this.restore();
  }

  private async restore() {
    try {
      const session = await api<{ name: string | null; member: boolean }>('auth/session/');
      if (!session.member) selectTeam();
      else if (activeTeam()) {
        const teams = await api<Team[]>('teams/');
        selectTeam(
          teams.find((team) => team.id === activeTeam()),
          true,
        );
      }
      if (session.member && activeBoard()) updateBoard(await api<Project[]>('projects/'));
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

  async signUp(email: string, name: string) {
    await api('auth/session/');
    await api('auth/signup/', 'POST', { email, name });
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

  leftTeam(id: string) {
    this.channel?.postMessage(id);
    if (activeTeam() === id) {
      selectTeam();
      this.tasks.clearCache();
      this.contacts.clearCache();
    }
  }
  private clearCaches() {
    selectTeam();
    this.channel?.postMessage('changed');
    this.member.set(false);
    this.tasks.clearCache();
    this.contacts.clearCache();
  }

  async getUserName() {
    await this.ready;
    return this.userName();
  }
}
