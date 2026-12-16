// @vitest-environment jsdom
import { afterEach, expect, it, vi } from 'vitest';
import {
  activeBoard,
  activeTeam,
  boardLabel,
  handleSessionMessage,
  Project,
  readOnly,
  selectBoard,
  selectTeam,
  Team,
  unavailable,
  updateBoard,
} from './workspace';

const board = { id: 'notes', name: 'Notes', archived: false };
const project: Project = { id: 'client', name: 'Client', archived: false, boards: [board] };
const team: Team = {
  id: 'studio',
  name: 'Studio',
  role: 'member',
  owner: false,
  people: [],
  members: [],
  successor: null,
  pending: [],
  roster: 'v1',
};

afterEach(() => selectTeam());

it('restores a private selection from a fresh catalog after a rename', () => {
  selectBoard(project, board);
  updateBoard([{ ...project, boards: [{ ...board, name: 'Ideas' }] }]);
  expect(activeTeam()).toBeNull();
  expect(boardLabel()).toBe('Client / Ideas');
  expect(sessionStorage.getItem('joinBoard')).toBe(board.id);
});

it.each(
  [
    [],
    [{ ...project, archived: true }],
    [{ ...project, boards: [{ ...board, archived: true }] }],
  ].map((rows) => ({ rows })),
)('blocks unavailable boards until the catalog confirms restoration ($rows)', ({ rows }) => {
  selectBoard(project, board);
  updateBoard(rows);
  expect(unavailable()).toBe(true);
  expect(activeBoard()).toBe(board.id);
  expect(sessionStorage.getItem('joinBoard')).toBe(board.id);
  updateBoard([project]);
  expect(unavailable()).toBe(false);
  expect(boardLabel()).toBe('Client / Notes');
});

it('keeps the board on a role refresh and clears it on a team switch', () => {
  selectTeam(team);
  selectBoard(project, board);
  selectTeam({ ...team, role: 'viewer' }, true);
  expect(activeBoard()).toBe(board.id);
  expect(readOnly()).toBe(true);
  selectTeam({ ...team, id: 'other' });
  expect(activeBoard()).toBeNull();
  expect(readOnly()).toBe(false);
  expect(sessionStorage.getItem('joinBoard')).toBeNull();
});

it('losing team membership must not silently open the private board on a deep link', () => {
  selectTeam(team);
  selectBoard(project, board);
  selectTeam(undefined, true);
  expect(activeTeam()).toBeNull();
  expect(activeBoard()).toBeNull();
  expect(unavailable()).toBe(true);
  selectTeam();
  expect(unavailable()).toBe(false);
});

it('preserves the selected team and board until a matching tab message triggers revalidation', () => {
  selectTeam(team);
  selectBoard(project, board);
  const reload = vi.fn();
  handleSessionMessage('other', reload);
  expect(reload).not.toHaveBeenCalled();
  handleSessionMessage(team.id, reload);
  expect(reload).toHaveBeenCalledTimes(1);
  expect(sessionStorage.getItem('joinTeam')).toBe(team.id);
  expect(sessionStorage.getItem('joinBoard')).toBe(board.id);
  selectTeam(undefined, true);
  expect(unavailable()).toBe(true);
});

it('clears the workspace before reloading on a session change and ignores unrelated messages', () => {
  selectTeam(team);
  selectBoard(project, board);
  const reload = vi.fn(() => {
    expect(activeTeam()).toBeNull();
    expect(sessionStorage.getItem('joinBoard')).toBeNull();
  });
  handleSessionMessage('changed', reload);
  handleSessionMessage(null, reload);
  handleSessionMessage(team.id, reload);
  expect(reload).toHaveBeenCalledTimes(1);
});

it('clears a stale selection and its warning on logout', () => {
  selectTeam(team);
  selectBoard(project, board);
  updateBoard([]);
  selectTeam();
  expect(sessionStorage.getItem('joinTeam')).toBeNull();
  expect(sessionStorage.getItem('joinBoard')).toBeNull();
  expect(boardLabel()).toBe('');
  expect(unavailable()).toBe(false);
});
