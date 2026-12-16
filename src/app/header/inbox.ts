import { DatePipe } from '@angular/common';
import { Component, HostListener, OnDestroy, OnInit, signal } from '@angular/core';
import { api } from '../core/services/api';
import { Project, Team, selectBoard, selectTeam } from '../core/services/workspace';

interface Mention {
  team: string;
  board: string | null;
  id: number;
  read: boolean;
  author: string;
  title: string;
  team_name: string;
  created_at: string;
}

interface InboxPage {
  unread: number;
  results: Mention[];
  next_before: number | null;
}

interface Destination {
  team: string;
  board: string | null;
  task: string;
  comment: number;
}

@Component({
  selector: 'app-inbox',
  imports: [DatePipe],
  templateUrl: './inbox.html',
  styleUrl: './inbox.scss',
})
export class Inbox implements OnInit, OnDestroy {
  readonly opened = signal(false);
  readonly page = signal<InboxPage | null>(null);
  readonly error = signal('');
  readonly saving = signal(false);
  readonly loading = signal(false);
  private before: number | null = null;
  private generation = 0;
  private timer?: number;
  private readonly channel =
    typeof BroadcastChannel === 'undefined' ? null : new BroadcastChannel('join-inbox');

  ngOnInit() {
    void this.refresh();
    if (this.channel) this.channel.onmessage = () => void this.refresh(this.before);
    this.timer = window.setInterval(() => {
      if (!document.hidden && !this.loading()) void this.refresh(this.before);
    }, 60000);
  }

  ngOnDestroy() {
    this.generation++;
    this.channel?.close();
    window.clearInterval(this.timer);
  }

  @HostListener('window:focus')
  onFocus() {
    if (!this.loading()) void this.refresh(this.before);
  }

  show(dialog: HTMLDialogElement) {
    this.page.set(null);
    this.opened.set(true);
    dialog.showModal();
    void this.refresh();
  }

  dismiss() {
    this.opened.set(false);
    // Closing a slow request must not navigate away after the dialog is dismissed.
    if (this.saving()) {
      this.generation++;
      this.saving.set(false);
      void this.refresh();
    }
  }

  async refresh(before: number | null = null) {
    if (this.saving()) return;
    const generation = ++this.generation;
    this.loading.set(true);
    this.error.set('');
    try {
      const result = await api<InboxPage>('notifications/' + (before ? '?before=' + before : ''));
      if (generation !== this.generation) return;
      this.before = before;
      this.page.set(result);
    } catch {
      if (generation !== this.generation) return;
      this.page.set(null);
      this.error.set('Could not load notifications. Try again.');
    } finally {
      if (generation === this.generation) this.loading.set(false);
    }
  }

  get olderPage() {
    return this.before !== null;
  }

  private async resolveWorkspace(item: Mention) {
    const teams = await api<Team[]>('teams/');
    const team = teams.find((t) => t.id === item.team);
    if (!team) throw new Error('Membership unavailable');
    const projects = item.board ? await api<Project[]>('projects/', 'GET', undefined, team.id) : [];
    const project = projects.find(
      (p) => !p.archived && p.boards.some((b) => b.id === item.board && !b.archived),
    );
    const board = project?.boards.find((b) => b.id === item.board);
    if (item.board && !board) throw new Error('Board unavailable');
    return { team, project, board };
  }

  async read(item: Mention, open: boolean) {
    if (this.saving() || this.loading()) return;
    const generation = ++this.generation;
    this.saving.set(true);
    this.error.set('');
    try {
      // Resolve the workspace first. The POST still rechecks recipient and archive state.
      const workspace = open ? await this.resolveWorkspace(item) : null;
      if (generation !== this.generation) return;
      const target = await api<Destination>('notifications/' + item.id + '/read/', 'POST');
      if (generation !== this.generation) return;
      this.channel?.postMessage('refresh');
      if (workspace) {
        if (target.team !== item.team || target.board !== item.board)
          throw new Error('Destination changed');
        selectTeam(workspace.team);
        selectBoard(workspace.project, workspace.board);
        // Reload to drop the previous workspace caches and recheck the session and route guard.
        const url = new URL('board', document.baseURI);
        url.searchParams.set('task', target.task);
        url.searchParams.set('comment', String(target.comment));
        location.assign(url);
        return;
      }
    } catch {
      if (generation !== this.generation) return;
      this.page.set(null);
      this.error.set('Could not access this notification. Refresh to check your access.');
      return;
    } finally {
      if (generation === this.generation) this.saving.set(false);
    }
    await this.refresh(this.before);
  }
}
