import unittest
import threading
import json
from unittest.mock import Mock, patch

from core.nlp_router import NLPRouter
from core.ollama_client import OllamaClient
from jarvius import JarviusAssistant


class RoutingArchitectureTests(unittest.TestCase):
    def route(self, request):
        return NLPRouter.classify_intent(request)

    def test_supported_health_command_is_deterministic(self):
        self.assertEqual(self.route("check my battery")["action_name"], "system_health")
        self.assertEqual(self.route("run system health")["action_name"], "system_health")

    def test_health_request_dispatches_original_handler_without_ollama(self):
        assistant = object.__new__(JarviusAssistant)
        assistant._command_lock = threading.RLock()
        assistant.response_callback = Mock()
        assistant.db = Mock()
        assistant.ollama = Mock()
        assistant.safety_gate = Mock()
        assistant.safety_gate.has_pending_confirmation.return_value = False
        assistant.navigator = Mock()
        assistant.navigator.has_pending_file_selection.return_value = False
        assistant.task_planner = Mock()
        assistant.analyzer = Mock()
        assistant.analyzer.analyze_health_and_problems.return_value = {
            "metrics": {
                "cpu": {"total_percent": 12, "logical_cores": 8, "physical_cores": 4},
                "memory": {"ram_percent": 40, "ram_used_gb": 6, "ram_total_gb": 16, "ram_free_gb": 10},
                "disks": [], "battery": None,
            },
            "health_status": "OPTIMAL",
            "detailed_explanations": [],
        }
        assistant.analyzer.generate_spoken_report.return_value = "System health is optimal."

        answer = assistant.process_command("check my battery", is_voice_input=False, speak_output=False)

        self.assertEqual(answer, "System health is optimal.")
        assistant.analyzer.analyze_health_and_problems.assert_called_once()
        assistant.ollama.generate.assert_not_called()
        assistant.response_callback.assert_called_once()

    def test_system_words_in_ordinary_questions_do_not_run_actions(self):
        for query in (
            "Explain CPU scheduling in operating systems",
            "What is a battery made of?",
            "Write a story set on a day when time stopped",
            "How do I check RAM use in Python?",
        ):
            self.assertEqual(self.route(query)["action_name"], "general_topic", query)

    def test_unfamiliar_topics_code_reasoning_and_constraints_route_to_chat(self):
        for query in (
            "Why do some deep sea fish produce their own light?",
            "Write a Python decorator that retries three times",
            "If a train travels 180 km in 2.5 hours, what is its average speed?",
            "Return exactly three bullet points, each under six words, about photosynthesis",
        ):
            self.assertEqual(self.route(query)["action_name"], "general_topic", query)

    def test_unknown_explicit_navigation_requests_clarification(self):
        result = self.route("open the blue folder in my project")
        self.assertEqual(result["action_name"], "clarify_action")

    def test_unrecognized_invalid_input_goes_to_conversation_not_a_tool(self):
        with patch.object(NLPRouter, "_predict_ml_intent", side_effect=AssertionError("narrow classifier should not decide fallback")):
            result = self.route("asdfghjk unusual utterance 583")
        self.assertEqual(result["action_name"], "general_topic")

    @patch("core.ollama_client.requests.post")
    def test_ollama_receives_bounded_ordered_context_and_current_query_once(self, post):
        response = Mock(status_code=200)
        response.iter_lines.return_value = [
            b'{"message":{"content":"answer"},"done":false}',
            b'{"message":{"content":""},"done":true,"done_reason":"stop"}',
        ]
        post.return_value = response
        client = OllamaClient()
        client.generate(
            "What color was the first one?",
            history=[
                {"user": "Name a primary color.", "assistant": "Red."},
                {"user": "Name a secondary color.", "assistant": "Green."},
            ],
        )
        messages = post.call_args.kwargs["json"]["messages"]
        self.assertEqual([m["role"] for m in messages], ["system", "user", "assistant", "user", "assistant", "user"])
        self.assertEqual(messages[-1]["content"], "What color was the first one?")
        self.assertEqual(sum(m["content"] == "What color was the first one?" for m in messages), 1)

    @patch("core.ollama_client.requests.post")
    def test_coding_generation_continues_after_output_limit_without_duplicate_overlap(self, post):
        responses = []
        for chunks, reason in [
            (["<!doctype html><html><head><style>body { font-size: 1"], "length"),
            (["rem; color: #333; }\n</style></head><body><h1>Hi"], "length"),
            (["Hi</h1></body></html>"], "stop"),
        ]:
            response = Mock(status_code=200)
            response.iter_lines.return_value = [
                *(('{"message":{"content":' + json.dumps(chunk) + '},"done":false}').encode() for chunk in chunks),
                ('{"message":{"content":""},"done":true,"done_reason":' + json.dumps(reason) + '}').encode(),
            ]
            responses.append(response)
        post.side_effect = responses
        client = OllamaClient()
        answer = client.generate("Write a complete HTML introduction page with CSS")
        self.assertIn("font-size: 1rem;", answer)
        self.assertIn("color: #333;", answer)
        self.assertIn("</style></head><body>", answer)
        self.assertTrue(answer.endswith("</h1></body></html>"))
        self.assertNotIn("[The response reached", answer)
        self.assertEqual(post.call_count, 3)
        self.assertTrue(post.call_args_list[0].kwargs["json"]["stream"])
        self.assertEqual(post.call_args_list[0].kwargs["json"]["options"]["num_predict"], 4096)
        continuation = post.call_args_list[1].kwargs["json"]["messages"][-1]["content"]
        self.assertIn("Continue exactly where", continuation)

    @patch("core.ollama_client.requests.post")
    def test_response_without_ollama_completion_marker_is_labeled_incomplete(self, post):
        response = Mock(status_code=200)
        response.iter_lines.return_value = [b'{"message":{"content":"partial answer"},"done":false}']
        post.return_value = response
        answer = OllamaClient().generate("Explain photosynthesis")
        self.assertIn("partial answer", answer)
        self.assertIn("may be incomplete", answer)

    @patch("core.ollama_client.requests.post")
    def test_structured_project_generation_uses_coding_token_budget(self, post):
        response = Mock(status_code=200)
        response.iter_lines.return_value = [
            json.dumps({"message": {"content": '{"summary":"ok","files":[]}'}, "done": False}).encode(),
            json.dumps({"message": {"content": ""}, "done": True, "done_reason": "stop"}).encode(),
        ]
        post.return_value = response
        client = OllamaClient()
        answer = client.generate(
            "Build a landing page", system_prompt="Return JSON only.", json_mode=True,
        )
        payload = post.call_args.kwargs["json"]
        self.assertEqual(payload["format"], "json")
        self.assertEqual(payload["options"]["num_predict"], 4096)
        self.assertEqual(payload["options"]["num_ctx"], 8192)
        self.assertIn("\"files\":[]", answer)

    def test_only_explicit_ai_history_turns_are_eligible_for_context(self):
        records = [
            {"intent": "system_health", "query": "check battery", "response": "83%"},
            {"intent": "general_topic", "query": "What is a closure?", "response": "A closure captures its lexical environment."},
            {"intent": "open_application", "query": "open chrome", "response": "Opened Chrome."},
        ]
        selected = [r for r in records if r.get("intent") == "general_topic"]
        self.assertEqual(len(selected), 1)
        self.assertEqual(selected[0]["query"], "What is a closure?")

    def test_general_request_reaches_ai_once_and_publishes_one_final_response(self):
        assistant = object.__new__(JarviusAssistant)
        assistant.db = Mock()
        assistant.db.get_recent_conversation_history.return_value = [
            {"user": "Name a primary color", "assistant": "Red"},
        ]
        assistant.ollama = Mock()
        assistant.ollama.generate.return_value = "- A\n- B\n- C"
        assistant.response_callback = Mock()
        query = "Return exactly three bullet points, each under six words, about photosynthesis."

        result = assistant.process_command(query, is_voice_input=False, speak_output=False)

        assistant.ollama.generate.assert_called_once_with(
            query, history=[{"user": "Name a primary color", "assistant": "Red"}]
        )
        assistant.response_callback.assert_called_once_with(query, "- A\n- B\n- C")
        self.assertEqual(result, "- A\n- B\n- C")
        assistant.db.save_chat.assert_called_once_with("TEXT", query, "- A\n- B\n- C", intent="general_topic")

    def test_implementation_request_uses_project_workflow_and_persists_result(self):
        assistant = object.__new__(JarviusAssistant)
        assistant.db = Mock()
        assistant.db.get_recent_conversation_history.return_value = []
        assistant.ollama = Mock()
        assistant.development_workflow = Mock()
        assistant.development_workflow.has_pending_confirmation.return_value = False
        assistant.development_workflow.is_implementation_request.return_value = True
        assistant.development_workflow.handle_request.return_value = "Files written:\n- index.html"
        assistant.response_callback = Mock()

        query = "Create a website for my portfolio"
        answer = assistant.process_command(query, is_voice_input=False, speak_output=False)

        self.assertEqual(answer, "Files written:\n- index.html")
        assistant.development_workflow.handle_request.assert_called_once()
        self.assertEqual(assistant.development_workflow.handle_request.call_args.kwargs["require_confirmation"], False)
        assistant.db.save_chat.assert_called_once_with(
            "TEXT", query, "Files written:\n- index.html", intent="project_implementation",
        )
        assistant.ollama.generate.assert_not_called()
        assistant.response_callback.assert_called_once_with(query, "Files written:\n- index.html")

    def test_project_overwrite_confirmation_is_routed_before_natural_language(self):
        assistant = object.__new__(JarviusAssistant)
        assistant.db = Mock()
        assistant.development_workflow = Mock()
        assistant.development_workflow.has_pending_confirmation.return_value = True
        assistant.development_workflow.pending_kind = "changes"
        assistant.development_workflow.resolve_confirmation.return_value = "Files written:\n- app.py"
        assistant.response_callback = Mock()

        result = assistant.process_command("yes", is_voice_input=False, speak_output=False)

        self.assertIn("Files written", result)
        assistant.development_workflow.resolve_confirmation.assert_called_once_with("yes")
        assistant.db.save_chat.assert_called_once_with(
            "TEXT", "yes", "Files written:\n- app.py", intent="project_implementation",
        )

    @patch("core.ollama_client.requests.post", side_effect=__import__("requests").ConnectionError())
    def test_ollama_unavailable_returns_friendly_error(self, post):
        client = OllamaClient()
        self.assertIn("can't reach Ollama", client.generate("Explain recursion"))


if __name__ == "__main__":
    unittest.main()
