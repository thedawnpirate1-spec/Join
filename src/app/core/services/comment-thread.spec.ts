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
  expect(JSON.parse(String(request.mock.calls[1][1]?.body))).toEqual({
    text: 'Done',
    request_id: expect.any(String),
  });
  await thread.load();
  expect(request.mock.calls[2][0]).toBe('/api/join/tasks/a/comments/?after=1');
  expect(thread.rows().map((item) => item.id)).toEqual([1, 2, 3]);
  expect(thread.more()).toBe(false);
});

it('keeps both directions independent when opening a mention', async () => {
  const thread = new CommentThread('a', 8);
  request
    .mockResolvedValueOnce(
      Response.json({ results: [{ ...row, id: 8 }], previous_before: 8, next_after: 8 }),
    )
    .mockResolvedValueOnce(page())
    .mockResolvedValueOnce(page([{ ...row, id: 10 }]));
  await thread.load();
  await thread.load(true);
  await thread.load();
  expect(request.mock.calls.map(([url]) => String(url).split('?')[1])).toEqual([
    'after=7',
    'before=8',
    'after=8',
  ]);
  expect(thread.rows().map((r) => r.id)).toEqual([1, 8, 10]);
  expect(thread.before()).toBeNull();
  expect(thread.more()).toBe(false);
});

it('falls back to the first page when a target is missing', async () => {
  const thread = new CommentThread('a', 8);
  request.mockResolvedValueOnce(page([])).mockResolvedValueOnce(page());
  await thread.load();
  expect(thread.error()).toContain('Comment unavailable');
  expect(thread.rows()).toEqual([row]);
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
    expect(readOnly()).toBe(status === 403);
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

it('uses a fresh request ID for edited drafts and intentional repeat posts', async () => {
  const thread = new CommentThread('a');
  request
    .mockResolvedValueOnce(page())
    .mockResolvedValueOnce(new Response(null, { status: 503 }))
    .mockResolvedValueOnce(Response.json({ ...row, id: 2 }))
    .mockResolvedValueOnce(Response.json({ ...row, id: 3 }));
  await thread.load();
  for (const text of ['Draft', 'Ready', 'Ready']) {
    thread.draft.set(text);
    await thread.post();
  }
  const ids = request.mock.calls
    .slice(1)
    .map((call) => JSON.parse(String(call[1]?.body)).request_id);
  expect(new Set(ids).size).toBe(3);
});

const sameName = (id: number) => ({ id, name: 'Sam', role: 'member', self: false });
const roster = () =>
  Response.json([
    { id: 'outside', role: 'owner', people: [sameName(1)] },
    {
      id: 'studio',
      role: 'member',
      people: [{ ...sameName(2), self: true }, sameName(3), sameName(4)],
    },
  ]);

it('selects by membership even with duplicate names and clears a stale choice on conflict', async () => {
  const thread = new CommentThread('a');
  request
    .mockResolvedValueOnce(page())
    .mockResolvedValueOnce(roster())
    .mockResolvedValueOnce(new Response(null, { status: 409 }));
  await thread.load();
  thread.draft.set('Review');
  await thread.openPicker();
  expect(thread.options()?.map((person) => person.id)).toEqual([3, 4]);
  thread.choose(1);
  thread.choose(2);
  thread.choose(4);
  thread.choose(4);
  expect(thread.selected().map((person) => person.id)).toEqual([4]);
  await thread.post();
  expect(JSON.parse(String(request.mock.calls[2][1]?.body))).toEqual({
    text: 'Review',
    mention_ids: [4],
    request_id: expect.any(String),
  });
  expect(thread.error()).toContain('Select mentions again');
  expect(thread.draft()).toBe('Review');
  expect(thread.selected()).toEqual([]);
  expect(thread.rows()).toEqual([row]);
});

it('ignores a cancelled roster lookup and blocks a downgraded author', async () => {
  const thread = new CommentThread('a');
  request
    .mockResolvedValueOnce(page())
    .mockResolvedValueOnce(roster())
    .mockResolvedValueOnce(
      Response.json([{ id: 'studio', role: 'viewer', people: [sameName(4)] }]),
    );
  await thread.load();
  const loading = thread.openPicker();
  thread.cancelPicker();
  await loading;
  expect(thread.options()).toBeNull();
  await thread.openPicker();
  expect(thread.blocked()).toBe(true);
  expect(thread.options()).toBeNull();
  expect(thread.rows()).toEqual([]);
});

it('ignores a late permission response after a board switch', async () => {
  const thread = new CommentThread('a');
  request.mockResolvedValueOnce(Response.json([]));
  const pending = thread.checkAccess();
  activeBoard.set('other');
  await pending;
  expect(readOnly()).toBe(false);
  expect(thread.blocked()).toBe(false);
});

it('does not restrict a new dialog after the first one closes', async () => {
  const thread = new CommentThread('a');
  request.mockResolvedValueOnce(Response.json([]));
  const pending = thread.checkAccess();
  thread.dispose();
  await pending;
  expect(readOnly()).toBe(false);
});

it('keeps mention IDs across transient failures and clears them after a confirmed post', async () => {
  const thread = new CommentThread('a');
  request
    .mockResolvedValueOnce(page())
    .mockResolvedValueOnce(roster())
    .mockResolvedValueOnce(new Response(null, { status: 503 }))
    .mockResolvedValueOnce(Response.json({ ...row, id: 2, mentions: [sameName(3)] }));
  await thread.load();
  thread.draft.set('Review');
  await thread.openPicker();
  thread.choose(3);
  await thread.post();
  expect(thread.selected()[0].id).toBe(3);
  await thread.post();
  expect(thread.selected()).toEqual([]);
  expect(thread.rows()[1].mentions[0].id).toBe(3);
  expect(request.mock.calls[2][1]?.body).toBe(request.mock.calls[3][1]?.body);
});

const limited = () =>
  Response.json({ detail: 'Too many' }, { status: 429, headers: { 'Retry-After': '3' } });

it('keeps the same draft and recipients until one manual retry after the full delay', async () => {
  vi.useFakeTimers();
  try {
    const thread = new CommentThread('a');
    request
      .mockResolvedValueOnce(page())
      .mockResolvedValueOnce(roster())
      .mockResolvedValueOnce(limited())
      .mockResolvedValueOnce(Response.json({ ...row, id: 2 }));
    await thread.load();
    thread.draft.set('Ready');
    await thread.openPicker();
    thread.choose(3);
    await thread.post();
    expect(thread.canPost()).toBe(false);
    expect(thread.draft()).toBe('Ready');
    expect(thread.selected()[0].id).toBe(3);
    vi.advanceTimersByTime(2999);
    await thread.post();
    expect(request).toHaveBeenCalledTimes(3);
    vi.advanceTimersByTime(1);
    expect(thread.canPost()).toBe(true);
    expect(request).toHaveBeenCalledTimes(3);
    await Promise.all([thread.post(), thread.post()]);
    expect(request).toHaveBeenCalledTimes(4);
    expect(request.mock.calls[2][1]?.body).toBe(request.mock.calls[3][1]?.body);
    expect(thread.rows()).toHaveLength(2);
    expect(thread.draft()).toBe('');
    expect(thread.selected()).toEqual([]);
  } finally {
    vi.useRealTimers();
  }
});

it.each(['close', 'switch', 'revoke'])(
  'drops retry timers on %s and ignores stale responses',
  async (action) => {
    vi.useFakeTimers();
    try {
      const thread = new CommentThread('a');
      request.mockResolvedValueOnce(page()).mockResolvedValueOnce(limited());
      await thread.load();
      thread.draft.set('Ready');
      const pending = thread.post();
      if (action === 'switch') activeBoard.set('other');
      await pending;
      if (action === 'close') thread.dispose();
      if (action === 'revoke') {
        request.mockResolvedValueOnce(Response.json([]));
        await thread.checkAccess();
        expect(thread.blocked()).toBe(true);
      }
      expect(vi.getTimerCount()).toBe(0);
      expect(thread.canPost()).toBe(false);
      expect(new CommentThread('b').draft()).toBe('');
    } finally {
      vi.useRealTimers();
    }
  },
);
