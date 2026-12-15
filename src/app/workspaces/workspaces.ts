import { Projects } from './projects';
import { TitleCasePipe } from '@angular/common';
import { Component, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { AuthService } from '../core/services/auth-service';
import { activeTeam, Team, Person, selectTeam, unavailable } from '../core/services/workspace';
import { api } from '../core/services/api';

@Component({
  selector: 'app-workspaces',
  imports: [FormsModule, TitleCasePipe, Projects],
  templateUrl: './workspaces.html',
  styleUrl: './workspaces.scss',
})
export class Workspaces {
  private auth = inject(AuthService);
  active = activeTeam;
  unavailable = unavailable;
  catalog = signal('');
  teams = signal<Team[]>([]);
  busy = signal(false);
  message = signal('');
  name = '';
  email = '';
  confirmation = '';
  expanded = signal('');
  leaving = signal('');
  token = sessionStorage.getItem('joinInvite');
  preview = signal<{ name: string; owner: string } | null>(null);

  constructor() {
    if (location.hash) history.replaceState(history.state, '', location.pathname);
    void this.run(async () => {
      if (this.token)
        this.preview.set(
          await api<{ name: string; owner: string }>('teams/preview/', 'POST', {
            token: this.token,
          }),
        );
      return '';
    });
  }

  private async refresh() {
    const teams = await api<Team[]>('teams/');
    this.teams.set(teams);
    const id = activeTeam();
    if (id) {
      const current = teams.find((team) => team.id === id);
      if (current) selectTeam(current, true);
      else this.auth.leftTeam(id);
    }
  }

  async run(action: () => Promise<string | void>) {
    if (this.busy()) return;
    this.busy.set(true);
    this.message.set('');
    try {
      const result = await action();
      if (result === undefined) return;
      await this.refresh();
      this.message.set(result);
    } catch (error) {
      this.message.set(
        error instanceof Error && error.message !== 'Join API request failed'
          ? error.message
          : 'Please check your details and try again.',
      );
      if ([403, 409].includes((error as { status?: number }).status ?? 0)) {
        this.leaving.set('');
        this.confirmation = '';
        this.teams.set([]);
      }
      if (!this.teams().length) {
        try {
          await this.refresh();
        } catch {
          this.message.set('Could not load workspaces. Reload the page to try again.');
        }
      }
    } finally {
      this.busy.set(false);
    }
  }

  open(team?: Team) {
    selectTeam(team);
    location.replace(new URL('summary', document.baseURI));
  }

  create() {
    void this.run(async () => {
      const team = await api<Team>('teams/', 'POST', { name: this.name });
      this.name = '';
      this.manage(team);
      return 'Team created. Open the team board or invite someone below.';
    });
  }

  manage(team: Team) {
    this.expanded.set(this.expanded() === team.id ? '' : team.id);
    this.email = '';
    this.leaving.set('');
    this.confirmation = '';
  }

  change(team: Team, person: Person, action: string) {
    if (
      action === 'transfer' &&
      !confirm(
        'Transfer ownership to ' +
          person.name +
          '? You will become a member and all pending invitations will be revoked.',
      )
    )
      return;
    if (
      action === 'remove' &&
      !confirm('Remove ' + person.name + ' from ' + team.name + '? They will lose board access.')
    )
      return;
    void this.run(async () => {
      await api('teams/' + team.id + '/manage/', 'POST', {
        target: person.id,
        action,
        roster: team.roster,
      });
      return action === 'remove'
        ? 'Member removed.'
        : action === 'transfer'
          ? 'Ownership transferred.'
          : 'Role updated.';
    });
  }

  invite(team: Team, revoke?: string) {
    void this.run(async () => {
      await api('teams/' + team.id + '/' + (revoke ? 'revoke' : 'invite') + '/', 'POST', {
        email: revoke ?? this.email.trim(),
      });
      this.email = '';
      return revoke ? 'Invitation revoked.' : 'Invitation sent. The link expires in seven days.';
    });
  }

  dismiss() {
    this.token = null;
    this.preview.set(null);
    sessionStorage.removeItem('joinInvite');
  }

  accept() {
    void this.run(async () => {
      const team = await api<Team>('teams/accept/', 'POST', { token: this.token });
      this.dismiss();
      this.open(team);
    });
  }

  leave(team: Team) {
    void this.run(async () => {
      await api('teams/' + team.id + '/leave/', 'POST', {
        confirmation: this.confirmation,
        roster: team.roster,
      });
      this.auth.leftTeam(team.id);
      this.manage(team);
      return team.members.length === 1 ? 'Team deleted.' : 'You left the team.';
    });
  }
}
