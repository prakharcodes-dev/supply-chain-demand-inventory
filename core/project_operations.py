"""Bounded, non-executing file operations for local project work."""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
from html.parser import HTMLParser
from pathlib import Path


class ProjectOperationError(ValueError):
    """A project operation was invalid or outside its authorized workspace."""


class ConfirmationRequired(ProjectOperationError):
    """The requested operation would replace an existing file."""


_SECRET_ASSIGNMENT = re.compile(
    r"(?i)(\b(?:api[_-]?key|access[_-]?token|auth[_-]?token|client[_-]?secret|password|secret)\b"
    r"\s*[:=]\s*)([\"']?)(?!<redacted>|your[_ -]|replace[_ -]|example\b)([A-Za-z0-9_./+=:-]{8,})"
)
_PRIVATE_KEY_BLOCK = re.compile(
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z ]*PRIVATE KEY-----"
)


def redact_secrets(text):
    safe = _PRIVATE_KEY_BLOCK.sub("[REDACTED PRIVATE KEY]", str(text))
    return _SECRET_ASSIGNMENT.sub(lambda match: match.group(1) + match.group(2) + "[REDACTED]", safe)


def contains_secrets(text):
    return bool(_PRIVATE_KEY_BLOCK.search(str(text)) or _SECRET_ASSIGNMENT.search(str(text)))


class ProjectOperations:
    """Operate only within one explicitly selected project directory."""

    EXCLUDED_DIRS = {
        ".git", ".venv", "venv", "env", "node_modules", "__pycache__",
        ".pytest_cache", ".mypy_cache", "dist", "build", ".next", ".aws", ".ssh",
    }
    SECRET_NAMES = {
        ".env", ".env.local", ".env.production", "secrets.json", "credentials.json", "auth.json", "token.json",
        "id_rsa", "id_ed25519", "known_hosts", "jarvius_history.json",
        "jarvius_history.json.undo.json",
    }
    SECRET_SUFFIXES = {".pem", ".key", ".p12", ".pfx"}
    MAX_READ_BYTES = 256 * 1024
    MAX_CONTEXT_CHARS = 12_000

    def __init__(self, root=None):
        configured = root or os.environ.get("JARVIUS_PROJECT_ROOT") or Path.cwd()
        self.root = Path(configured).expanduser().resolve(strict=True)
        if not self.root.is_dir():
            raise ProjectOperationError("The selected project path is not a directory.")

    @staticmethod
    def is_sensitive_path(path):
        return any(
            (part.casefold() in ProjectOperations.SECRET_NAMES or part.casefold().startswith(".env."))
            or Path(part).suffix.casefold() in ProjectOperations.SECRET_SUFFIXES
            for part in Path(path).parts
        )

    def resolve(self, relative_path, *, allow_root=False):
        raw = Path(str(relative_path).strip()).expanduser()
        if not str(relative_path).strip():
            raise ProjectOperationError("A project-relative path is required.")
        candidate = raw if raw.is_absolute() else self.root / raw
        target = candidate.resolve(strict=False)
        try:
            target.relative_to(self.root)
        except ValueError as exc:
            raise ProjectOperationError("The path is outside the authorized project directory.") from exc
        if target == self.root and not allow_root:
            raise ProjectOperationError("A file path is required, not the project root.")
        relative = target.relative_to(self.root)
        if any(part.casefold() in self.EXCLUDED_DIRS for part in relative.parts):
            raise ProjectOperationError("Build, dependency, cache, and Git metadata directories are excluded.")
        if self.is_sensitive_path(relative):
            raise ProjectOperationError("Secret and credential files are excluded from project operations.")
        return target

    def list_files(self, limit=500):
        files = []
        for current, dirs, names in os.walk(self.root, followlinks=False):
            dirs[:] = [name for name in dirs if name.casefold() not in self.EXCLUDED_DIRS]
            for name in sorted(names, key=str.casefold):
                candidate = Path(current) / name
                rel = candidate.relative_to(self.root)
                if self.is_sensitive_path(rel) or candidate.is_symlink():
                    continue
                files.append(rel.as_posix())
                if len(files) >= max(1, int(limit)):
                    return files
        return files

    def file_exists(self, relative_path):
        return self.resolve(relative_path).exists()

    def _read_raw_file(self, relative_path):
        target = self.resolve(relative_path)
        if not target.is_file():
            raise ProjectOperationError(f"File does not exist: {Path(relative_path).as_posix()}")
        if target.stat().st_size > self.MAX_READ_BYTES:
            raise ProjectOperationError("The requested file is too large to include safely in project context.")
        try:
            return target.read_text(encoding="utf-8")
        except UnicodeDecodeError as exc:
            raise ProjectOperationError("The requested file is not UTF-8 text.") from exc

    def read_file(self, relative_path):
        """Read UTF-8 source with credential-like values redacted."""
        return redact_secrets(self._read_raw_file(relative_path))

    def project_context(self, request, max_files=16):
        """Return a bounded tree and relevant source excerpts, omitting secrets."""
        paths = self.list_files()
        terms = set(re.findall(r"[a-zA-Z0-9_+-]{3,}", str(request).casefold()))
        important_names = {
            "readme.md", "agents.md", "package.json", "pyproject.toml", "requirements.txt",
            "index.html", "vite.config.js", "vite.config.ts", "tsconfig.json",
        }

        def score(path):
            name = Path(path).name.casefold()
            return (4 if name in important_names else 0) + sum(term in path.casefold() for term in terms)

        selected = sorted(paths, key=lambda path: (-score(path), len(path), path.casefold()))[:max_files]
        tree = "\n".join(paths[:200])
        if len(tree) > 3_000:
            tree = tree[:3_000] + "\n[Project tree excerpt truncated]"
        chunks = ["PROJECT TREE:\n" + tree, "RELEVANT FILES:"]
        used = sum(map(len, chunks))
        for rel in selected:
            try:
                content = self.read_file(rel)
            except (OSError, ProjectOperationError):
                continue
            chunk = f"\n--- {rel} ---\n{content}\n"
            if used + len(chunk) > self.MAX_CONTEXT_CHARS:
                remaining = self.MAX_CONTEXT_CHARS - used
                if remaining > 256:
                    chunks.append(chunk[:remaining] + "\n[Context excerpt truncated]")
                break
            chunks.append(chunk)
            used += len(chunk)
        return "".join(chunks)

    @staticmethod
    def _validate_content(relative_path, content):
        if not isinstance(content, str) or not content.strip():
            raise ProjectOperationError(f"Generated content is empty for {relative_path}.")
        if "[Generation ended before Ollama confirmed completion" in content or "[The response reached the local model's output limit" in content:
            raise ProjectOperationError("Ollama marked the generated content incomplete; no files were written.")
        if re.search(r"(?im)^\s*(?:#|//|/\*+|<!--|--)\s*(?:TODO|FIXME|IMPLEMENT(?:ATION)?\s+HERE)\b", content):
            raise ProjectOperationError(f"Generated {relative_path} still contains an unfinished implementation placeholder.")
        if re.search(r"(?i)\b(?:your code here|insert code here|replace this with|lorem ipsum)\b", content):
            raise ProjectOperationError(f"Generated {relative_path} contains placeholder content.")
        suffix = Path(relative_path).suffix.casefold()
        try:
            if suffix == ".py":
                compile(content, relative_path, "exec")
            elif suffix == ".json":
                json.loads(content)
        except (SyntaxError, ValueError) as exc:
            raise ProjectOperationError(f"Generated {relative_path} is invalid: {exc}") from exc
        if suffix == ".css":
            depth = 0
            for char in content:
                depth += char == "{"
                depth -= char == "}"
                if depth < 0:
                    break
            if depth != 0:
                raise ProjectOperationError(f"Generated {relative_path} has unbalanced CSS braces.")

    def validate_changes(self, changes):
        if not isinstance(changes, list) or not changes:
            raise ProjectOperationError("The generated plan contains no files.")
        seen = set()
        normalized = []
        for item in changes:
            if not isinstance(item, dict):
                raise ProjectOperationError("The generated file plan is malformed.")
            rel = str(item.get("path", "")).strip()
            target = self.resolve(rel)
            key = target.relative_to(self.root).as_posix().casefold()
            if key in seen:
                raise ProjectOperationError(f"The generated plan contains duplicate paths: {rel}")
            seen.add(key)
            content = item.get("content")
            self._validate_content(rel, content)
            target = self.resolve(rel)
            if target.is_file():
                try:
                    if contains_secrets(self._read_raw_file(rel)):
                        raise ProjectOperationError(
                            f"Refusing to replace {rel}: it contains credential-like values that were redacted from model context."
                        )
                except OSError as exc:
                    raise ProjectOperationError(f"Could not inspect existing file {rel}: {exc}") from exc
            normalized.append({"path": target.relative_to(self.root).as_posix(), "content": content})
        return normalized

    def write_changes(self, changes, *, confirmed=False):
        normalized = self.validate_changes(changes)
        existing = [item["path"] for item in normalized if self.resolve(item["path"]).exists()]
        if existing and not confirmed:
            raise ConfirmationRequired("Replacing existing files requires explicit confirmation: " + ", ".join(existing))

        targets = [(self.resolve(item["path"]), item["content"]) for item in normalized]
        for target, _ in targets:
            if target.exists() and not target.is_file():
                raise ProjectOperationError(f"Cannot replace a directory: {target.relative_to(self.root)}")
        staged = []
        backups = {}
        committed = []
        try:
            for target, content in targets:
                target.parent.mkdir(parents=True, exist_ok=True)
                if target.exists():
                    backups[target] = target.read_bytes()
                descriptor, temp_name = tempfile.mkstemp(prefix=".jarvius-write-", dir=str(target.parent))
                temp_path = Path(temp_name)
                staged.append((temp_path, target))
                with os.fdopen(descriptor, "w", encoding="utf-8", newline="") as stream:
                    stream.write(content)
            for temp_path, target in staged:
                os.replace(temp_path, target)
                committed.append(target)
        except Exception as exc:
            for target in reversed(committed):
                try:
                    if target in backups:
                        target.write_bytes(backups[target])
                    else:
                        target.unlink(missing_ok=True)
                except OSError:
                    pass
            raise ProjectOperationError(f"Project write failed: {exc}") from exc
        finally:
            for temp_path, _ in staged:
                temp_path.unlink(missing_ok=True)
        return [target.relative_to(self.root).as_posix() for target, _ in targets]

    def create_file(self, relative_path, content):
        target = self.resolve(relative_path)
        if target.exists():
            raise ConfirmationRequired(f"File already exists and needs confirmation before replacement: {relative_path}")
        return self.write_changes([{"path": relative_path, "content": content}])

    def edit_file(self, relative_path, content, *, confirmed=False):
        target = self.resolve(relative_path)
        if not target.is_file():
            raise ProjectOperationError(f"File does not exist: {relative_path}")
        return self.write_changes([{"path": relative_path, "content": content}], confirmed=confirmed)

    def apply_patch(self, relative_path, old_text, new_text, *, confirmed=False):
        original = self.read_file(relative_path)
        if not old_text:
            raise ProjectOperationError("A focused patch must include nonempty original text.")
        count = original.count(old_text)
        if count != 1:
            raise ProjectOperationError(f"Patch context must match exactly once; it matched {count} times.")
        updated = original.replace(old_text, new_text, 1)
        return self.edit_file(relative_path, updated, confirmed=confirmed)

    def check_files(self, relative_paths):
        results = []
        for rel in relative_paths:
            target = self.resolve(rel)
            if not target.is_file():
                results.append({"path": rel, "ok": False, "output": "File does not exist."})
                continue
            try:
                content = self._read_raw_file(rel)
                suffix = target.suffix.casefold()
                if suffix == ".py":
                    compile(content, rel, "exec")
                    result = "Python syntax OK (compiled without executing)."
                elif suffix == ".json":
                    json.loads(content)
                    result = "JSON syntax OK."
                elif suffix in {".html", ".htm"}:
                    class Parser(HTMLParser):
                        pass
                    Parser().feed(content)
                    result = "HTML parsed without parser errors."
                elif suffix == ".css":
                    self._validate_content(rel, content)
                    result = "CSS braces are balanced."
                elif suffix in {".js", ".mjs", ".cjs"}:
                    node = __import__("shutil").which("node")
                    if not node:
                        results.append({"path": rel, "ok": False, "output": "Node.js syntax check unavailable; Node.js is not installed."})
                        continue
                    else:
                        completed = subprocess.run(
                            [node, "--check", str(target)], cwd=self.root, capture_output=True,
                            text=True, timeout=20, check=False,
                        )
                        if completed.returncode:
                            raise ProjectOperationError(completed.stderr.strip() or "Node syntax check failed.")
                        result = completed.stdout.strip() or "Node.js syntax OK (source was not executed)."
                elif suffix in {".ts", ".tsx", ".jsx"}:
                    tsc = __import__("shutil").which("tsc")
                    if not tsc:
                        results.append({"path": rel, "ok": False, "output": "TypeScript/JSX syntax check unavailable; TypeScript is not installed."})
                        continue
                    command = [tsc, "--noEmit", "--pretty", "false", "--skipLibCheck", "--jsx", "preserve", str(target)]
                    if os.name == "nt" and tsc.casefold().endswith((".cmd", ".bat")):
                        command = ["cmd.exe", "/d", "/s", "/c", subprocess.list2cmdline(command)]
                    completed = subprocess.run(command, cwd=self.root, capture_output=True,
                                               text=True, timeout=30, check=False, shell=False)
                    if completed.returncode:
                        raise ProjectOperationError(completed.stdout.strip() or completed.stderr.strip() or "TypeScript syntax check failed.")
                    result = completed.stdout.strip() or "TypeScript/JSX check passed without executing source."
                elif suffix == ".java":
                    javac = __import__("shutil").which("javac")
                    if not javac:
                        results.append({"path": rel, "ok": False, "output": "Java syntax check unavailable; javac is not installed."})
                        continue
                    with tempfile.TemporaryDirectory(prefix=".jarvius-check-", dir=str(self.root)) as output_dir:
                        completed = subprocess.run(
                            [javac, "-proc:none", "-d", output_dir, str(target)],
                            cwd=self.root, capture_output=True, text=True, timeout=30, check=False,
                        )
                    if completed.returncode:
                        raise ProjectOperationError(completed.stderr.strip() or "Java compilation check failed.")
                    result = "Java compilation check passed without executing source."
                else:
                    result = "File exists and is readable; no extension-specific syntax checker is configured."
                results.append({"path": rel, "ok": True, "output": result})
            except (OSError, ProjectOperationError, SyntaxError, ValueError, subprocess.SubprocessError) as exc:
                results.append({"path": rel, "ok": False, "output": str(exc)})
        return results

    def test_command(self):
        """Return a recognized test command without running project code."""
        package = self.root / "package.json"
        tests_dir = self.root / "tests"
        command = None
        if package.is_file():
            try:
                data = json.loads(package.read_text(encoding="utf-8"))
            except (OSError, ValueError) as exc:
                raise ProjectOperationError(f"Could not read package.json: {exc}") from exc
            if data.get("scripts", {}).get("test"):
                command = ["npm", "test"]
            elif not tests_dir.is_dir():
                raise ProjectOperationError("No recognized test script or tests directory was found.")
        if not command and tests_dir.is_dir():
            test_files = [
                path for path in tests_dir.rglob("*.py")
                if path.is_file() and not path.is_symlink() and not self.is_sensitive_path(path.relative_to(self.root))
            ]
            if not test_files:
                raise ProjectOperationError("The tests directory contains no Python test files.")
            command = [sys.executable, "-m", "unittest", "discover", "-s", "tests"]
        elif not command:
            raise ProjectOperationError("No recognized tests directory or package test script was found.")
        return command

    def run_tests(self, *, confirmed=False, timeout=300):
        """Run only a recognized project test command, after explicit approval."""
        if not confirmed:
            raise ConfirmationRequired("Running project tests executes project code and requires explicit confirmation.")
        command = self.test_command()
        try:
            result = subprocess.run(command, cwd=self.root, capture_output=True, text=True,
                                    timeout=timeout, check=False, shell=False)
        except (OSError, subprocess.SubprocessError) as exc:
            raise ProjectOperationError(f"Test command could not complete: {exc}") from exc
        return {"command": command, "returncode": result.returncode,
                "stdout": redact_secrets(result.stdout)[:50_000],
                "stderr": redact_secrets(result.stderr)[:50_000]}
