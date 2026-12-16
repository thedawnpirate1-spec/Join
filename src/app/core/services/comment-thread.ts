import { computed, signal } from '@angular/core';
import { api } from './api';
import { activeBoard, activeTeam, readOnly, unavailable } from './workspace';

interface TaskComment {
  id: number;
  text: string;
  author: string;
  created_at: string;
}

interface CommentPage {
  results: TaskComment[];
  next_after: number | null;
}

/** One dialog instance owns this thread. Never cache drafts across tasks or workspaces. */
export class CommentThread {
  private readonly team = activeTeam();
  private readonly board = activeBoard();
  private readonly path: string;
  private after: number | null = null;
  readonly rows = signal<TaskComment[]>([]);
  readonly draft = signal('');
  readonly busy = signal<'load' | 'post' | null>(null);
  readonly error = signal('');
  readonly blocked = signal(false);
  readonly loaded = signal(false);
  readonly more = signal(false);
  readonly canPost = computed(
    () =>
      this.current() &&
      this.loaded() &&
      !readOnly() &&
      !this.busy() &&
      !!this.draft().trim() &&
      this.draft().length <= 2000,
  );

  constructor(taskId: string) {
    this.path = 'tasks/' + taskId + '/comments/';
  }

  private current() {
    return (
      !!this.team &&
      this.team === activeTeam() &&
      this.board === activeBoard() &&
      !unavailable() &&
      !this.blocked()
    );
  }

  async load() {
    if (!this.current() || this.busy() || (this.loaded() && !this.more())) return;
    this.busy.set('load');
    this.error.set('');
    try {
      const query = this.after === null ? '' : '?after=' + this.after;
      const page = await api<CommentPage>(this.path + query);
      if (!this.current()) return;
      this.merge(page.results);
      this.after = page.next_after;
      this.more.set(this.after !== null);
      this.loaded.set(true);
    } catch (error) {
      this.failed(error, 'Could not load comments. Try again.');
    } finally {
      this.busy.set(null);
    }
  }

  async post() {
    if (!this.canPost()) return;
    this.busy.set('post');
    this.error.set('');
    const draft = this.draft();
    try {
      const row = await api<TaskComment>(this.path, 'POST', { text: draft.trim() });
      if (!this.current()) return;
      this.merge([row]);
      if (this.draft() === draft) this.draft.set('');
    } catch (error) {
      this.failed(error, 'Could not confirm your post. Check the thread before retrying.');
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
    if ([401, 403, 404].includes((error as { status?: number })?.status ?? 0)) {
      this.rows.set([]);
      this.blocked.set(true);
      this.error.set('Comments unavailable. Copy any draft and refresh the board.');
    } else {
      this.error.set(message);
    }
  }
}
