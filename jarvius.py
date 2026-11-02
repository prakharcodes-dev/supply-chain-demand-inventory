import os
import sys
import time
import re
import webbrowser
import subprocess
import random
import threading
import time
from contextlib import nullcontext
from dataclasses import dataclass

_PROCESS_START_TIME = time.perf_counter()

# Ensure UTF-8 output encoding for Windows terminal
if sys.platform == 'win32':
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    sys.stderr.reconfigure(encoding='utf-8', errors='replace')

from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text
from rich.prompt import Prompt

from config.settings import Settings
from location_service import LocationAndTimeService
from system_analyzer import SystemAnalyzer
from voice_engine import VoiceEngine
from content_analyzer import ContentAnalyzer
from db_manager import DatabaseManager
from system_navigator import SystemNavigator
from voice.voice_assistant import VoiceAssistant
from core.nlp_router import NLPRouter
from core.tool_safety import ToolSafetyGate
from core.task_planner import TaskPlanner
from core.ollama_client import OllamaClient
from core.development_workflow import DevelopmentWorkflow
from core.calling import CallWorkflow
from core.console_io import console, safe_console_print, safe_cli_input


@dataclass(frozen=True)
class AssistantResponse:
    display_text: str
    spoken_text: str = None


class JarviusAssistant:
    """
    JARVIUS Universal AI Personal Assistant (v4.0 Phase 1-17 Architecture Engine).
    
    Capabilities:
    1. Multilingual World Languages Support (99+ World Languages with Auto Identification)
    2. Continuous Hands-Free Voice & Communication Pipeline (8-State Machine)
    3. Active Conversational Listening Window (8s Follow-Up without repeating Wake Word)
    4. Real-Time VAD & Adaptive Silence Detection (0.5s pause tolerance, 1.0s sustained silence)
    5. GPU-Accelerated Local Transcription on NVIDIA RTX 3050 (Faster-Whisper CUDA float16)
    6. Non-Blocking Interruptible Local Text-to-Speech Engine with Barge-In Cancellation
    7. Natural Language Router (NLP Intent Classifier & Normalized App/Site Matching)
    8. Tool Execution Safety Gates (Explicit Verbal/Text Confirmation for Destructive Actions)
    9. Multi-Microphone Querying, Selection & Hardware Fallback Recovery
    10. Real-Time Data Analysis: Live System Health Diagnostics, IP Geolocation, Real-Time RSS News Feeds & Live Knowledge Synthesis
    """

    def __init__(self):
        self._startup_started_at = _PROCESS_START_TIME
        self.time_loc_svc = LocationAndTimeService()
        self.analyzer = SystemAnalyzer()
        self.voice_assistant = VoiceAssistant(command_callback=self.process_command_quiet)
        self.voice_assistant.startup_started_at = self._startup_started_at
        self.voice = VoiceEngine(assistant=self.voice_assistant)
        self.content_analyzer = ContentAnalyzer()
        self.db = DatabaseManager()
        self.navigator = SystemNavigator()
        self.safety_gate = ToolSafetyGate()
        self.task_planner = TaskPlanner()
        self.ollama = OllamaClient()
        self.development_workflow = DevelopmentWorkflow()
        self.call_workflow = CallWorkflow()
        self.call_request_callback = None
        self.call_status_callback = None
        self._voice_ai_pending = threading.Lock()
        self._command_lock = threading.RLock()
        self.response_callback = None
        self.running = True

    def confirm_call(self, request_id):
        """Confirm an explicit GUI call request and open Phone Link (no auto-dial)."""
        return self.call_workflow.confirm(request_id)

    def cancel_call(self, request_id):
        return self.call_workflow.cancel(request_id)

    def display_banner(self):
        """Renders futuristic CLI Header."""
        banner_text = """
   ██████  █████  ██████  ██    ██ ██ ██    ██ ███████ 
      ██  ██   ██ ██   ██ ██    ██ ██ ██    ██ ██      
      ██  ███████ ██████  ██    ██ ██ ██    ██ ███████ 
  ██  ██  ██   ██ ██   ██  ██  ██  ██ ██    ██      ██ 
   ████   ██   ██ ██   ██   ████   ██  ██████  ███████ 
        """
        hw_info = self.voice_assistant.check_hardware()
        gpu_str = f"GPU ({hw_info['stt_device'].upper()} {hw_info['stt_compute']})" if hw_info['stt_device'] == 'cuda' else "CPU Fallback"

        console.clear()
        console.print(Panel(
            Text(banner_text, style="bold cyan") + 
            Text("\n[+] JARVIUS ADVANCED VOICE & COMMUNICATION ASSISTANT v4.0", style="bold white center") +
            Text(f"\n8-State Voice Machine | {gpu_str} | Active Follow-up Window | Real-Time Data Analysis | NLP Router | Safety Gates", style="dim cyan center"),
            title="[bold yellow]SYSTEM ONLINE[/bold yellow]",
            border_style="cyan"
        ))

    def process_command_quiet(self, query, conversation_id=None):
        """Processes command from background voice assistant callback and returns response text without duplicate TTS."""
        call_workflow = getattr(self, "call_workflow", None)
        if call_workflow and call_workflow.pending:
            phrase = re.sub(r"[^a-z\s]", "", str(query or "").lower()).strip()
            if phrase in {"yes", "yeah", "yep", "confirm", "confirm call", "no", "nope", "cancel call"}:
                return "Please use the Confirm or Cancel buttons in Jarvius; voice confirmation is disabled."
        nlp_res = NLPRouter.classify_intent(query)
        is_general_question = nlp_res.get("action_name") == "general_topic"
        # Confirmation replies and numbered file selections must continue through
        # their existing deterministic handlers even when the router sees prose.
        if (self.safety_gate.has_pending_confirmation()
                or self.navigator.has_pending_file_selection()
                or getattr(self, "development_workflow", None)
                and self.development_workflow.has_pending_confirmation()):
            is_general_question = False
        if is_general_question:
            if not self._voice_ai_pending.acquire(blocking=False):
                return "I'm still working on your previous question. Please try again in a moment."
            threading.Thread(
                target=self._process_voice_ai,
                args=(query, nlp_res, conversation_id),
                name="jarvius-voice-ai-request",
                daemon=True,
            ).start()
            return "One moment while I prepare an answer."
        response = self.process_command(query, is_voice_input=True, speak_output=False, nlp_result=nlp_res, conversation_id=conversation_id)
        # Stop commands silence playback; speaking their acknowledgement would
        # immediately restart the audio the user asked Jarvius to stop.
        return None if response == "Playback stopped." else response

    def _process_voice_ai(self, query, nlp_result, conversation_id=None):
        try:
            response = self.process_command(query, is_voice_input=True, speak_output=False, nlp_result=nlp_result, conversation_id=conversation_id)
            if response:
                spoken = response
                if "Nothing has been changed yet" in response:
                    spoken = "I've prepared project changes. Review the files in the dashboard, then say yes to apply them or no to cancel."
                elif "No command has run yet" in response:
                    spoken = "Project tests are ready. Review the command in the dashboard, then say yes to run or no to cancel."
                self.voice_assistant.enqueue_speech(spoken)
        except Exception as exc:
            console.print(f"[yellow][Ollama] Assistant request failed: {exc}[/yellow]")
            message = "I couldn't complete that AI request. Please try again."
            self.voice_assistant.enqueue_speech(message)
            callback = getattr(self, "response_callback", None)
            if callable(callback):
                try:
                    callback(str(query or ""), message)
                except Exception as callback_exc:
                    console.print(f"[yellow][GUI] Could not publish assistant response: {callback_exc}[/yellow]")
        finally:
            self._voice_ai_pending.release()

    def _output_response(self, text, is_voice_input, speak_output):
        """Helper to speak response via VoiceEngine only when requested."""
        if speak_output:
            self.voice.respond(text, is_voice_input=is_voice_input)

    def process_command(self, query, is_voice_input=True, speak_output=True, nlp_result=None, conversation_id=None):
        """Serialize keyboard and voice commands so plans and approvals stay attached."""
        scope = self.db.conversation_scope(conversation_id) if conversation_id is not None else nullcontext()
        with scope:
            nlp_result = nlp_result or NLPRouter.classify_intent(query)
            call_workflow = getattr(self, "call_workflow", None)
            pending_call = call_workflow.pending if call_workflow else None
            short_confirmation = re.sub(r"[^a-z\s]", "", str(query or "").lower()).strip()
            call_confirmation_words = {
                "yes", "yeah", "yep", "confirm", "confirm call", "no", "nope", "cancel call"
            }
            if pending_call and short_confirmation in call_confirmation_words:
                result = "Please use the Confirm or Cancel buttons in Jarvius; voice confirmation is disabled."
                self._output_response(result, is_voice_input, speak_output)
            elif (getattr(self, "development_workflow", None)
                  and self.development_workflow.has_pending_confirmation()):
                operation_kind = self.development_workflow.pending_kind
                result = self.development_workflow.resolve_confirmation(query)
                self.db.save_chat("VOICE" if is_voice_input else "TEXT", query, result,
                                  intent="project_test" if operation_kind == "tests" else "project_implementation")
                self._output_response(result, is_voice_input, speak_output)
            elif nlp_result.get("action_name") == "general_topic":
                result = self._process_general_query(query, is_voice_input, speak_output)
            else:
                with self._command_lock:
                    result = self._process_command(query, is_voice_input, speak_output, nlp_result)

        if isinstance(result, AssistantResponse):
            display_text = self._normalize_response(result.display_text)
            spoken_text = self._normalize_response(result.spoken_text or result.display_text)
        else:
            display_text = spoken_text = self._normalize_response(result)

        callback = getattr(self, "response_callback", None)
        if callable(callback):
            try:
                callback(str(query or ""), display_text)
            except Exception as exc:
                console.print(f"[yellow][GUI] Could not publish assistant response: {exc}[/yellow]")
        return spoken_text

    def _process_general_query(self, query, is_voice_input, speak_output):
        turns = []
        limit = max(0, int(getattr(Settings, "OLLAMA_HISTORY_TURNS", 4)))
        if limit:
            try:
                turns = self.db.get_recent_conversation_history(
                    limit=limit,
                    conversation_id=getattr(self.db, "active_conversation_id", None),
                )
            except Exception as exc:
                console.print(f"[dim yellow][History] Conversation context unavailable: {exc}[/dim yellow]")
        console.print(f"[dim yellow]Preparing conversational response for '{query}'...[/dim yellow]")
        workflow = getattr(self, "development_workflow", None)
        if workflow is None:
            workflow = self.development_workflow = DevelopmentWorkflow()
        if workflow.is_test_request(query) and not workflow.is_implementation_request(query):
            result = workflow.request_tests(query)
            self._output_response(result, is_voice_input, speak_output)
            self.db.save_chat("VOICE" if is_voice_input else "TEXT", query, result, intent="project_test")
            return result
        if workflow.is_implementation_request(query):
            result = workflow.handle_request(
                query, self.ollama, history=turns, require_confirmation=is_voice_input,
            )
            intent = "project_implementation" if not result.startswith("I couldn't safely implement") else "project_error"
            self._output_response(result, is_voice_input, speak_output)
            self.db.save_chat("VOICE" if is_voice_input else "TEXT", query, result, intent=intent)
            return result
        response_text = self.ollama.generate(query, history=turns)
        unavailable = response_text.startswith(("I can't reach Ollama", "Ollama is taking", "Ollama did not", "Ollama model ", "Ollama setup issue", "Ollama returned", "Ollama request failed"))
        if unavailable:
            console.print(f"[yellow]{response_text}[/yellow]")
        else:
            console.print(Panel(response_text, title="[+] JARVIUS AI", border_style="blue"))
        self._output_response(response_text, is_voice_input, speak_output)
        self.db.save_chat("VOICE" if is_voice_input else "TEXT", query, response_text, intent="ollama_error" if unavailable else "general_topic")
        return response_text

    @staticmethod
    def _normalize_response(result):
        if isinstance(result, str):
            return result.strip() or "I couldn't produce a response for that request."
        if isinstance(result, dict):
            for key in ("display_text", "spoken_summary", "response", "message", "summary"):
                value = result.get(key)
                if isinstance(value, str) and value.strip():
                    return value.strip()
        if isinstance(result, (int, float, bool)):
            return str(result)
        return "I couldn't produce a response for that request."

    def _process_command(self, query, is_voice_input=True, speak_output=True, nlp_result=None):
        """Parses user intent via NLP Router and dispatches tasks to specialized engines with Tool Safety Gates."""
        if not query or not str(query).strip():
            msg = "Please provide a valid command."
            console.print(f"[yellow][!] {msg}[/yellow]")
            return msg

        cmd = str(query).lower().strip()
        mode_str = "VOICE" if is_voice_input else "TEXT"
        nlp_res = nlp_result or NLPRouter.classify_intent(query)
        intent = nlp_res["action_name"]
        # A call target may contain private contact details. Keep it out of logs,
        # Ollama, and persisted conversation history.
        if intent == "call_contact":
            console.print(f"\n[bold green]> Command Received ({mode_str}):[/bold green] [bold white]Call request (private target)[/bold white]")
        else:
            console.print(f"\n[bold green]> Command Received ({mode_str}):[/bold green] [bold white]\"{query}\"[/bold white]")

        # -------------------------------------------------------------
        # 0. GREETINGS & WAKE-WORD RESPONSES (HIGHEST PRIORITY)
        # -------------------------------------------------------------
        greeting_words = ["hey jarvis", "hey jardvis", "hey, jardvis", "hey, jarvis", "jardvis", "jarvis", "hi jarvis", "hi jardvis", "hello jarvis", "hello jardvis", "namaste jarvis", "namaste", "hello", "hi", "hey"]
        clean_cmd_text = re.sub(r'[?\!\,\;]', '', cmd).strip()
        
        if nlp_res["intent_type"] == "GREETING" or intent == "greeting" or clean_cmd_text in greeting_words:
            greetings = [
                "Good day, sir. All core systems are currently online and functioning at optimal capacity. I have prepared your project environment and cleared the workspace. Standing by for your next command.",
                "Yes sir! JARVIS online and ready. How can I help you?",
                "Online and ready, sir. What would you like me to do?",
                "At your service, sir. How can I assist you today?",
                "Listening, sir. Ready for your command."
            ]
            msg = random.choice(greetings)
            console.print(Panel(Text(msg, style="bold cyan"), title="[+] JARVIS Assistant Online", border_style="cyan"))
            self._output_response(msg, is_voice_input, speak_output)
            self.db.save_chat(mode_str, query, msg, intent="greeting")
            return msg

        if self.navigator.has_pending_file_selection():
            selected = self.navigator.select_pending_file(cmd)
            if selected:
                if selected.get("cancelled"):
                    self.task_planner.cancel_active()
                elif selected.get("status") == "success":
                    self.task_planner.start("Open the selected file", "open_file")
                    self.task_planner.step(2)
                    self.task_planner.finish_from_result(selected)
                if selected.get("status") == "success":
                    console.print(f"[bold green][+] {selected['message']}[/bold green]")
                else:
                    console.print(f"[bold yellow][?] {selected['message']}[/bold yellow]")
                self._output_response(selected["spoken_summary"], is_voice_input, speak_output)
                return selected["spoken_summary"]

        # 1. Interruption & Stop Check
        if intent == "stop" or nlp_res.get("action_name") == "stop" or nlp_res.get("ml_intent") == "STOP" or cmd in ["stop", "quiet", "shh", "stop speaking", "shut up", "cancel", "hush", "be quiet", "silence", "stop talking"]:
            self.voice.stop_speaking()
            self.voice_assistant.interrupt_speech()
            msg = "Playback stopped."
            console.print(f"[bold yellow][!] {msg}[/bold yellow]")
            return msg

        # 2. Safety Gate Confirmation Check
        if self.safety_gate.has_pending_confirmation():
            confirmed, action, params = self.safety_gate.evaluate_confirmation(cmd)
            if confirmed:
                if action == "clear_history":
                    if self.db.clear_history():
                        msg = "Conversation history cleared. Say 'undo' if you want to restore it."
                    else:
                        msg = "I couldn't clear conversation history. Your saved history is still available."
                    console.print(f"[bold red][!] {msg}[/bold red]")
                    self._output_response(msg, is_voice_input, speak_output)
                    return msg
            elif confirmed is False:
                msg = "Action cancelled."
                console.print(f"[bold yellow][!] {msg}[/bold yellow]")
                self._output_response(msg, is_voice_input, speak_output)
                return msg
            else:
                msg = "Please say yes to approve this action or no to cancel it."
                self._output_response(msg, is_voice_input, speak_output)
                return msg

        if cmd in {"undo", "undo clear history", "restore cleared history"}:
            restored, msg = self.db.undo_clear_history()
            console.print(f"[bold green][+] {msg}[/bold green]" if restored else f"[yellow][!] {msg}[/yellow]")
            self._output_response(msg, is_voice_input, speak_output)
            return msg

        if cmd in {"what are you doing", "what is the current task", "task status"}:
            msg = self.task_planner.describe_active()
            self._output_response(msg, is_voice_input, speak_output)
            return msg

        # Check if intent requires safety confirmation
        if nlp_res["requires_confirmation"]:
            msg = self.safety_gate.request_confirmation(intent, {"target": nlp_res["normalized_target"]})
            self._output_response(msg, is_voice_input, speak_output)
            return msg

        if intent == "call_contact":
            status_callback = getattr(self, "call_status_callback", None)
            if callable(status_callback):
                status_callback("resolving_contact", "Resolving contact…")
            status, contacts, request = self.call_workflow.request(nlp_res.get("normalized_target", ""))
            if status == "awaiting_confirmation":
                contact = contacts[0]
                callback = getattr(self, "call_request_callback", None)
                if callable(callback):
                    if callable(status_callback):
                        status_callback("awaiting_confirmation", "Awaiting your confirmation.")
                    callback(request)
                    msg = (f"I resolved {contact.name}, {contact.number}. Confirm or cancel the call in the Jarvius window. "
                           "I will only open Phone Link; you will place the call there.")
                else:
                    self.call_workflow.cancel(request.request_id)
                    if callable(status_callback):
                        status_callback("failed", "GUI confirmation is unavailable; no call was initiated.")
                    msg = "Call confirmation requires the Jarvius desktop window. No call was initiated."
            elif status == "ambiguous":
                if callable(status_callback):
                    status_callback("failed", "Multiple matching contacts; no call was initiated.")
                options = "; ".join(f"{item.name}, {item.number}" for item in contacts)
                msg = f"I found multiple matching contacts: {options}. Please use a unique contact name or number."
            elif status == "invalid_number":
                if callable(status_callback):
                    status_callback("failed", "The supplied number is invalid; no call was initiated.")
                msg = "That number is incomplete or invalid. Provide 7 to 15 digits, optionally beginning with +."
            elif status in {"contacts_not_configured", "contacts_not_found"}:
                if callable(status_callback):
                    status_callback("failed", "No authorized contact match; no call was initiated.")
                msg = ("I can't read contacts from Phone Link through a supported Jarvius interface, so I couldn't "
                       "verify that contact or its number. No call was initiated. Say ‘Open Phone Link’ to search "
                       "for the person there, or provide a complete phone number.")
            elif status == "contacts_unreadable":
                if callable(status_callback):
                    status_callback("failed", "The authorized contact list could not be read.")
                msg = "I couldn't read the configured local contact list. Check its JSON format and try again."
            elif status == "confirmation_pending":
                msg = "A call is already awaiting confirmation. Confirm or cancel it in the Jarvius window first."
            else:
                if callable(status_callback):
                    status_callback("failed", "The call target is missing; no call was initiated.")
                msg = "Who should I call? Say a contact name from your configured list or provide a complete number."
            self._output_response(msg, is_voice_input, speak_output)
            return msg

        if intent == "list_contacts":
            status, names = self.call_workflow.resolver.list_names()
            if status == "listed" and names:
                msg = "Contacts in your configured local contact list: " + ", ".join(names) + "."
            elif status == "listed":
                msg = "Your configured local contact list is empty."
            elif status in {"contacts_not_configured", "contacts_not_found"}:
                msg = ("I can't list Phone Link contacts through a supported Jarvius interface. Open Phone Link "
                       "to search contacts there, or configure an explicitly authorized local contact source.")
            else:
                msg = "I couldn't read the configured local contact list. Check its JSON format and try again."
            self._output_response(msg, is_voice_input, speak_output)
            return msg

        if intent == "open_phone_link":
            try:
                self.call_workflow.handoff.open()
                msg = "Phone Link was opened. I can't verify its pairing status or access its contacts; no call was placed."
            except Exception:
                msg = "I couldn't open Phone Link. Check that it is installed, then open it from the Start menu."
            self._output_response(msg, is_voice_input, speak_output)
            return msg

        if intent == "clarify_action":
            msg = f"I’m not sure what you want me to {query.strip().split()[0].lower()}. Could you clarify the target or action?"
            self._output_response(msg, is_voice_input, speak_output)
            return msg

        self.task_planner.start(query, intent, nlp_res.get("normalized_target", ""))

        response_text = ""

        # -------------------------------------------------------------
        # MICROPHONE MANAGEMENT COMMANDS
        # -------------------------------------------------------------
        if intent == "microphones":
            mics = self.voice.list_microphones()
            if mics:
                table = Table(title="[+] Available Microphone Input Devices", border_style="cyan")
                table.add_column("Index", style="dim white")
                table.add_column("Device Name", style="bold white")
                table.add_column("Default", style="bold green")

                for m in mics:
                    is_def = "YES" if m["is_default"] else "NO"
                    table.add_row(str(m["index"]), m["name"], is_def)

                console.print(table)
                msg = f"Found {len(mics)} microphone input devices."
                display_text = "Available microphones:\n" + "\n".join(
                    f"{mic['index']}: {mic['name']}" + (" (default)" if mic["is_default"] else "")
                    for mic in mics
                )
            else:
                msg = "No audio input microphones detected."
                console.print(f"[yellow][!] {msg}[/yellow]")
                display_text = msg

            self._output_response(msg, is_voice_input, speak_output)
            return AssistantResponse(display_text, msg)

        # -------------------------------------------------------------
        # 1. MULTILINGUAL WORLD LANGUAGES COMMANDS
        # -------------------------------------------------------------
        elif intent in {"set_language", "list_languages"}:
            if intent == "set_language":
                new_lang = "auto"
                for code, lang_name in Settings.SUPPORTED_LANGUAGES.items():
                    if code != "auto" and (code in cmd or lang_name.split()[0].lower() in cmd):
                        new_lang = code
                        break

                Settings.STT_LANGUAGE = new_lang
                lang_display = Settings.SUPPORTED_LANGUAGES.get(new_lang, new_lang)
                msg = f"Speech language set to '{lang_display}'."
                console.print(f"[bold green][🌐] {msg}[/bold green]")
                self._output_response(msg, is_voice_input, speak_output)
                self.db.save_chat(mode_str, query, msg, intent="set_language")
                return msg
            else:
                table = Table(title="[+] JARVIS Multilingual World Languages Support (99+ Languages)", border_style="bold cyan")
                table.add_column("Code", style="dim white")
                table.add_column("Language Name", style="bold white")
                table.add_column("Auto Identification", style="bold green")

                for code, name in Settings.SUPPORTED_LANGUAGES.items():
                    table.add_row(code, name, "Supported")

                console.print(table)
                curr = Settings.SUPPORTED_LANGUAGES.get(Settings.STT_LANGUAGE, Settings.STT_LANGUAGE)
                msg = f"JARVIS supports 99+ world languages with automatic language identification. Current language mode: {curr}."
                self._output_response(msg, is_voice_input, speak_output)
                display_text = "Supported languages:\n" + "\n".join(
                    f"{code}: {name}" for code, name in Settings.SUPPORTED_LANGUAGES.items()
                )
                self.db.save_chat(mode_str, query, display_text, intent="list_languages")
                return AssistantResponse(display_text, msg)

        # -------------------------------------------------------------
        # 2. CONVERSATION HISTORY DATABASE COMMANDS (JSON Format)
        # -------------------------------------------------------------
        elif intent == "load_history":
            
            chats = self.db.get_recent_chats(limit=5)
            if not chats:
                msg = "No saved chat history found in the database."
                display_text = msg
                console.print(f"[yellow][!] {msg}[/yellow]")
            else:
                table = Table(title="[+] Recent Conversation History (Persistent JSON DB)", border_style="green")
                table.add_column("Timestamp", style="dim white")
                table.add_column("Mode", style="bold yellow")
                table.add_column("User Query", style="bold white")
                table.add_column("JARVIS Response", style="dim cyan")

                for c in chats:
                    u_text = c.get("user") or c.get("query", "")
                    j_text = c.get("jarvis") or c.get("response", "")
                    table.add_row(c.get("timestamp", "")[:19], c.get("mode", ""), u_text, j_text[:60] + "...")

                console.print(table)
                msg = f"Loaded {len(chats)} recent saved conversation logs from history database."
                display_text = "Recent conversations:\n" + "\n\n".join(
                    f"{chat.get('timestamp', '')[:19]} · {chat.get('mode', '')}\n"
                    f"You: {chat.get('user') or chat.get('query', '')}\n"
                    f"Jarvius: {chat.get('jarvis') or chat.get('response', '')}"
                    for chat in chats
                )

            self._output_response(msg, is_voice_input, speak_output)
            self.db.save_chat(mode_str, query, display_text, intent="load_history")
            return AssistantResponse(display_text, msg)

        # -------------------------------------------------------------
        # 3. REAL-TIME DATA ANALYSIS: INTELLIGENT SYSTEM HEALTH DIAGNOSTICS
        # -------------------------------------------------------------
        elif intent == "count_folders":
            drive = nlp_res.get("normalized_target", "C")
            self.task_planner.step(0)
            result = self.navigator.count_folders(
                drive,
                progress_callback=lambda scanned, count: console.print(
                    f"[dim cyan]Scanned {scanned:,} folders; found {count:,} folders so far...[/dim cyan]"
                ),
            )
            self.task_planner.step(1)
            console.print(f"[bold green][+] {result['message']}[/bold green]" if result["status"] == "success" else f"[bold red][!] {result['message']}[/bold red]")
            self.task_planner.step(2)
            self.task_planner.finish_from_result(result)
            self._output_response(result["spoken_summary"], is_voice_input, speak_output)
            self.db.save_chat(mode_str, query, result["spoken_summary"], intent="count_folders")
            return result["spoken_summary"]

        elif intent == "system_health":
            self.task_planner.step(0)
            console.print("[dim cyan]Running real-time intelligent system health monitoring & anomaly detection...[/dim cyan]")
            report = self.analyzer.analyze_health_and_problems()
            metrics = report["metrics"]
            status = report["health_status"]
            explanations = report["detailed_explanations"]

            status_style = "bold green" if status == "OPTIMAL" else ("bold yellow" if status == "WARNING" else "bold red")

            table = Table(title=f"[+] Real-Time System Diagnostics Report (Overall Health: [{status_style}]{status}[/{status_style}])", border_style="cyan")
            table.add_column("Hardware Component", style="bold blue")
            table.add_column("Real-Time Utilization / Status Details", style="bold white")
            
            table.add_row("CPU Core Load", f"{metrics['cpu']['total_percent']}% across {metrics['cpu']['logical_cores']} cores ({metrics['cpu']['physical_cores']} physical)")
            table.add_row("RAM Memory", f"{metrics['memory']['ram_percent']}% used ({metrics['memory']['ram_used_gb']} GB used of {metrics['memory']['ram_total_gb']} GB, {metrics['memory']['ram_free_gb']} GB free)")
            
            for disk in metrics['disks']:
                table.add_row(f"Drive ({disk['mountpoint']})", f"{disk['percent']}% used ({disk['free_gb']} GB free of {disk['total_gb']} GB)")

            if metrics['battery']:
                bat_state = "Plugged In" if metrics['battery']['power_plugged'] else "On Battery"
                table.add_row("Battery Power", f"{metrics['battery']['percent']}% ({bat_state}) - {metrics['battery']['time_left']}")
            
            console.print(table)

            if explanations:
                exp_lines = []
                for idx, exp in enumerate(explanations, 1):
                    exp_lines.append(f"[bold red]Issue #{idx}: {exp['problem']}[/bold red]")
                    exp_lines.append(f"  [bold yellow]Root Cause:[/bold yellow] {exp['explanation']}")
                    exp_lines.append(f"  [bold green]Solution:[/bold green] {exp['solution']}\n")

                console.print(Panel("\n".join(exp_lines), title="[!] Detected System Abnormalities & Solutions", border_style="bold red"))
            else:
                console.print(Panel("[bold green]All hardware parameters operating within optimal thresholds. No anomalies detected.[/bold green]", title="[+] Real-Time System Health Check", border_style="green"))

            self.task_planner.step(1)
            spoken_summary = self.analyzer.generate_spoken_report()
            self.task_planner.step(2)
            self.task_planner.complete("System check finished and findings are ready.")
            report_lines = [
                f"System health: {status}",
                f"CPU: {metrics['cpu']['total_percent']}% across {metrics['cpu']['logical_cores']} logical cores ({metrics['cpu']['physical_cores']} physical cores)",
                f"RAM: {metrics['memory']['ram_percent']}% used; {metrics['memory']['ram_used_gb']} GB of {metrics['memory']['ram_total_gb']} GB used; {metrics['memory']['ram_free_gb']} GB available",
            ]
            report_lines.extend(
                f"{disk['mountpoint']}: {disk['percent']}% used; {disk['free_gb']} GB free of {disk['total_gb']} GB"
                for disk in metrics["disks"]
            )
            if metrics["battery"]:
                battery = metrics["battery"]
                battery_state = "plugged in" if battery["power_plugged"] else "on battery"
                report_lines.append(
                    f"Battery: {battery['percent']}% ({battery_state}); {battery['time_left']}"
                )
            for issue in explanations:
                report_lines.append(
                    f"Issue: {issue['problem']}\nCause: {issue['explanation']}\nSolution: {issue['solution']}"
                )
            display_report = "\n".join(report_lines)
            self._output_response(spoken_summary, is_voice_input, speak_output)
            self.db.save_chat(mode_str, query, display_report, intent="system_health")
            return AssistantResponse(display_report, spoken_summary)

        # -------------------------------------------------------------
        # 4. REAL-TIME LIVE NEWS ANALYZER & CATEGORY FILTER
        # -------------------------------------------------------------
        elif intent == "real_time_news":
            category = None
            topic = None

            for cat in ["technology", "tech", "business", "science", "sports", "entertainment", "health", "world", "politics"]:
                if cat in cmd:
                    category = cat
                    break

            if not category:
                for kw in ["about ", "on ", "topic ", "for "]:
                    if kw in cmd:
                        topic = cmd.split(kw, 1)[1].strip()
                        break

            self.task_planner.step(0)
            console.print(f"[dim cyan]Fetching and summarizing live real-time news feeds ({category.title() if category else (topic.title() if topic else 'Global')})...[/dim cyan]")
            result = self.content_analyzer.analyze_news(topic=topic, category=category)
            self.task_planner.step(1)

            if result["status"] == "success":
                table = Table(title=f"[+] {result['header']}", border_style="bold yellow")
                table.add_column("Headline", style="bold white")
                table.add_column("Source", style="bold cyan")
                table.add_column("Published Date", style="dim white")

                for item in result["articles"]:
                    table.add_row(item["title"], item["source"], item["pub_date"])
                
                console.print(table)

                if "summary_bullets" in result:
                    console.print(Panel(
                        "\n".join(result["summary_bullets"]),
                        title=f"[+] {result['category']} News Key Takeaways",
                        border_style="cyan"
                    ))

                self._output_response(result["spoken_summary"], is_voice_input, speak_output)
                response_text = result["spoken_summary"]
                display_text = "\n".join(
                    [result["header"]]
                    + [
                        f"{index}. {article['title']} — {article['source']} ({article['pub_date']})\n{article['link']}"
                        for index, article in enumerate(result["articles"], 1)
                    ]
                    + (["\nKey takeaways:"] + result["summary_bullets"] if result.get("summary_bullets") else [])
                )
            else:
                console.print(f"[bold red][!] {result['message']}[/bold red]")
                self._output_response(result["spoken_summary"], is_voice_input, speak_output)
                response_text = result["spoken_summary"]
                display_text = result.get("message") or response_text

            self.task_planner.finish_from_result(result)

            self.db.save_chat(mode_str, query, display_text, intent="real_time_news")
            return AssistantResponse(display_text, response_text)

        # -------------------------------------------------------------
        # 5. SYSTEM NAVIGATION: APPS, FOLDERS, FILES, DRIVES, WEBSITES
        # -------------------------------------------------------------
        elif intent == "open_drive":
            target_drive = nlp_res.get("normalized_target", "C")
            self.task_planner.step(0)
            res = self.navigator.open_drive(target_drive)
            if res["status"] == "success":
                console.print(f"[bold green][+] {res['message']}[/bold green]")
            else:
                console.print(f"[bold red][!] {res['message']}[/bold red]")

            self.task_planner.finish_from_result(res)
            
            self._output_response(res["spoken_summary"], is_voice_input, speak_output)
            self.db.save_chat(mode_str, query, res["spoken_summary"], intent="open_drive")
            return res["spoken_summary"]

        elif intent == "search_folder":
            folder_query = nlp_res.get("normalized_target", "").strip()
            if not folder_query:
                msg = "Tell me the folder name you want me to find."
                self._output_response(msg, is_voice_input, speak_output)
                return msg

            search_root = None
            drive_hint = re.search(r"\b(?:in|from)\s+(?:the\s+)?([a-z])\s+drive\b", cmd)
            location_hint = re.search(
                r"\b(?:in|from)\s+(?:my\s+)?(downloads?|documents?|desktop|pictures|photos|videos|music)\b",
                cmd,
            )
            if drive_hint:
                search_root = f"{drive_hint.group(1).upper()}:\\"
            elif location_hint:
                search_root = self.navigator.known_folders.get(location_hint.group(1))

            self.task_planner.step(0)
            result = self.navigator.search_folders(folder_query, root_dir=search_root, limit=10)
            self.task_planner.step(1)
            if result["matches"]:
                table = Table(title=f"[+] Folder Search Results for '{folder_query}'", border_style="magenta")
                table.add_column("#", style="bold cyan")
                table.add_column("Folder", style="bold white")
                table.add_column("Full Path", style="dim white")
                for index, match in enumerate(result["matches"], 1):
                    table.add_row(str(index), match["name"], match["path"])
                console.print(table)
                self.task_planner.step(2)
            else:
                console.print(f"[yellow][!] {result['message']}[/yellow]")

            self.task_planner.finish_from_result(result)
            self._output_response(result["spoken_summary"], is_voice_input, speak_output)
            display_text = result.get("message") or result["spoken_summary"]
            self.db.save_chat(mode_str, query, display_text, intent="search_folder")
            return AssistantResponse(display_text, result["spoken_summary"])

        elif intent == "search_file":
            file_query = nlp_res.get("normalized_target") or cmd.replace("search file", "").replace("find file", "").strip()
            if not file_query:
                file_query = Prompt.ask("Enter file name to search for")

            self.task_planner.step(0)
            console.print(f"[dim cyan]Searching filesystem for files matching '{file_query}'...[/dim cyan]")
            res = self.navigator.search_files(file_query)
            self.task_planner.step(1)

            if res["status"] == "success":
                table = Table(title=f"[+] File Search Results for '{file_query}'", border_style="magenta")
                table.add_column("File Name", style="bold white")
                table.add_column("Size (KB)", style="bold cyan")
                table.add_column("Full Path", style="dim white")

                for m in res["matches"]:
                    table.add_row(m["name"], str(m["size_kb"]), m["path"])
                
                console.print(table)
                self._output_response(res["spoken_summary"], is_voice_input, speak_output)
                response_text = res["spoken_summary"]
                display_text = "\n".join(
                    [f"Files matching {file_query}:"]
                    + [f"{match['name']} — {match['size_kb']} KB\n{match['path']}" for match in res["matches"]]
                )
            else:
                console.print(f"[yellow][!] {res['message']}[/yellow]")
                self._output_response(res["spoken_summary"], is_voice_input, speak_output)
                response_text = res["spoken_summary"]
                display_text = res.get("message") or response_text

            self.task_planner.finish_from_result(res)

            self.db.save_chat(mode_str, query, display_text, intent="search_file")
            return AssistantResponse(display_text, response_text)

        elif intent == "open_folder":
            target = nlp_res.get("normalized_target") or cmd.replace("open folder", "").replace("open", "").strip()
            self.task_planner.step(0)
            res = self.navigator.open_folder_or_file(target)
            if res["status"] == "success":
                console.print(f"[bold green][+] {res['message']}[/bold green]")
            else:
                console.print(f"[bold red][!] {res['message']}[/bold red]")

            self.task_planner.finish_from_result(res)

            self._output_response(res["spoken_summary"], is_voice_input, speak_output)
            self.db.save_chat(mode_str, query, res["spoken_summary"], intent="open_folder")
            return res["spoken_summary"]

        elif intent == "launch_website":
            target = nlp_res.get("normalized_target") or cmd.replace("launch website", "").replace("launch", "").strip()
            
            search_query_arg = None
            if nlp_res.get("normalized_target") == "youtube.com" and re.search(r"\bplay\b", cmd):
                target = "youtube.com"
                search_query_arg = query

            self.task_planner.step(0)
            res = self.navigator.launch_website(target, search_query=search_query_arg)
            if res["status"] == "success":
                console.print(f"[bold green][+] {res['message']}[/bold green]")
            else:
                console.print(f"[bold red][!] {res['message']}[/bold red]")

            self.task_planner.finish_from_result(res)

            self._output_response(res["spoken_summary"], is_voice_input, speak_output)
            self.db.save_chat(mode_str, query, res["spoken_summary"], intent="launch_website")
            return res["spoken_summary"]

        elif intent == "open_application":
            target = nlp_res.get("normalized_target") or cmd.replace("open ", "").replace("run ", "").strip()
            self.task_planner.step(0)
            res = self.navigator.open_application(target)
            if res["status"] == "success":
                console.print(f"[bold green][+] {res['message']}[/bold green]")
            elif res["status"] == "warning":
                console.print(f"[bold yellow][?] {res['message']}[/bold yellow]")
            else:
                console.print(f"[bold red][!] {res['message']}[/bold red]")

            self.task_planner.finish_from_result(res)

            self._output_response(res["spoken_summary"], is_voice_input, speak_output)
            self.db.save_chat(mode_str, query, res["spoken_summary"], intent="open_application")
            return res["spoken_summary"]

        # -------------------------------------------------------------
        # 6. REAL-TIME DATE, DAY, TIME, & LOCATION COMMANDS
        # -------------------------------------------------------------
        elif intent == "time_date":
            time_info = self.time_loc_svc.get_time_info()
            table = Table(title="[+] Real-Time Date & Time Overview", border_style="magenta")
            table.add_column("Property", style="bold cyan")
            table.add_column("Value", style="bold white")
            table.add_row("Current Time", time_info["time"])
            table.add_row("Day of Week", time_info["day"])
            table.add_row("Formatted Date", time_info["date"])
            console.print(table)

            speech_text = time_info["spoken_time"]
            self._output_response(speech_text, is_voice_input, speak_output)
            display_text = (
                f"Current time: {time_info['time']}\n"
                f"Day: {time_info['day']}\n"
                f"Date: {time_info['date']}"
            )
            self.db.save_chat(mode_str, query, display_text, intent="time_date")
            return AssistantResponse(display_text, speech_text)

        elif intent == "location":
            console.print("[dim yellow]Fetching real-time IP geolocation parameters...[/dim yellow]")
            loc = self.time_loc_svc.get_location_info()
            table = Table(title="[+] Real-Time Geographic & Network Location", border_style="green")
            table.add_column("Property", style="bold cyan")
            table.add_column("Detail", style="bold white")
            table.add_row("City", loc.get("city", "Unknown"))
            table.add_row("Region / State", loc.get("region", "Unknown"))
            table.add_row("Country", loc.get("country", "Unknown"))
            table.add_row("Public IP", loc.get("ip", "Unknown"))
            table.add_row("Timezone", loc.get("timezone", "Unknown"))
            console.print(table)

            speech_text = f"You are currently located in {loc.get('city', 'your area')}, {loc.get('region', '')}, {loc.get('country', '')}."
            self._output_response(speech_text, is_voice_input, speak_output)
            display_text = "\n".join((
                f"City: {loc.get('city', 'Unknown')}",
                f"Region / State: {loc.get('region', 'Unknown')}",
                f"Country: {loc.get('country', 'Unknown')}",
                f"Public IP: {loc.get('ip', 'Unknown')}",
                f"Timezone: {loc.get('timezone', 'Unknown')}",
            ))
            self.db.save_chat(mode_str, query, display_text, intent="location")
            return AssistantResponse(display_text, speech_text)

        # -------------------------------------------------------------
        # 7. EXIT COMMANDS
        # -------------------------------------------------------------
        elif intent == "exit":
            farewell = "Goodbye! JARVIS system standing by."
            console.print(f"[bold yellow][*] {farewell}[/bold yellow]")
            self._output_response(farewell, is_voice_input, speak_output)
            self.db.save_chat(mode_str, query, farewell, intent="exit")
            self.running = False
            return farewell

        # -------------------------------------------------------------
        # 8. KNOWLEDGE QUERIES & UNRECOGNIZED INPUT FALLBACK
        # -------------------------------------------------------------
        elif intent == "general_topic":
            console.print(f"[dim yellow]Synthesizing real-time knowledge analysis for '{query}'...[/dim yellow]")
            response_text = self.ollama.generate(query)
            if response_text.startswith(("I can't reach Ollama", "Ollama is taking", "Ollama did not", "Ollama model ", "Ollama setup issue", "Ollama returned", "Ollama request failed")):
                self.task_planner.fail(response_text)
            else:
                self.task_planner.complete("Ollama response is ready.")
            console.print(Panel(response_text, title="[+] JARVIUS AI", border_style="blue"))
            self._output_response(response_text, is_voice_input, speak_output)

            self.db.save_chat(mode_str, query, response_text, intent="general_topic")
            return response_text
        else:
            fallback_msg = f"I did not understand '{query}'. Please ask a question or state a valid command."
            console.print(f"[yellow][!] {fallback_msg}[/yellow]")
            self._output_response(fallback_msg, is_voice_input, speak_output)
            self.db.save_chat(mode_str, query, fallback_msg, intent="unsupported")
            return fallback_msg

    def run_cli_loop(self):
        """Runs interactive CLI loop allowing continuous voice listening and instant text commands."""
        self.display_banner()
        console.print("[bold yellow][!] Hands-free Voice Mode is ACTIVE. JARVIS is listening...[/bold yellow]")
        console.print("[dim white]Type commands anytime or press Enter to trigger active voice listening.[/dim white]\n")

        # Play realistic cloned voice greeting on startup if available
        cloned_audio = getattr(Settings, "CLONED_STARTUP_AUDIO", None)
        if getattr(Settings, "CLONED_VOICE_ENABLED", True) and cloned_audio and os.path.exists(cloned_audio):
            self.voice.play_audio(cloned_audio, block=False)

        # Start continuous voice assistant in background thread
        self.voice_assistant.start_listening()
        # A tags check is cheap and non-blocking; the Ollama model stays unloaded
        # until a general-conversation request reaches the API.
        self.ollama.start_background_check()

        try:
            while self.running:
                user_input = safe_cli_input("\n[JARVIUS CLI] > ")
                if not user_input or user_input.lower() == "v":
                    console.print("[bold cyan][🎤] Manual Voice Trigger: Listening...[/bold cyan]")
                    self.voice_assistant.state_manager.transition_to(
                        VoiceState.LISTENING,
                        reason="Manual trigger via Enter/v"
                    )
                    continue

                if user_input.lower() in ["exit", "quit", "q"]:
                    break
                elif user_input.lower() in ["microphones", "mics"]:
                    self.process_command("microphones", is_voice_input=False)
                else:
                    self.process_command(user_input, is_voice_input=False)

        except KeyboardInterrupt:
            console.print("\n[bold yellow][!] Keyboard Interrupt. Exiting JARVIS...[/bold yellow]")

        finally:
            self.voice_assistant.stop_listening()
            self.voice.stop_speaking()
            console.print("[bold cyan][+] JARVIUS system offline.[/bold cyan]")

if __name__ == "__main__":
    app = JarviusAssistant()
    app.run_cli_loop()
