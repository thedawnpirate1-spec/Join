// @vitest-environment jsdom
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { ActivityFeed } from './activity-feed';
import { activeBoard } from './workspace';

const request = vi.fn<typeof fetch>();
const event = {
  id: 2,
  kind: 'moved' as const,
  actor: 'Ada',
  created_at: '2026-12-16T12:00:00Z',
  status: 'done' as const,
  from_status: 'todo' as const,
  position: 0,
  from_position: 2,
};
const page = (id: number) => Response.json({ results: [{ ...event, id }], next_before: id });

beforeEach(() => {
  vi.stubGlobal('fetch', request);
});

afterEach(() => {
  vi.unstubAllGlobals();
  request.mockReset();
  activeBoard.set(null);
});

it('describes creation, column changes and one-based reordering', () => {
  const feed = new ActivityFeed('a');
  expect(feed.describe({ ...event, kind: 'created', from_status: null, from_position: null })).toBe(
    'created this task in Done',
  );
  expect(feed.describe(event)).toBe('moved this task from To do to Done');
  expect(feed.describe({ ...event, from_status: 'done' })).toContain('from position 3 to 1');
});

it('retries the same older page after a temporary failure without losing loaded rows', async () => {
  const feed = new ActivityFeed('a');
  request
    .mockResolvedValueOnce(page(2))
    .mockResolvedValueOnce(new Response(null, { status: 503 }))
    .mockResolvedValueOnce(page(1));
  await feed.toggle();
  await feed.load(true);
  expect(feed.rows()).toEqual([event]);
  expect(feed.error()).toContain('Could not load');
  await feed.load(true);
  expect(request.mock.calls[2][0]).toBe('/api/join/tasks/a/activity/?before=2');
  expect(feed.rows().map((row) => row.id)).toEqual([2, 1]);
  expect(feed.error()).toBe('');
});

it.each([401, 403, 404])('clears inaccessible history on %i', async (status) => {
  const feed = new ActivityFeed('a');
  request.mockResolvedValueOnce(page(2)).mockResolvedValueOnce(new Response(null, { status }));
  await feed.toggle();
  await feed.load(true);
  expect(feed.rows()).toEqual([]);
  expect(feed.before()).toBeNull();
  expect(feed.error()).toContain('unavailable');
});

it('discards the previous response after closing and reopening', async () => {
  const feed = new ActivityFeed('a');
  let finish!: (response: Response) => void;
  request
    .mockReturnValueOnce(
      new Promise<Response>((resolve) => {
        finish = resolve;
      }),
    )
    .mockResolvedValueOnce(page(2));
  const pending = feed.toggle();
  await feed.toggle();
  await feed.toggle();
  finish(page(1));
  await pending;
  expect(feed.rows()).toEqual([event]);
  expect(feed.before()).toBe(2);
});

it('discards responses after a board switch', async () => {
  const feed = new ActivityFeed('a');
  request.mockResolvedValueOnce(page(2));
  const pending = feed.toggle();
  activeBoard.set('other');
  await pending;
  expect(feed.rows()).toEqual([]);
});
