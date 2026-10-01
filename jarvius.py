import os
import sys
import time
import re
import webbrowser
import subprocess
import random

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
from core.console_io import console, safe_console_print, safe_cli_input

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
        self.time_loc_svc = LocationAndTimeService()
        self.analyzer = SystemAnalyzer()
        self.voice_assistant = VoiceAssistant(command_callback=self.process_command_quiet)
        self.voice = VoiceEngine(assistant=self.voice_assistant)
        self.content_analyzer = ContentAnalyzer()
        self.db = DatabaseManager()
        self.navigator = SystemNavigator()
        self.safety_gate = ToolSafetyGate()
        self.running = True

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

    def process_command_quiet(self, query):
        """Processes command from background voice assistant callback and returns response text without duplicate TTS."""
        return self.process_command(query, is_voice_input=True, speak_output=False)

    def _output_response(self, text, is_voice_input, speak_output):
        """Helper to speak response via VoiceEngine only when requested."""
        if speak_output:
            self.voice.respond(text, is_voice_input=is_voice_input)

    def process_command(self, query, is_voice_input=True, speak_output=True):
        """Parses user intent via NLP Router and dispatches tasks to specialized engines with Tool Safety Gates."""
        if not query or not str(query).strip():
            msg = "Please provide a valid command."
            console.print(f"[yellow][!] {msg}[/yellow]")
            return msg

        cmd = str(query).lower().strip()
        mode_str = "VOICE" if is_voice_input else "TEXT"
        console.print(f"\n[bold green]> Command Received ({mode_str}):[/bold green] [bold white]\"{query}\"[/bold white]")

        # -------------------------------------------------------------
        # 0. GREETINGS & WAKE-WORD RESPONSES (HIGHEST PRIORITY)
        # -------------------------------------------------------------
        greeting_words = ["hey jarvis", "hey jardvis", "hey, jardvis", "hey, jarvis", "jardvis", "jarvis", "hi jarvis", "hi jardvis", "hello jarvis", "hello jardvis", "namaste jarvis", "namaste", "hello", "hi", "hey"]
        clean_cmd_text = re.sub(r'[?\!\,\;]', '', cmd).strip()
        
        nlp_res = NLPRouter.classify_intent(query)
        intent = nlp_res["action_name"]

        if nlp_res["intent_type"] == "GREETING" or intent == "greeting" or clean_cmd_text in greeting_words:
            greetings = [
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
                    self.db.clear_history()
                    msg = "Conversation history database has been cleared."
                    console.print(f"[bold red][!] {msg}[/bold red]")
                    self._output_response(msg, is_voice_input, speak_output)
                    return msg
            else:
                msg = "Action cancelled."
                console.print(f"[bold yellow][!] {msg}[/bold yellow]")
                self._output_response(msg, is_voice_input, speak_output)
                return msg

        # Check if intent requires safety confirmation
        if nlp_res["requires_confirmation"]:
            msg = self.safety_gate.request_confirmation(intent, {"target": nlp_res["normalized_target"]})
            self._output_response(msg, is_voice_input, speak_output)
            return msg

        response_text = ""

        # -------------------------------------------------------------
        # MICROPHONE MANAGEMENT COMMANDS
        # -------------------------------------------------------------
        if any(w in cmd for w in ["microphones", "mics", "select mic", "change mic", "list mics"]):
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
            else:
                msg = "No audio input microphones detected."
                console.print(f"[yellow][!] {msg}[/yellow]")

            self._output_response(msg, is_voice_input, speak_output)
            return msg

        # -------------------------------------------------------------
        # 1. MULTILINGUAL WORLD LANGUAGES COMMANDS
        # -------------------------------------------------------------
        elif any(w in cmd for w in ["language", "languages", "multilingual", "translate"]):
            if "switch" in cmd or "set" in cmd or "change" in cmd:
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
                self.db.save_chat(mode_str, query, msg, intent="list_languages")
                return msg

        # -------------------------------------------------------------
        # 2. CONVERSATION HISTORY DATABASE COMMANDS (JSON Format)
        # -------------------------------------------------------------
        elif intent == "load_history" or any(w in cmd for w in ["history", "past chat", "previous conversation", "saved chat", "view chats", "show chats"]):
            if "clear" in cmd or "delete" in cmd or "reset" in cmd:
                msg = self.safety_gate.request_confirmation("clear_history")
                self._output_response(msg, is_voice_input, speak_output)
                return msg
            
            chats = self.db.get_recent_chats(limit=5)
            if not chats:
                msg = "No saved chat history found in the database."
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

            self._output_response(msg, is_voice_input, speak_output)
            self.db.save_chat(mode_str, query, msg, intent="load_history")
            return msg

        # -------------------------------------------------------------
        # 3. REAL-TIME DATA ANALYSIS: INTELLIGENT SYSTEM HEALTH DIAGNOSTICS
        # -------------------------------------------------------------
        elif intent == "system_health" or nlp_res.get("ml_intent") in ["BATTERY_STATUS", "RAM_STATUS", "CPU_STATUS", "GPU_STATUS", "STORAGE_STATUS"] or any(w in cmd for w in ["analyze system", "system health", "diagnose", "pc status", "my pc", "hardware", "cpu", "ram", "memory", "battery", "gpu", "storage", "disk"]):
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

            spoken_summary = self.analyzer.generate_spoken_report()
            self._output_response(spoken_summary, is_voice_input, speak_output)
            self.db.save_chat(mode_str, query, spoken_summary, intent="system_health")
            return spoken_summary

        # -------------------------------------------------------------
        # 4. REAL-TIME LIVE NEWS ANALYZER & CATEGORY FILTER
        # -------------------------------------------------------------
        elif intent == "real_time_news" or "news" in cmd:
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

            console.print(f"[dim cyan]Fetching and summarizing live real-time news feeds ({category.title() if category else (topic.title() if topic else 'Global')})...[/dim cyan]")
            result = self.content_analyzer.analyze_news(topic=topic, category=category)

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
            else:
                console.print(f"[bold red][!] {result['message']}[/bold red]")
                self._output_response(result["spoken_summary"], is_voice_input, speak_output)
                response_text = result["spoken_summary"]

            self.db.save_chat(mode_str, query, response_text, intent="real_time_news")
            return response_text

        # -------------------------------------------------------------
        # 5. SYSTEM NAVIGATION: APPS, FOLDERS, FILES, DRIVES, WEBSITES
        # -------------------------------------------------------------
        elif intent == "open_drive" or "drive" in cmd:
            target_drive = nlp_res.get("normalized_target", "C")
            res = self.navigator.open_drive(target_drive)
            if res["status"] == "success":
                console.print(f"[bold green][+] {res['message']}[/bold green]")
            else:
                console.print(f"[bold red][!] {res['message']}[/bold red]")
            
            self._output_response(res["spoken_summary"], is_voice_input, speak_output)
            self.db.save_chat(mode_str, query, res["spoken_summary"], intent="open_drive")
            return res["spoken_summary"]

        elif intent == "search_file" or "search file" in cmd or "find file" in cmd:
            file_query = nlp_res.get("normalized_target") or cmd.replace("search file", "").replace("find file", "").strip()
            if not file_query:
                file_query = Prompt.ask("Enter file name to search for")

            console.print(f"[dim cyan]Searching filesystem for files matching '{file_query}'...[/dim cyan]")
            res = self.navigator.search_files(file_query)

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
            else:
                console.print(f"[yellow][!] {res['message']}[/yellow]")
                self._output_response(res["spoken_summary"], is_voice_input, speak_output)
                response_text = res["spoken_summary"]

            self.db.save_chat(mode_str, query, response_text, intent="search_file")
            return response_text

        elif intent == "open_folder" or any(k in cmd for k in ["open downloads", "open documents", "open desktop", "open pictures", "open photos", "open videos", "open music"]):
            target = nlp_res.get("normalized_target") or cmd.replace("open folder", "").replace("open", "").strip()
            res = self.navigator.open_folder_or_file(target)
            if res["status"] == "success":
                console.print(f"[bold green][+] {res['message']}[/bold green]")
            else:
                console.print(f"[bold red][!] {res['message']}[/bold red]")

            self._output_response(res["spoken_summary"], is_voice_input, speak_output)
            self.db.save_chat(mode_str, query, res["spoken_summary"], intent="open_folder")
            return res["spoken_summary"]

        elif intent == "launch_website" or nlp_res.get("ml_intent") == "PLAY_YOUTUBE" or cmd.startswith("launch website") or "website" in cmd or "youtube" in cmd or any(w in cmd for w in [".com", ".org", ".io", ".net"]):
            target = nlp_res.get("normalized_target") or cmd.replace("launch website", "").replace("launch", "").strip()
            
            search_query_arg = None
            if nlp_res.get("ml_intent") == "PLAY_YOUTUBE" or "youtube" in cmd:
                target = "youtube.com"
                search_query_arg = query

            res = self.navigator.launch_website(target, search_query=search_query_arg)
            if res["status"] == "success":
                console.print(f"[bold green][+] {res['message']}[/bold green]")
            else:
                console.print(f"[bold red][!] {res['message']}[/bold red]")

            self._output_response(res["spoken_summary"], is_voice_input, speak_output)
            self.db.save_chat(mode_str, query, res["spoken_summary"], intent="launch_website")
            return res["spoken_summary"]

        elif intent == "open_application" or nlp_res.get("ml_intent") == "OPEN_APP" or cmd.startswith("open ") or cmd.startswith("run ") or any(kw in cmd for kw in ["browser", "chrome", "notepad"]):
            target = nlp_res.get("normalized_target") or cmd.replace("open ", "").replace("run ", "").strip()
            res = self.navigator.open_application(target)
            if res["status"] == "success":
                console.print(f"[bold green][+] {res['message']}[/bold green]")
            else:
                console.print(f"[bold red][!] {res['message']}[/bold red]")

            self._output_response(res["spoken_summary"], is_voice_input, speak_output)
            self.db.save_chat(mode_str, query, res["spoken_summary"], intent="open_application")
            return res["spoken_summary"]

        # -------------------------------------------------------------
        # 6. REAL-TIME DATE, DAY, TIME, & LOCATION COMMANDS
        # -------------------------------------------------------------
        elif intent == "time_date" or any(w in cmd for w in ["time", "clock", "date", "day", "today"]):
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
            self.db.save_chat(mode_str, query, speech_text, intent="time_date")
            return speech_text

        elif intent == "location" or any(w in cmd for w in ["location", "where am i", "my location", "ip address", "city"]):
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
            self.db.save_chat(mode_str, query, speech_text, intent="location")
            return speech_text

        # -------------------------------------------------------------
        # 7. EXIT COMMANDS
        # -------------------------------------------------------------
        elif any(w in cmd for w in ["exit", "quit", "goodbye", "bye", "shutdown"]):
            farewell = "Goodbye! JARVIS system standing by."
            console.print(f"[bold yellow][*] {farewell}[/bold yellow]")
            self._output_response(farewell, is_voice_input, speak_output)
            self.db.save_chat(mode_str, query, farewell, intent="exit")
            self.running = False
            return farewell

        # -------------------------------------------------------------
        # 8. KNOWLEDGE QUERIES & UNRECOGNIZED INPUT FALLBACK
        # -------------------------------------------------------------
        elif intent == "general_topic" or nlp_res.get("ml_intent") == "WIKIPEDIA_SEARCH" or nlp_res.get("intent_type") == "CONVERSATION" or any(cmd.startswith(prefix) for prefix in ["who is ", "what is ", "tell me about ", "explain ", "describe ", "define ", "information about ", "search wikipedia "]):
            console.print(f"[dim yellow]Synthesizing real-time knowledge analysis for '{query}'...[/dim yellow]")
            res = self.content_analyzer.analyze_topic(query)
            if res["status"] == "success":
                console.print(Panel(
                    f"[bold white]Subject:[/bold white] {res['title']}\n"
                    f"[bold yellow]Real-Time Analysis Summary:[/bold yellow]\n{res['summary']}",
                    title=f"[+] Real-Time Analysis: {res['title']}",
                    border_style="blue"
                ))
                self._output_response(res["spoken_summary"], is_voice_input, speak_output)
                response_text = res["spoken_summary"]
            else:
                fallback_msg = f"I processed '{query}'. Ask me to analyze system, show history, fetch tech news, open D drive, or search file."
                console.print(f"[yellow][!] {fallback_msg}[/yellow]")
                self._output_response(fallback_msg, is_voice_input, speak_output)
                response_text = fallback_msg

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

        # Start continuous voice assistant in background thread
        self.voice_assistant.start_listening()

        try:
            while self.running:
                user_input = safe_cli_input("\n[JARVIUS CLI] > ")
                if not user_input:
                    continue

                if user_input.lower() in ["exit", "quit", "q"]:
                    break
                elif user_input.lower() in ["microphones", "mics"]:
                    self.process_command("microphones", is_voice_input=False)
                elif user_input.lower() == "v":
                    console.print("[bold cyan][🎤] Voice Mode Listening...[/bold cyan]")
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
