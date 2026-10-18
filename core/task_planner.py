from dataclasses import dataclass, field
from datetime import datetime
import threading

from core.console_io import console


@dataclass
class TaskPlan:
    task_id: int
    request: str
    action: str
    steps: list[str]
    current_step: int = 0
    status: str = "planned"
    started_at: datetime = field(default_factory=datetime.now)
    last_update: str = ""


class TaskPlanner:
    """Small, transparent planner for Jarvius's existing supported actions."""

    STEP_TEMPLATES = {
        "open_application": ("Find the requested app or file", "Check the match", "Open it and report the result"),
        "open_file": ("Find matching files", "Confirm which file to open", "Open the selected file"),
        "launch_website": ("Validate the website", "Open it in the default browser", "Report the result"),
        "system_health": ("Collect current system metrics", "Check metrics against health thresholds", "Summarize findings and suggestions"),
        "count_folders": ("Check the requested drive", "Count accessible folders and subfolders", "Report the total and any skipped locations"),
        "real_time_news": ("Fetch relevant news articles", "Summarize the available results", "Report headlines and sources"),
        "search_file": ("Search the computer's mounted drives", "Rank matching files", "Show the best matches"),
        "search_folder": ("Search the computer's mounted drives", "Rank matching folder names", "Show the folder paths"),
        "open_folder": ("Resolve the requested folder or path", "Open it", "Report the result"),
        "open_drive": ("Check the requested drive", "Open the drive", "Report the result"),
        "general_topic": ("Look up the requested topic", "Prepare a concise summary", "Present the result"),
    }

    def __init__(self):
        self._next_id = 1
        self._local = threading.local()
        self._lock = threading.Lock()
        self._latest: TaskPlan | None = None

    @property
    def active(self):
        return getattr(self._local, "active", None)

    @active.setter
    def active(self, task):
        self._local.active = task

    def start(self, request, action, target=""):
        steps = self.STEP_TEMPLATES.get(action)
        if not steps:
            self.active = None
            return None

        with self._lock:
            task_id = self._next_id
            self._next_id += 1
            self.active = TaskPlan(
                task_id=task_id,
                request=str(request).strip(),
                action=action,
                steps=list(steps),
            )
            self._latest = self.active
        suffix = f" — {target}" if target else ""
        console.print(f"[bold cyan][PLAN #{self.active.task_id}][/bold cyan] {self.active.request}{suffix}")
        for index, step in enumerate(self.active.steps, 1):
            console.print(f"[dim]  {index}. {step}[/dim]")
        return self.active

    def step(self, index, detail=None):
        if not self.active or index >= len(self.active.steps):
            return
        self.active.current_step = index
        self.active.status = "in_progress"
        label = self.active.steps[index]
        if detail:
            label = f"{label}: {detail}"
        console.print(f"[cyan][TASK {index + 1}/{len(self.active.steps)}][/cyan] {label}")

    def complete(self, detail="Task completed"):
        if self.active:
            self.active.status = "completed"
            self.active.last_update = detail
            console.print(f"[bold green][TASK #{self.active.task_id} COMPLETE][/bold green] {detail}")

    def fail(self, reason):
        if self.active:
            self.active.status = "failed"
            self.active.last_update = str(reason)
            console.print(f"[bold yellow][TASK #{self.active.task_id} NEEDS ATTENTION][/bold yellow] {reason}")

    def cancel_active(self):
        task = self.active
        if task:
            task.status = "cancelled"
            task.last_update = "You cancelled the task."
            console.print(f"[yellow][TASK #{task.task_id} CANCELLED][/yellow]")
            with self._lock:
                self._latest = task
        self.active = None

    def finish_from_result(self, result):
        if not self.active:
            return
        summary = result.get("spoken_summary") or result.get("message") or "The action failed."
        if result.get("status") == "success":
            self.complete(summary)
        elif result.get("status") == "warning" and result.get("matches"):
            self.active.status = "waiting_for_input"
            self.active.last_update = summary
            console.print(f"[yellow][TASK #{self.active.task_id} WAITING][/yellow] {summary}")
        else:
            self.fail(summary)

    def describe_active(self):
        with self._lock:
            task = self._latest
        if not task:
            return "I don't have an active task right now."
        if task.status == "completed":
            return f"The last task, {task.request}, is complete."
        if task.status == "failed":
            return f"The task, {task.request}, needs attention: {task.last_update}"
        if task.status == "cancelled":
            return f"The task, {task.request}, was cancelled."
        if task.status == "waiting_for_input":
            return f"I'm waiting for your choice: {task.last_update}"
        step = task.steps[task.current_step] if task.steps else "Preparing"
        return f"I'm working on {task.request}. Current step: {step}."
