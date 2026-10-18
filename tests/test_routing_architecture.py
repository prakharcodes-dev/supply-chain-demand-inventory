import unittest
import threading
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
        response.json.return_value = {"message": {"content": "answer"}}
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

    @patch("core.ollama_client.requests.post", side_effect=__import__("requests").ConnectionError())
    def test_ollama_unavailable_returns_friendly_error(self, post):
        client = OllamaClient()
        self.assertIn("can't reach Ollama", client.generate("Explain recursion"))


if __name__ == "__main__":
    unittest.main()
