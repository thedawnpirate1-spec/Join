import { Injectable, EventEmitter } from '@angular/core';
import { api } from './api';
import { Subtask, NewSubtask } from '../models/subtask.model';

/** Manages CRUD operations for subtasks and notifies listeners when a task's subtasks change. */
@Injectable({ providedIn: 'root' })
export class SubtaskService {

  /** Emits the parent task id whenever a subtask is added, updated, or deleted. */
  subtasksChanged = new EventEmitter<string>();

  /** Fetches all subtasks for a task, ordered by creation time. */
  async getSubtasks(taskId: string): Promise<Subtask[]> {
    return api<Subtask[]>('subtasks/?task_id=' + encodeURIComponent(taskId));
  }

  /** Creates a subtask and notifies listeners of the change. */
  async addSubtask(subtask: NewSubtask): Promise<Subtask> {
    const data = await api<Subtask>('subtasks/', 'POST', subtask);
    const created = data as Subtask;
    this.subtasksChanged.emit(created.task_id);
    return created;
  }

  /** Updates a subtask and notifies listeners of the change. */
  async updateSubtask(id: string, changes: Partial<NewSubtask>): Promise<Subtask> {
    const data = await api<Subtask>('subtasks/' + id + '/', 'PATCH', changes);
    const updated = data as Subtask;
    this.subtasksChanged.emit(updated.task_id);
    return updated;
  }

  /** Deletes a subtask and, if the parent task id is known, notifies listeners of the change. */
  async deleteSubtask(id: string, taskId?: string): Promise<void> {
    await api('subtasks/' + id + '/', 'DELETE');
    if (taskId) {
      this.subtasksChanged.emit(taskId);
    }
  }
}
