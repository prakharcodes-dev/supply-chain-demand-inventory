import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from core.development_workflow import DevelopmentWorkflow
from core.project_operations import ConfirmationRequired, ProjectOperationError, ProjectOperations
from db_manager import DatabaseManager


class ProjectOperationsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parents[1] / "scratch")
        self.root = Path(self.temp.name)
        self.ops = ProjectOperations(self.root)

    def tearDown(self):
        self.temp.cleanup()

    def test_creates_single_page_website_files_from_plan(self):
        files = self.ops.write_changes([
            {"path": "index.html", "content": "<!doctype html><html><body><h1>Welcome</h1></body></html>"},
            {"path": "styles/site.css", "content": "body { color: #123; }"},
        ])
        self.assertEqual(files, ["index.html", "styles/site.css"])
        self.assertTrue(self.ops.file_exists("index.html"))
        self.assertFalse(self.ops.file_exists("missing.html"))
        self.assertTrue((self.root / "index.html").is_file())
        self.assertTrue(all(result["ok"] for result in self.ops.check_files(files)))

    def test_creates_multipage_site_and_tracks_every_file(self):
        changes = [
            {"path": "index.html", "content": "<!doctype html><html><body><a href='about.html'>About</a></body></html>"},
            {"path": "about.html", "content": "<!doctype html><html><body><h1>About</h1></body></html>"},
            {"path": "assets/site.css", "content": "body { margin: 0; }"},
        ]
        written = self.ops.write_changes(changes)
        self.assertEqual(set(written), {item["path"] for item in changes})
        self.assertEqual(len(self.ops.check_files(written)), 3)

    def test_writes_complete_long_source_file_without_truncation(self):
        source = "# generated line\n" * 12_000
        self.ops.write_changes([{"path": "long_source.py", "content": source}])
        self.assertEqual((self.root / "long_source.py").read_text(encoding="utf-8"), source)
        self.assertTrue(self.ops.check_files(["long_source.py"])[0]["ok"])

    def test_edit_existing_file_requires_confirmation_and_preserves_other_files(self):
        (self.root / "app.py").write_text("value = 1\n", encoding="utf-8")
        (self.root / "keep.txt").write_text("untouched", encoding="utf-8")
        with self.assertRaises(ConfirmationRequired):
            self.ops.edit_file("app.py", "value = 2\n")
        self.ops.edit_file("app.py", "value = 2\n", confirmed=True)
        self.assertEqual((self.root / "app.py").read_text(encoding="utf-8"), "value = 2\n")
        self.assertEqual((self.root / "keep.txt").read_text(encoding="utf-8"), "untouched")

    def test_focused_patch_requires_unique_context_and_confirmation(self):
        (self.root / "app.py").write_text("old = 1\nother = 2\n", encoding="utf-8")
        with self.assertRaises(ConfirmationRequired):
            self.ops.apply_patch("app.py", "old = 1", "old = 3")
        self.ops.apply_patch("app.py", "old = 1", "old = 3", confirmed=True)
        self.assertEqual(self.ops.read_file("app.py"), "old = 3\nother = 2\n")
        with self.assertRaises(ProjectOperationError):
            self.ops.apply_patch("app.py", "old", "new")

    def test_prevents_missing_paths_traversal_and_secret_reads(self):
        with self.assertRaises(ProjectOperationError):
            self.ops.read_file("missing.py")
        with self.assertRaises(ProjectOperationError):
            self.ops.read_file("..\\outside.txt")
        (self.root / ".env.production").write_text("TOKEN=hidden", encoding="utf-8")
        with self.assertRaises(ProjectOperationError):
            self.ops.read_file(".env.production")
        with self.assertRaises(ProjectOperationError):
            self.ops.write_changes([{"path": ".git/config", "content": "unsafe = true"}])
        self.assertNotIn(".env.production", self.ops.list_files())

    def test_rejects_incomplete_or_invalid_generated_source(self):
        with self.assertRaises(ProjectOperationError):
            self.ops.validate_changes([{"path": "broken.py", "content": "def f(:\n"}])
        with self.assertRaises(ProjectOperationError):
            self.ops.validate_changes([{"path": "broken.css", "content": "main { color: red;"}])
        with self.assertRaises(ProjectOperationError):
            self.ops.validate_changes([{"path": "partial.html", "content": "<p>part\n[Generation ended before Ollama confirmed completion"}])
        with self.assertRaisesRegex(ProjectOperationError, "placeholder"):
            self.ops.validate_changes([{"path": "page.html", "content": "<!-- TODO: implement navigation -->"}])
        self.assertFalse((self.root / "broken.py").exists())

    def test_redacts_credentials_from_context_and_blocks_replacing_secret_bearing_file(self):
        secret = "sk_live_1234567890abcdef"
        (self.root / "settings.py").write_text(f'API_KEY = "{secret}"\n', encoding="utf-8")
        self.assertNotIn(secret, self.ops.read_file("settings.py"))
        with self.assertRaisesRegex(ProjectOperationError, "credential-like values"):
            self.ops.validate_changes([{"path": "settings.py", "content": 'API_KEY = "[REDACTED]"\n'}])

    def test_reports_real_atomic_write_failure_without_claiming_success(self):
        with patch("core.project_operations.os.replace", side_effect=OSError("disk is read-only")):
            with self.assertRaisesRegex(ProjectOperationError, "disk is read-only"):
                self.ops.write_changes([{"path": "new.py", "content": "value = 3\n"}])
        self.assertFalse((self.root / "new.py").exists())

    def test_only_runs_project_tests_after_explicit_confirmation(self):
        (self.root / "tests").mkdir()
        with self.assertRaises(ConfirmationRequired):
            self.ops.run_tests()
        with self.assertRaisesRegex(ProjectOperationError, "no Python test files"):
            self.ops.test_command()

    def test_captures_test_command_output_and_redacts_secrets(self):
        (self.root / "tests").mkdir()
        (self.root / "tests" / "test_sample.py").write_text("def test_ok():\n    assert True\n", encoding="utf-8")
        completed = __import__("subprocess").CompletedProcess(
            ["python", "-m", "unittest"], 0, "API_KEY=abcdefgh1234\nAll tests passed", "",
        )
        with patch("core.project_operations.subprocess.run", return_value=completed) as run:
            result = self.ops.run_tests(confirmed=True)
        self.assertEqual(result["returncode"], 0)
        self.assertIn("[REDACTED]", result["stdout"])
        run.assert_called_once()


class FakeOllama:
    def __init__(self, response):
        self.response = response
        self.calls = []

    def generate(self, *args, **kwargs):
        self.calls.append((args, kwargs))
        return self.response


class DevelopmentWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parents[1] / "scratch")
        self.root = Path(self.temp.name)
        self.workflow = DevelopmentWorkflow(self.root)

    def tearDown(self):
        self.temp.cleanup()

    def test_explanation_and_example_requests_stay_conversational(self):
        self.assertFalse(DevelopmentWorkflow.is_implementation_request("Explain how to create a website"))
        self.assertFalse(DevelopmentWorkflow.is_implementation_request("Show me an example of HTML"))
        self.assertFalse(DevelopmentWorkflow.is_implementation_request("Write a Python function that adds two numbers"))
        self.assertTrue(DevelopmentWorkflow.is_implementation_request("Explain this code and then fix the Python bug"))
        self.assertTrue(DevelopmentWorkflow.is_test_request("Run the project tests"))
        self.assertFalse(DevelopmentWorkflow.is_test_request("Explain how to run tests"))
        self.assertTrue(DevelopmentWorkflow.is_implementation_request("Create a website for my portfolio"))
        self.assertTrue(DevelopmentWorkflow.is_implementation_request("Fix this Python bug"))
        self.assertTrue(DevelopmentWorkflow.is_implementation_request("Add a feature to the existing project"))

    def test_explicit_project_path_with_spaces_selects_that_workspace(self):
        project = self.root / "portfolio project"
        project.mkdir()
        workflow = DevelopmentWorkflow(self.root)
        selected = workflow._workspace_for_request(f'Create a website in "{project}"')
        self.assertEqual(selected.root, project.resolve())

    def test_generated_new_feature_is_written_and_verified(self):
        ollama = FakeOllama(json.dumps({"summary": "Added a responsive page.", "files": [
            {"path": "index.html", "content": "<!doctype html><html><body><h1>Portfolio</h1></body></html>"},
            {"path": "site.css", "content": "body { color: #222; }"},
        ]}))
        result = self.workflow.handle_request("Create a website for my portfolio", ollama)
        self.assertIn("Files written:", result)
        self.assertIn("index.html", result)
        self.assertTrue((self.root / "index.html").is_file())
        self.assertTrue(ollama.calls[0][1]["json_mode"])
        self.assertIn("PROJECT TREE", ollama.calls[0][0][0])

    def test_existing_project_fix_is_reviewed_before_overwrite_and_then_applied(self):
        (self.root / "app.py").write_text("value = 1\n", encoding="utf-8")
        (self.root / "unrelated.txt").write_text("keep me", encoding="utf-8")
        ollama = FakeOllama(json.dumps({"summary": "Fixed the value bug.", "files": [
            {"path": "app.py", "content": "value = 2\n"},
        ]}))
        preview = self.workflow.handle_request("Fix this Python bug", ollama)
        self.assertIn("Nothing has been changed yet", preview)
        self.assertIn("app.py", preview)
        self.assertEqual((self.root / "app.py").read_text(encoding="utf-8"), "value = 1\n")
        applied = self.workflow.resolve_confirmation("yes")
        self.assertIn("Files written:", applied)
        self.assertEqual((self.root / "app.py").read_text(encoding="utf-8"), "value = 2\n")
        self.assertEqual((self.root / "unrelated.txt").read_text(encoding="utf-8"), "keep me")

    def test_voice_creation_requires_confirmation_and_decline_changes_nothing(self):
        ollama = FakeOllama(json.dumps({"summary": "Created a page.", "files": [
            {"path": "index.html", "content": "<html><body>page</body></html>"},
        ]}))
        result = self.workflow.handle_request("Create a website", ollama, require_confirmation=True)
        self.assertIn("Nothing has been changed yet", result)
        self.assertIn("index.html", result)
        self.assertEqual(self.workflow.resolve_confirmation("no"), "Project changes cancelled. No files were changed.")
        self.assertFalse((self.root / "index.html").exists())

    def test_test_run_waits_for_confirmation_then_reports_captured_result(self):
        (self.root / "tests").mkdir()
        (self.root / "tests" / "test_sample.py").write_text("def test_ok():\n    assert True\n", encoding="utf-8")
        pending = self.workflow.request_tests("Run tests for this project")
        self.assertIn("No command has run yet", pending)
        with patch.object(ProjectOperations, "run_tests", return_value={
            "command": ["python", "-m", "unittest"], "returncode": 0,
            "stdout": "Ran 2 tests. OK", "stderr": "",
        }) as run:
            result = self.workflow.resolve_confirmation("yes")
        self.assertIn("tests passed", result)
        self.assertIn("Ran 2 tests", result)
        run.assert_called_once_with(confirmed=True)

    def test_combined_implementation_and_test_request_stages_test_confirmation(self):
        (self.root / "tests").mkdir()
        (self.root / "tests" / "test_sample.py").write_text("def test_ok():\n    assert True\n", encoding="utf-8")
        ollama = FakeOllama(json.dumps({"summary": "Added a page.", "files": [
            {"path": "index.html", "content": "<!doctype html><html><body>hello</body></html>"},
        ]}))
        result = self.workflow.handle_request("Create a website and run tests", ollama)
        self.assertIn("No tests have run", result)
        self.assertTrue((self.root / "index.html").exists())
        self.assertEqual(self.workflow.pending_kind, "tests")

    def test_invalid_or_truncated_plan_is_reported_without_writes(self):
        workflow = DevelopmentWorkflow(self.root)
        ollama = FakeOllama('{"summary":"partial","files":[{"path":"index.html","content":"x"} [Generation ended before Ollama confirmed completion; this response may be incomplete.]')
        result = workflow.handle_request("Create a website", ollama)
        self.assertIn("no project files were changed", result)
        self.assertFalse((self.root / "index.html").exists())

    def test_reports_ollama_unavailability_without_claiming_file_changes(self):
        result = self.workflow.handle_request(
            "Create a website", FakeOllama("I can't reach Ollama on this computer. Start Ollama, then try your question again."),
        )
        self.assertIn("can't reach Ollama", result)
        self.assertFalse((self.root / "index.html").exists())

    def test_database_retains_project_operation_results_in_ai_context(self):
        path = self.root / "history.json"
        db = DatabaseManager(str(path))
        db.save_chat("TEXT", "Create a website", "Files written: index.html", intent="project_implementation")
        turns = db.get_recent_conversation_history(limit=4)
        self.assertEqual(turns, [{"user": "Create a website", "assistant": "Files written: index.html"}])


if __name__ == "__main__":
    unittest.main()
