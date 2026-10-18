import json
import os
import tempfile
import unittest

from core.calling import CallWorkflow, ContactResolver
from core.nlp_router import NLPRouter


class CallRoutingTests(unittest.TestCase):
    def test_phone_link_open_is_a_deterministic_action(self):
        route = NLPRouter.classify_intent("Hey Jarvius, open Phone Link")
        self.assertEqual(route["action_name"], "open_phone_link")

    def test_call_phrases_use_deterministic_call_intent(self):
        cases = {
            "Call Rahul": "rahul",
            "Call Surya bhai": "surya bhai",
            "Using Phone Link, call Surya bhai": "surya bhai",
            "Phone Mom": "mom",
            "Call this number 9876543210": "9876543210",
            "Call": "",
        }
        for phrase, target in cases.items():
            with self.subTest(phrase=phrase):
                route = NLPRouter.classify_intent(phrase)
                self.assertEqual(route["action_name"], "call_contact")
                self.assertEqual(route["normalized_target"], target)

    def test_contact_list_question_is_local_not_general_ai(self):
        for phrase in ("Who is in my contacts?", "who are in contacts of local contact list"):
            with self.subTest(phrase=phrase):
                self.assertEqual(NLPRouter.classify_intent(phrase)["action_name"], "list_contacts")


class CallWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=os.path.dirname(os.path.dirname(__file__)))
        self.path = os.path.join(self.temp.name, "contacts.json")

    def tearDown(self):
        self.temp.cleanup()

    def write_contacts(self, rows):
        with open(self.path, "w", encoding="utf-8") as file:
            json.dump({"contacts": rows}, file)

    def test_ambiguous_contact_never_creates_pending_call(self):
        self.write_contacts([
            {"name": "Rahul", "number": "9876543210"},
            {"name": "Rahul", "number": "+919876543211"},
        ])
        status, matches, request = CallWorkflow(ContactResolver(self.path)).request("Rahul")
        self.assertEqual(status, "ambiguous")
        self.assertEqual(len(matches), 2)
        self.assertIsNone(request)

    def test_invalid_number_and_unconfigured_names_are_rejected(self):
        self.assertEqual(ContactResolver().resolve("12345")[0], "invalid_number")
        self.assertEqual(ContactResolver().resolve("Rahul")[0], "contacts_not_found")

    def test_unknown_name_is_not_inferred_from_phone_link_or_sent_to_an_ai(self):
        status, contacts = ContactResolver().resolve("Surya bhai")
        self.assertEqual(status, "contacts_not_found")
        self.assertEqual(contacts, [])

    def test_cancel_does_not_open_phone_link(self):
        launches = []
        workflow = CallWorkflow(handoff=type("Handoff", (), {"open": lambda _self: launches.append(True)})())
        status, _, request = workflow.request("9876543210")
        self.assertEqual(status, "awaiting_confirmation")
        self.assertEqual(launches, [])
        self.assertTrue(workflow.cancel(request.request_id))
        self.assertEqual(launches, [])
        self.assertEqual(workflow.confirm(request.request_id)[0], "failed")

    def test_only_one_confirmation_can_be_pending(self):
        workflow = CallWorkflow(handoff=type("Handoff", (), {"open": lambda _self: None})())
        _, _, request = workflow.request("9876543210")
        status, _, duplicate = workflow.request("9876543211")
        self.assertEqual(status, "confirmation_pending")
        self.assertIsNone(duplicate)
        self.assertEqual(workflow.pending, request)

    def test_confirm_opens_handoff_but_does_not_claim_call_placed(self):
        launches = []
        workflow = CallWorkflow(handoff=type("Handoff", (), {"open": lambda _self: launches.append(True)})())
        _, _, request = workflow.request("9876543210")
        state, message = workflow.confirm(request.request_id)
        self.assertEqual(state, "handed_off_to_phone_link")
        self.assertEqual(launches, [True])
        self.assertIn("has not placed or connected", message)

    def test_handoff_failure_is_reported(self):
        def fail():
            raise PermissionError("denied")
        workflow = CallWorkflow(handoff=type("Handoff", (), {"open": staticmethod(fail)})())
        _, _, request = workflow.request("9876543210")
        state, message = workflow.confirm(request.request_id)
        self.assertEqual(state, "failed")
        self.assertIn("No call was placed", message)

    def test_contacts_are_only_resolved_from_configured_file(self):
        self.write_contacts([{"name": "Mom", "number": "+1 (212) 555-0100"}])
        status, contacts = ContactResolver(self.path).resolve("Mom")
        self.assertEqual(status, "resolved")
        self.assertEqual(contacts[0].number, "+12125550100")

    def test_list_names_does_not_return_numbers(self):
        self.write_contacts([{"name": "Surya bhai", "number": "9876543210"}])
        status, names = ContactResolver(self.path).list_names()
        self.assertEqual(status, "listed")
        self.assertEqual(names, ["Surya bhai"])


if __name__ == "__main__":
    unittest.main()
