import { signal } from '@angular/core';

export interface Team {
  id: string;
  name: string;
  owner: boolean;
  roster: string;
  members: string[];
  pending: string[];
}

export const activeTeam = signal(sessionStorage.getItem('joinTeam'));
export const activeName = signal(sessionStorage.getItem('joinTeamName'));

export function selectTeam(team?: Team) {
  if (team) {
    sessionStorage.setItem('joinTeam', team.id);
    sessionStorage.setItem('joinTeamName', team.name);
  } else {
    sessionStorage.removeItem('joinTeam');
    sessionStorage.removeItem('joinTeamName');
  }
  activeTeam.set(team?.id ?? null);
  activeName.set(team?.name ?? null);
}
