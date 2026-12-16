import { signal } from '@angular/core';
import { TaskStatus } from '../models/task.model';
import { api } from './api';
import { activeBoard, activeTeam, unavailable } from './workspace';

interface Activity {
  id: number;
  kind: 'created' | 'moved';
  actor: string;
  created_at: string;
  status: TaskStatus;
  from_status: TaskStatus | null;
  position: number;
  from_position: number | null;
}

interface ActivityPage {
  results: Activity[];
  next_before: number | null;
}

const labels: Record<TaskStatus, string> = {
  todo: 'To do',
  in_progress: 'In progress',
  await_feedback: 'Await feedback',
  done: 'Done',
};

export class ActivityFeed {
  private generation = 0;
  private readonly team = activeTeam();
  private readonly board = activeBoard();
  readonly open = signal(false);
  readonly busy = signal(false);
  readonly error = signal('');
  readonly rows = signal<Activity[]>([]);
  readonly before = signal<number | null>(null);

  constructor(private readonly task: string) {}

  private current() {
    return this.team === activeTeam() && this.board === activeBoard() && !unavailable();
  }

  describe(row: Activity) {
    const column = labels[row.status];
    if (row.kind === 'created') return 'created this task in ' + column;
    if (row.from_status && row.from_status !== row.status) {
      return 'moved this task from ' + labels[row.from_status] + ' to ' + column;
    }
    return (
      'moved this task in ' +
      column +
      ' from position ' +
      ((row.from_position ?? 0) + 1) +
      ' to ' +
      (row.position + 1)
    );
  }

  async toggle() {
    if (!this.current()) return;
    this.open.update((open) => !open);
    if (this.open()) {
      await this.load();
    } else {
      this.generation++;
      this.busy.set(false);
      this.rows.set([]);
      this.before.set(null);
    }
  }

  async load(older = false) {
    if (!this.current() || !this.open() || this.busy() || (older && !this.before())) return;
    const generation = ++this.generation;
    this.busy.set(true);
    this.error.set('');
    try {
      const cursor = older ? '?before=' + this.before() : '';
      const page = await api<ActivityPage>('tasks/' + this.task + '/activity/' + cursor);
      if (!this.current() || generation !== this.generation) return;
      this.rows.update((rows) => (older ? [...rows, ...page.results] : page.results));
      this.before.set(page.next_before);
    } catch (error) {
      if (!this.current() || generation !== this.generation) return;
      const status = (error as { status?: number })?.status;
      const denied = [401, 403, 404].includes(status ?? 0);
      if (denied) {
        this.rows.set([]);
        this.before.set(null);
      }
      this.error.set(
        denied ? 'Activity unavailable. Check your access.' : 'Could not load activity. Try again.',
      );
    } finally {
      if (generation === this.generation) this.busy.set(false);
    }
  }
}
