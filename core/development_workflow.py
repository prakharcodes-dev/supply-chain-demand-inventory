"""Request-aware project editing backed by the configured local Ollama model."""
from __future__ import annotations

import json
import os
import re
import difflib
from pathlib import Path

from core.project_operations import ConfirmationRequired, ProjectOperationError, ProjectOperations


class DevelopmentWorkflow:
    """Generate, validate, and safely apply project changes from a user request."""

    EXPLANATION_ONLY = re.compile(
        r"^\s*(?:explain|describe|teach me|how (?:do|can|does|to)\b|what (?:is|does|are)\b|"
        r"show me an example|give me an example|provide an example)\b", re.I,
    )
    EDIT_VERBS = re.compile(
        r"\b(?:implement|edit|update|fix|debug|improve|refactor|optimi[sz]e|add|modify|change|migrate|convert)\b", re.I,
    )
    CREATE_VERBS = re.compile(r"\b(?:create|build|make|generate|write|develop)\b", re.I)
    EDIT_SUBJECTS = re.compile(
        r"\b(?:website|web ?app|web ?site|frontend|backend|project|application|app|software|"
        r"program|code|bug|feature|source|files?|script|page|component|function|class|tests?|"
        r"documentation|docs?|readme|configuration|config)\b", re.I,
    )
    CREATE_ARTIFACTS = re.compile(
        r"\b(?:website|web ?app|web ?site|frontend|backend|project|application|app|software|"
        r"program|files?|script|page|dashboard|interface|ui|api|service|module|library|package|tool|cli|"
        r"tests?|documentation|docs?|readme|configuration|config)\b", re.I,
    )
    TEST_REQUEST = re.compile(r"\b(?:run|execute|start)\b.{0,60}\btests?\b|\btest\s+(?:the\s+)?(?:project|application|app|website|code)\b", re.I)
    SYSTEM_PROMPT = (
        "You are Jarvius's project implementation planner. Return only one valid JSON object with this schema: "
        '{"summary":"short factual summary","files":[{"path":"relative/path","content":"complete UTF-8 file content"}]}. '
        "Use only files needed for the user's request. Include complete replacement contents for each changed file, "
        "not patches, snippets, markdown fences, TODO placeholders, or claims that changes were already applied. "
        "Preserve existing features and unrelated sections using the supplied project context. "
        "Do not invent project capabilities or backend behavior. If the request only needs an explanation, do not use this workflow."
    )

    def __init__(self, default_root=None):
        self.default_root = Path(default_root or os.environ.get("JARVIUS_PROJECT_ROOT") or Path.cwd()).expanduser().resolve()
        self._pending = None

    @classmethod
    def is_implementation_request(cls, request):
        text = str(request or "").strip()
        if not text:
            return False
        if cls.EXPLANATION_ONLY.search(text) and not re.search(
            r"\b(?:and|then|also)\s+(?:create|build|make|implement|edit|update|fix|debug|improve|refactor|"
            r"optimi[sz]e|add|modify|change|generate|write|develop|migrate|convert)\b", text, re.I,
        ):
            return False
        if cls.EDIT_VERBS.search(text) and cls.EDIT_SUBJECTS.search(text):
            return True
        return bool(cls.CREATE_VERBS.search(text) and cls.CREATE_ARTIFACTS.search(text))

    def has_pending_confirmation(self):
        return self._pending is not None

    @property
    def pending_kind(self):
        return self._pending.get("kind", "changes") if self._pending else None

    @classmethod
    def is_test_request(cls, request):
        text = str(request or "").strip()
        if cls.EXPLANATION_ONLY.search(text):
            return False
        return bool(cls.TEST_REQUEST.search(text))

    @staticmethod
    def _bounded_history(history):
        bounded = []
        for turn in (history or [])[-2:]:
            if not isinstance(turn, dict):
                continue
            user = turn.get("user")
            assistant = turn.get("assistant")
            if isinstance(user, str) and isinstance(assistant, str):
                bounded.append({"user": user[-700:], "assistant": assistant[-1200:]})
        return bounded

    def request_tests(self, request):
        if self._pending:
            return "A project operation is awaiting confirmation. Reply yes to proceed or no to cancel it."
        try:
            operations = self._workspace_for_request(request)
            command = operations.test_command()
        except (ProjectOperationError, OSError) as exc:
            return f"I couldn't start project tests: {exc}"
        self._pending = {"kind": "tests", "operations": operations, "command": command}
        return (
            "Running project tests executes project code and needs your confirmation. "
            f"No command has run yet. Proposed command: {' '.join(command)}. "
            "Reply yes to run it or no to cancel."
        )

    def _workspace_for_request(self, request):
        # Explicit absolute directory paths in the user's own request select that
        # project. Otherwise, the configured project root/current workspace is used.
        patterns = (
            r"(?i)[\"']([A-Z]:[\\/][^\"'\r\n]+)[\"']",
            r"(?i)\b(?:project|directory|folder)\s+(?:at\s+|in\s+)?([A-Z]:[\\/][^\s,;<>\"|?*]+)",
            r"(?<!\w)/(?:[^\s<>\"|?*]+/)*[^\s<>\"|?*]+",
        )
        for pattern in patterns:
            for match in re.finditer(pattern, str(request)):
                candidate_text = (match.group(1) if match.lastindex else match.group(0)).rstrip(".,;:!?)]}'\"")
                candidate = Path(candidate_text).expanduser()
                try:
                    if candidate.is_file():
                        candidate = candidate.parent
                    if candidate.is_dir():
                        return ProjectOperations(candidate)
                except (OSError, ProjectOperationError):
                    continue
        return ProjectOperations(self.default_root)

    @staticmethod
    def _parse_plan(response):
        text = str(response or "").strip()
        if text.startswith((
            "I can't reach Ollama", "Ollama is taking", "Ollama did not", "Ollama model ",
            "Ollama setup issue", "Ollama returned", "Ollama request failed",
        )):
            raise ProjectOperationError(text)
        incomplete_markers = ("may be incomplete", "output limit", "Generation ended before Ollama")
        if any(marker.casefold() in text.casefold() for marker in incomplete_markers):
            raise ProjectOperationError("Ollama marked its response incomplete; no project files were changed.")
        if text.startswith("```"):
            text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.I)
        try:
            plan = json.loads(text)
        except (TypeError, ValueError) as exc:
            raise ProjectOperationError("Ollama did not return a complete, valid project plan; no files were changed.") from exc
        if not isinstance(plan, dict) or not isinstance(plan.get("files"), list):
            raise ProjectOperationError("Ollama's project plan is missing its files list; no files were changed.")
        return plan

    @staticmethod
    def _confirmation_reply(text):
        normalized = re.sub(r"[^a-z\s]", "", str(text or "").casefold()).strip()
        yes = {"yes", "y", "confirm", "approve", "go ahead", "proceed", "do it"}
        no = {"no", "n", "cancel", "stop", "dont", "do not"}
        return "yes" if normalized in yes else "no" if normalized in no else None

    def handle_request(self, request, ollama, history=None, *, require_confirmation=False):
        """Generate a structured plan and apply only safe, validated file changes."""
        if self._pending:
            return "A project change is awaiting confirmation. Reply yes to apply it or no to cancel it."
        try:
            operations = self._workspace_for_request(request)
            context = operations.project_context(request)
            prompt = (
                "USER REQUEST:\n" + str(request).strip() + "\n\n" + context +
                "\n\nReturn the exact requested source files as complete content in the required JSON object. "
                "Use project-relative paths. Include every required file for a multi-file result."
            )
            raw = ollama.generate(
                prompt, history=self._bounded_history(history),
                system_prompt=self.SYSTEM_PROMPT, json_mode=True,
            )
            plan = self._parse_plan(raw)
            changes = operations.validate_changes(plan["files"])
            summary = str(plan.get("summary") or "Prepared project changes.").strip()
            existing = [item["path"] for item in changes if operations.resolve(item["path"]).exists()]
            run_tests_after = self.is_test_request(request)
            if existing or require_confirmation:
                self._pending = {
                    "kind": "changes", "operations": operations, "changes": changes,
                    "summary": summary, "run_tests_after": run_tests_after,
                }
                review = self._preview(operations, changes, existing)
                reason = "Existing files would be replaced" if existing else "Voice-requested file creation needs confirmation"
                return f"{summary}\n\n{reason}: {', '.join(existing or [item['path'] for item in changes])}. Nothing has been changed yet.\nReply yes to apply or no to cancel.\n\n{review}"
            return self._apply(operations, changes, summary, run_tests_after=run_tests_after)
        except (ProjectOperationError, OSError) as exc:
            return f"I couldn't safely implement that project request: {exc}"

    def resolve_confirmation(self, response):
        if not self._pending:
            return "There is no project change waiting for confirmation."
        answer = self._confirmation_reply(response)
        if answer is None:
            return "Please reply yes to apply the listed project changes, or no to cancel them."
        pending = self._pending
        self._pending = None
        if answer == "no":
            if pending.get("kind") == "tests":
                return "Project test run cancelled. No tests were run."
            return "Project changes cancelled. No files were changed."
        if pending.get("kind") == "tests":
            try:
                result = pending["operations"].run_tests(confirmed=True)
            except (ProjectOperationError, OSError) as exc:
                return f"Project tests could not be completed: {exc}"
            status = "passed" if result["returncode"] == 0 else "failed"
            output = "\n".join(part for part in (result["stdout"], result["stderr"]) if part).strip()
            return f"Project tests {status} (exit {result['returncode']}): {' '.join(result['command'])}\n{output}".rstrip()
        return self._apply(
            pending["operations"], pending["changes"], pending["summary"], confirmed=True,
            run_tests_after=pending.get("run_tests_after", False),
        )

    @staticmethod
    def _preview(operations, changes, existing):
        names = {path.casefold() for path in existing}
        excerpts = []
        remaining = 5000
        for item in changes:
            if remaining <= 0:
                break
            if item["path"].casefold() in names:
                old_content = operations.read_file(item["path"])
                diff = difflib.unified_diff(
                    old_content.splitlines(keepends=True), item["content"].splitlines(keepends=True),
                    fromfile=f"a/{item['path']}", tofile=f"b/{item['path']}",
                )
                label = "replacement diff"
                content = "".join(diff)
            else:
                label = "new file preview"
                content = item["content"]
            excerpt = content[:min(1600, remaining)]
            excerpts.append(f"--- {item['path']} ({label}) ---\n{excerpt}")
            remaining -= len(excerpt)
        return "\n\n".join(excerpts)

    def _apply(self, operations, changes, summary, confirmed=False, run_tests_after=False):
        try:
            written = operations.write_changes(changes, confirmed=confirmed)
            checks = operations.check_files(written)
        except (ProjectOperationError, OSError) as exc:
            return f"Project write failed: {exc}"
        lines = [f"{summary}", "Files written:"]
        lines.extend(f"- {path}" for path in written)
        lines.append("Static checks:")
        lines.extend(f"- {result['path']}: {result['output']}" for result in checks)
        if not all(result["ok"] for result in checks):
            lines.append("Some checks failed; review the results before treating this implementation as complete.")
        elif run_tests_after:
            try:
                command = operations.test_command()
                self._pending = {"kind": "tests", "operations": operations, "command": command}
                lines.append(
                    f"Project tests require approval because they execute project code. No tests have run. "
                    f"Proposed command: {' '.join(command)}. Reply yes to run or no to cancel."
                )
            except ProjectOperationError as exc:
                lines.append(f"Project tests were requested but could not be prepared: {exc}")
        else:
            lines.append("Project tests were not run automatically because they execute project code. Ask Jarvius to run them when you are ready.")
        return "\n".join(lines)
