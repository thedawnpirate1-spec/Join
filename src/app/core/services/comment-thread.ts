import { computed, signal } from '@angular/core';
import { api } from './api';
import {
  activeBoard,
  activeTeam,
  readOnly,
  unavailable,
  type Team,
  type Person,
} from './workspace';

interface TaskComment {
  id: number;
  text: string;
  author: string;
  created_at: string;
  mentions: Pick<Person, 'id' | 'name'>[];
}

interface CommentPage {
  results: TaskComment[];
  next_after: number | null;
  previous_before: number | null;
}

/** One dialog instance owns this thread. Never cache drafts across tasks or workspaces. */
export class CommentThread {
  private readonly team = activeTeam();
  private readonly board = activeBoard();
  private readonly path: string;
  private disposed = false;
  private retryTimer?: ReturnType<typeof setTimeout>;
  readonly waitSeconds = signal<number | null>(null);
  private checking = false;
  private retry?: { payload: string; id: string };
  private after: number | null = null;
  readonly rows = signal<TaskComment[]>([]);
  readonly draft = signal('');
  readonly selected = signal<Person[]>([]);
  readonly options = signal<Person[] | null>(null);
  readonly busy = signal<'load' | 'post' | 'people' | null>(null);
  readonly error = signal('');
  readonly blocked = signal(false);
  readonly loaded = signal(false);
  readonly before = signal<number | null>(null);
  readonly more = signal(false);
  readonly canPost = computed(
    () =>
      this.current() &&
      this.loaded() &&
      !this.waitSeconds() &&
      !readOnly() &&
      !this.busy() &&
      this.options() === null &&
      !!this.draft().trim() &&
      this.draft().length <= 2000,
  );

  constructor(
    taskId: string,
    private readonly target: number | null = null,
  ) {
    this.path = 'tasks/' + taskId + '/comments/';
  }

  private current() {
    return (
      !this.disposed &&
      !!this.team &&
      this.team === activeTeam() &&
      this.board === activeBoard() &&
      !unavailable() &&
      !this.blocked()
    );
  }

  dispose() {
    this.disposed = true;
    this.clearWait();
  }

  private clearWait() {
    clearTimeout(this.retryTimer);
    this.waitSeconds.set(null);
  }

  private waitForRetry(delay: unknown) {
    this.clearWait();
    const seconds =
      typeof delay === 'number' && Number.isSafeInteger(delay) && delay > 0 && delay <= 60
        ? delay
        : 60;
    this.waitSeconds.set(seconds);
    this.retryTimer = setTimeout(() => {
      if (this.current() && !readOnly()) this.waitSeconds.set(0);
    }, seconds * 1000);
  }

  async checkAccess() {
    if (!this.current() || this.checking) return;
    this.checking = true;
    try {
      const teams = await api<Team[]>('teams/');
      if (!this.current()) return;
      const team = teams.find((item) => item.id === this.team);
      if (!team) {
        this.failed({ status: 403 }, '');
      } else if (team.role === 'viewer' && !readOnly()) {
        // Only restrict here. Restoring write access requires a fresh workspace.
        this.clearWait();
        readOnly.set(true);
        this.cancelPicker();
        this.selected.set([]);
        this.error.set('You now have read-only access. Copy any draft before closing.');
      }
    } catch (error) {
      this.failed(error, 'Could not refresh permissions. Check your connection.');
    } finally {
      this.checking = false;
    }
  }

  async load(earlier = false) {
    if (!this.current() || this.busy()) return;
    if (earlier ? !this.before() : this.loaded() && !this.more()) return;
    this.busy.set('load');
    this.error.set('');
    try {
      const target = !this.loaded() ? this.target : null;
      const after = target ? target - 1 : this.after;
      const query = earlier ? '?before=' + this.before() : after === null ? '' : '?after=' + after;
      let page = await api<CommentPage>(this.path + query);
      if (!this.current()) return;
      if (target && page.results[0]?.id !== target) {
        page = await api<CommentPage>(this.path);
        if (!this.current()) return;
        this.error.set('Comment unavailable. Showing the conversation from the start.');
      }
      this.merge(page.results);
      if (earlier || !this.loaded()) this.before.set(page.previous_before ?? null);
      if (!earlier) {
        this.after = page.next_after;
        this.more.set(this.after !== null);
      }
      this.loaded.set(true);
    } catch (error) {
      this.failed(error, 'Could not load comments. Try again.');
    } finally {
      this.busy.set(null);
    }
  }

  async openPicker() {
    if (
      !this.current() ||
      readOnly() ||
      !this.loaded() ||
      this.busy() ||
      this.selected().length >= 100
    ) {
      return;
    }
    this.busy.set('people');
    this.options.set([]);
    try {
      const teams = await api<Team[]>('teams/');
      if (!this.current() || this.options() === null) return;
      const team = teams.find((t) => t.id === this.team);
      if (!team || team.role === 'viewer' || readOnly()) {
        this.failed({ status: 403 }, '');
        return;
      }
      const selected = new Set(this.selected().map((p) => p.id));
      this.options.set(team.people.filter((p) => !p.self && !selected.has(p.id)));
    } catch (error) {
      if (this.options() !== null) {
        this.cancelPicker();
        this.failed(error, 'Could not load teammates. Try again.');
      }
    } finally {
      this.busy.set(null);
    }
  }

  cancelPicker() {
    this.options.set(null);
  }

  choose(id: number) {
    const person = this.options()?.find((p) => p.id === id);
    if (!person || !this.current() || this.busy() || readOnly()) return;
    this.selected.update((people) => [...people, person]);
    this.cancelPicker();
    this.error.set('');
  }

  remove(id: number) {
    if (this.busy()) return;
    this.selected.update((people) => people.filter((p) => p.id !== id));
    this.cancelPicker();
  }

  async post() {
    if (!this.current() || !this.canPost()) return;
    this.clearWait();
    this.busy.set('post');
    this.error.set('');
    const draft = this.draft();
    try {
      const ids = this.selected().map((p) => p.id);
      const body = { text: draft.trim(), ...(ids.length ? { mention_ids: ids } : {}) };
      const payload = JSON.stringify(body);
      if (this.retry?.payload !== payload) this.retry = { payload, id: crypto.randomUUID() };
      const row = await api<TaskComment>(this.path, 'POST', { ...body, request_id: this.retry.id });
      this.retry = undefined;
      if (!this.current()) return;
      this.merge([row]);
      this.selected.set([]);
      if (this.draft() === draft) this.draft.set('');
    } catch (error) {
      const failure = error as { status?: number; retryAfter?: number };
      if (failure?.status === 429) {
        if (this.current() && !readOnly()) this.waitForRetry(failure.retryAfter);
      } else {
        this.failed(error, 'Could not confirm your post. Check the thread before retrying.');
      }
    } finally {
      this.busy.set(null);
    }
  }

  private merge(rows: TaskComment[]) {
    // A locally posted comment can also arrive on a later page.
    const all = new Map(this.rows().map((row) => [row.id, row]));
    for (const row of rows) all.set(row.id, row);
    this.rows.set([...all.values()].sort((a, b) => a.id - b.id));
  }

  private failed(error: unknown, message: string) {
    if (!this.current()) return;
    const status = (error as { status?: number })?.status;
    if ([401, 403, 404].includes(status ?? 0)) {
      this.cancelPicker();
      this.selected.set([]);
      if (status === 401 || status === 403) readOnly.set(true);
      this.rows.set([]);
      this.clearWait();
      this.blocked.set(true);
      this.error.set('Comments unavailable. Copy any draft and refresh the board.');
    } else if (status === 409) {
      this.selected.set([]);
      this.error.set('Team membership changed. Select mentions again before posting.');
    } else {
      this.error.set(message);
    }
  }
}
