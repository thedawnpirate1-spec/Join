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

export interface Board {
  id: string;
  name: string;
  archived: boolean;
}
export interface Project extends Board {
  boards: Board[];
}
export const activeBoard = signal(sessionStorage.getItem('joinBoard'));
export const boardLabel = signal('');
export const unavailable = signal(false);

export function selectBoard(project?: Project, board?: Board) {
  if (board) sessionStorage.setItem('joinBoard', board.id);
  else sessionStorage.removeItem('joinBoard');
  activeBoard.set(board?.id ?? null);
  boardLabel.set(project && board ? project.name + ' / ' + board.name : '');
  unavailable.set(false);
}

export function updateBoard(projects: Project[]) {
  if (!activeBoard()) return;
  const project = projects.find(
    (p) => !p.archived && p.boards.some((b) => b.id === activeBoard() && !b.archived),
  );
  const board = project?.boards.find((b) => b.id === activeBoard());
  if (project && board) selectBoard(project, board);
  else unavailable.set(true);
}

// Session changes invalidate all selections. A team change must keep its IDs
// until the route guard can check membership again on the original deep link.
export function handleSessionMessage(message: unknown, reload: () => void) {
  if (message === 'changed') selectTeam();
  else if (!activeTeam() || message !== activeTeam()) return;
  reload();
}

export function selectTeam(team?: Team, refresh = false) {
  const lostAccess = refresh && !!activeTeam() && !team;
  if (!refresh || (team?.id ?? null) !== activeTeam()) selectBoard();
  if (lostAccess) unavailable.set(true);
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
