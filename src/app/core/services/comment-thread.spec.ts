// @vitest-environment jsdom
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { CommentThread } from './comment-thread';
import { activeBoard, activeTeam, readOnly, unavailable } from './workspace';

const request = vi.fn<typeof fetch>();
const row = { id: 1, author: 'Ada', text: 'Ready', created_at: '2026-12-16T12:00:00Z' };
const page = (results = [row], next_after: number | null = null) =>
  Response.json({ results, next_after });

beforeEach(() => {
  vi.stubGlobal('fetch', request);
  activeTeam.set('studio');
  sessionStorage.setItem('joinTeam', 'studio');
});

afterEach(() => {
  vi.unstubAllGlobals();
  request.mockReset();
  sessionStorage.clear();
  activeTeam.set(null);
  activeBoard.set(null);
  readOnly.set(false);
  unavailable.set(false);
});

it('loads one page at a time and merges a new post without duplicates or gaps', async () => {
  const thread = new CommentThread('a');
  const posted = { ...row, id: 3, text: 'Done' };
  request
    .mockResolvedValueOnce(page([row], 1))
    .mockResolvedValueOnce(Response.json(posted))
    .mockResolvedValueOnce(page([{ ...row, id: 2 }, posted]));
  await thread.load();
  thread.draft.set(' Done ');
  await Promise.all([thread.post(), thread.post()]);
  expect(thread.draft()).toBe('');
  expect(request).toHaveBeenCalledTimes(2);
  expect(request.mock.calls[1][1]?.body).toBe('{"text":"Done"}');
  await thread.load();
  expect(request.mock.calls[2][0]).toBe('/api/join/tasks/a/comments/?after=1');
  expect(thread.rows().map((item) => item.id)).toEqual([1, 2, 3]);
  expect(thread.more()).toBe(false);
});

it('retains the draft and allows retry after a transient error', async () => {
  const thread = new CommentThread('a');
  request
    .mockResolvedValueOnce(page())
    .mockResolvedValueOnce(new Response(null, { status: 503 }))
    .mockResolvedValueOnce(Response.json({ ...row, id: 2 }));
  await thread.load();
  thread.draft.set('Ready');
  await thread.post();
  expect(thread.error()).toBeTruthy();
  expect(thread.draft()).toBe('Ready');
  await thread.post();
  expect(thread.error()).toBe('');
  expect(thread.draft()).toBe('');
});

it.each([403, 404])(
  'clears inaccessible comments and keeps a copyable draft on %i',
  async (status) => {
    const thread = new CommentThread('a');
    request.mockResolvedValueOnce(page()).mockResolvedValueOnce(new Response(null, { status }));
    await thread.load();
    thread.draft.set('Note');
    await thread.post();
    expect(thread.blocked()).toBe(true);
    expect(thread.rows()).toEqual([]);
    expect(thread.draft()).toBe('Note');
    await thread.post();
    expect(request).toHaveBeenCalledTimes(2);
  },
);

it('keeps late results and drafts out of a different task or board', async () => {
  const first = new CommentThread('a');
  first.draft.set('Only on A');
  const second = new CommentThread('b');
  request.mockResolvedValueOnce(page());
  const loading = first.load();
  activeBoard.set('another');
  await loading;
  expect(first.rows()).toEqual([]);
  expect(second.rows()).toEqual([]);
  expect(second.draft()).toBe('');
  await first.post();
  expect(request).toHaveBeenCalledTimes(1);
});

it('blocks blank input and viewer posts', async () => {
  const thread = new CommentThread('a');
  request.mockResolvedValueOnce(page());
  await thread.load();
  thread.draft.set('   ');
  await thread.post();
  readOnly.set(true);
  thread.draft.set('Read only');
  await thread.post();
  expect(request).toHaveBeenCalledTimes(1);
});
