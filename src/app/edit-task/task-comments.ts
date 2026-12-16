import { DatePipe } from '@angular/common';
import {
  Component,
  ElementRef,
  HostListener,
  afterRenderEffect,
  computed,
  effect,
  inject,
  input,
  untracked,
} from '@angular/core';
import { CommentThread } from '../core/services/comment-thread';
import { activeTeam, readOnly, unavailable } from '../core/services/workspace';

@Component({
  selector: 'app-task-comments',
  imports: [DatePipe],
  templateUrl: './task-comments.html',
  styleUrl: './task-comments.scss',
})
export class TaskComments {
  readonly commentId = input<number | null>(null);
  private readonly host = inject<ElementRef<HTMLElement>>(ElementRef);
  readonly taskId = input.required<string>();
  readonly readOnly = readOnly;
  // The thread constructor also reads the active board signal, so a switch replaces all state.
  readonly thread = computed(() =>
    activeTeam() && !unavailable() ? new CommentThread(this.taskId(), this.commentId()) : null,
  );

  closePicker(event: Event, thread: CommentThread, editor: HTMLTextAreaElement) {
    if (thread.options() === null) return;
    event.stopPropagation();
    thread.cancelPicker();
    editor.focus();
  }

  @HostListener('window:focus')
  onFocus() {
    void this.thread()?.checkAccess();
  }

  constructor() {
    let focused: CommentThread | null = null;
    afterRenderEffect(() => {
      const discussion = this.thread();
      if (!discussion?.loaded() || !this.commentId() || focused === discussion) return;
      focused = discussion;
      const article = this.host.nativeElement.querySelector<HTMLElement>(
        'article[aria-current="true"]',
      );
      article?.focus({ preventScroll: true });
      article?.scrollIntoView({ block: 'start' });
    });
    effect((onCleanup) => {
      const current = this.thread();
      if (!current) return;
      untracked(() => void current.load());
      const timer = window.setInterval(() => {
        if (!document.hidden) void current.checkAccess();
      }, 60000);
      onCleanup(() => {
        window.clearInterval(timer);
        current.dispose();
      });
    });
  }
}
