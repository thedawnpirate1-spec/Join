import { signal } from '@angular/core';

export type Role = 'owner' | 'admin' | 'member' | 'viewer';
export interface Person {
  id: number;
  name: string;
  role: Role;
  self: boolean;
}

export interface Team {
  people: Person[];
  successor: string | null;
  role: Role;
  id: string;
  name: string;
  owner: boolean;
  roster: string;
  members: string[];
  pending: string[];
}

export const activeTeam = signal(sessionStorage.getItem('joinTeam'));
export const readOnly = signal(false);
export const activeName = signal(sessionStorage.getItem('joinTeamName'));

export function selectTeam(team?: Team) {
  if (team) {
    sessionStorage.setItem('joinTeam', team.id);
    sessionStorage.setItem('joinTeamName', team.name);
  } else {
    sessionStorage.removeItem('joinTeam');
    sessionStorage.removeItem('joinTeamName');
  }
  readOnly.set(team?.role === 'viewer');
  activeTeam.set(team?.id ?? null);
  activeName.set(team?.name ?? null);
}
