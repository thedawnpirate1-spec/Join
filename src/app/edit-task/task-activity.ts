import { DatePipe } from '@angular/common';
import { Component, computed, inject, input } from '@angular/core';
import { ActivityFeed } from '../core/services/activity-feed';
import { AuthService } from '../core/services/auth-service';
import { unavailable } from '../core/services/workspace';

@Component({
  selector: 'app-task-activity',
  imports: [DatePipe],
  templateUrl: './task-activity.html',
  styleUrl: './task-activity.scss',
})
export class TaskActivity {
  readonly taskId = input.required<string>();
  private readonly auth = inject(AuthService);
  // A new task or workspace owns a fresh disclosure, including any pending requests.
  readonly feed = computed(() => {
    if (!this.auth.member() || unavailable()) return null;
    return new ActivityFeed(this.taskId());
  });
}
