import { DatePipe } from '@angular/common';
import { Component, computed, effect, input, untracked } from '@angular/core';
import { CommentThread } from '../core/services/comment-thread';
import { activeTeam, readOnly, unavailable } from '../core/services/workspace';

@Component({
  selector: 'app-task-comments',
  imports: [DatePipe],
  templateUrl: './task-comments.html',
  styleUrl: './task-comments.scss',
})
export class TaskComments {
  readonly taskId = input.required<string>();
  readonly readOnly = readOnly;
  // The thread constructor also reads the active board signal, so a switch replaces all state.
  readonly thread = computed(() =>
    activeTeam() && !unavailable() ? new CommentThread(this.taskId()) : null,
  );

  closePicker(event: Event, thread: CommentThread, editor: HTMLTextAreaElement) {
    if (thread.options() === null) return;
    event.stopPropagation();
    thread.cancelPicker();
    editor.focus();
  }

  constructor() {
    effect(() => {
      const current = this.thread();
      if (current) untracked(() => void current.load());
    });
  }
}
