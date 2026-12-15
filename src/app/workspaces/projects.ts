import { Component, computed, input, OnInit, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { api } from '../core/services/api';
import {
  activeBoard,
  activeTeam,
  Board,
  Project,
  selectBoard,
  selectTeam,
  Team,
  updateBoard,
} from '../core/services/workspace';

@Component({
  selector: 'app-projects',
  imports: [FormsModule],
  templateUrl: './projects.html',
  styleUrls: ['./workspaces.scss', './projects.scss'],
})
export class Projects implements OnInit {
  team = input<Team>();
  canManage = computed(() => !this.team() || this.team()?.owner || this.team()?.role === 'admin');
  projects = signal<Project[]>([]);
  current = activeBoard;
  busy = signal(false);
  message = signal('');
  projectName = '';
  creating = signal('');
  boardName = '';
  editing = signal('');
  newName = '';

  ngOnInit() {
    void this.run();
  }

  async run(path?: string, values?: { name: string } | { archived: boolean }, method = 'POST') {
    if (this.busy()) return;
    this.busy.set(true);
    this.message.set('');
    const teamId = this.team()?.id ?? null;
    try {
      if (path) {
        await api(path, method, values, teamId);
        this.editing.set('');
        if (method === 'POST') {
          if (path === 'projects/') this.projectName = '';
          else this.boardName = '';
          this.creating.set('');
        }
      }
      const rows = await api<Project[]>('projects/', 'GET', undefined, teamId);
      this.projects.set(rows);
      if (teamId === activeTeam()) updateBoard(rows);
      if (path) this.message.set('Changes saved.');
    } catch (error) {
      this.message.set(
        error instanceof Error && error.message !== 'Join API request failed'
          ? error.message
          : 'Could not load or update projects. Refresh and try again.',
      );
    } finally {
      this.busy.set(false);
    }
  }

  open(project: Project, board: Board) {
    selectTeam(this.team());
    selectBoard(project, board);
    location.replace(new URL('summary', document.baseURI));
  }

  rename(item: Board) {
    this.editing.set(item.id);
    this.newName = item.name;
  }

  archive(path: string, item: Board) {
    if (
      !item.archived &&
      !confirm('Archive ' + item.name + '? Affected boards will be unavailable until restored.')
    )
      return;
    void this.run(path, { archived: !item.archived }, 'PATCH');
  }
}
