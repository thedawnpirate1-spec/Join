// @vitest-environment jsdom
import { afterEach, expect, it, vi } from 'vitest';
import { api } from './api';

afterEach(() => {
  vi.unstubAllGlobals();
  sessionStorage.clear();
  document.cookie = 'join_csrf=; Max-Age=0';
});

it('sends the current CSRF token when persisting a board move', async () => {
  document.cookie = 'join_csrf=demo-token';
  const request = vi.fn().mockResolvedValue(new Response(null, { status: 204 }));
  vi.stubGlobal('fetch', request);
  const changes = [{ id: 'a', position: 0, status: 'done' }];
  await expect(api('tasks/positions/', 'POST', changes)).resolves.toBeUndefined();
  expect(request).toHaveBeenCalledWith(
    '/api/join/tasks/positions/',
    expect.objectContaining({
      method: 'POST',
      headers: expect.objectContaining({ 'X-CSRFToken': 'demo-token' }),
      body: JSON.stringify(changes),
    }),
  );
});

it('preserves API errors for the signup form', async () => {
  vi.stubGlobal(
    'fetch',
    vi.fn().mockResolvedValue(Response.json({ detail: 'EMAIL_EXISTS' }, { status: 409 })),
  );
  await expect(api('auth/signup/', 'POST', {})).rejects.toMatchObject({
    message: 'EMAIL_EXISTS',
    status: 409,
  });
});

it('uses the workspace for projects and adds the board only for its data', async () => {
  const request = vi
    .fn()
    .mockImplementation(() => Promise.resolve(new Response(null, { status: 204 })));
  vi.stubGlobal('fetch', request);
  sessionStorage.setItem('joinTeam', 'sample-team');
  sessionStorage.setItem('joinBoard', 'design');
  for (const path of [
    'tasks/',
    'contacts/',
    'subtasks/?task_id=1',
    'projects/',
    'auth/session/',
    'teams/',
  ])
    await api(path);
  expect(request.mock.calls.map(([, options]) => options.headers['X-Join-Team'])).toEqual([
    'sample-team',
    'sample-team',
    'sample-team',
    'sample-team',
    undefined,
    undefined,
  ]);
  expect(request.mock.calls.map(([, options]) => options.headers['X-Join-Board'])).toEqual([
    'design',
    'design',
    'design',
    undefined,
    undefined,
    undefined,
  ]);
});

it('can browse another catalog without changing the open board', async () => {
  const request = vi.fn().mockImplementation(() => Promise.resolve(Response.json([])));
  vi.stubGlobal('fetch', request);
  sessionStorage.setItem('joinTeam', 'studio');
  sessionStorage.setItem('joinBoard', 'design');
  await api('projects/', 'GET', undefined, null);
  await api('projects/', 'GET', undefined, 'other');
  await api('tasks/');
  const headers = request.mock.calls.map(([, options]) => options.headers);
  expect(headers[0]).not.toHaveProperty('X-Join-Team');
  expect(headers[1]['X-Join-Team']).toBe('other');
  expect(headers[1]).not.toHaveProperty('X-Join-Board');
  expect(headers[2]).toMatchObject({ 'X-Join-Team': 'studio', 'X-Join-Board': 'design' });
});
