import os
import sys
import time
import webbrowser
import subprocess

# Ensure UTF-8 output encoding for Windows terminal
if sys.platform == 'win32':
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    sys.stderr.reconfigure(encoding='utf-8', errors='replace')

from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text
from rich.prompt import Prompt

from location_service import LocationAndTimeService
from system_analyzer import SystemAnalyzer
from voice_engine import VoiceEngine
from content_analyzer import ContentAnalyzer
from db_manager import DatabaseManager
from system_navigator import SystemNavigator

console = Console()

class JarviusAssistant:
    """
    JARVIUS Universal AI System & Voice Assistant (v3.5 Terminal Core).
    
    Integrated Capabilities:
    1. Intelligent System Health Diagnostics & Abnormal PC Behavior Engine
    2. SQLite Conversation History Database (Save, Search, Load Past Chats)
    3. Real-Time News Analysis with Category Filters & Multi-Article Summaries
    4. System Navigation (Open Apps, Folders, Drives, File Search, Website Launcher)
    5. Geolocation & Time Services
    6. Local OpenAI Whisper AI Voice Engine & PyTTSx3 Speech Synthesis
    """

    def __init__(self):
        self.time_loc_svc = LocationAndTimeService()
        self.analyzer = SystemAnalyzer()
        self.voice = VoiceEngine()
        self.content_analyzer = ContentAnalyzer()
        self.db = DatabaseManager()
        self.navigator = SystemNavigator()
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
        console.clear()
        console.print(Panel(
            Text(banner_text, style="bold cyan") + 
            Text("\n[+] JARVIUS VOICE & SYSTEM ASSISTANT v3.5", style="bold white center") +
            Text("\nIntelligent System Health | SQLite History | News Summarizer | Drive Navigator | Whisper AI Voice", style="dim cyan center"),
            title="[bold yellow]SYSTEM ONLINE[/bold yellow]",
            border_style="cyan"
        ))

    def process_command(self, query, is_voice_input=True):
        """Parses user intent and dispatches tasks to specialized engines."""
        if not query or not query.strip():
            return

        cmd = query.lower().strip()
        mode_str = "VOICE" if is_voice_input else "TEXT"
        console.print(f"\n[bold green]> Command Received ({mode_str}):[/bold green] [bold white]\"{query}\"[/bold white]")

        intent = "general"
        response_text = ""

        # -------------------------------------------------------------
        # 1. CONVERSATION HISTORY DATABASE COMMANDS
        # -------------------------------------------------------------
        if any(w in cmd for w in ["history", "past chat", "previous conversation", "saved chat", "view chats", "show chats"]):
            if "clear" in cmd or "delete" in cmd or "reset" in cmd:
                self.db.clear_history()
                msg = "Conversation history database has been cleared."
                console.print(f"[bold red][!] {msg}[/bold red]")
                response_text = msg
                intent = "clear_history"
            
            elif "search" in cmd or "find" in cmd:
                # Search keyword extraction
                search_term = cmd.replace("search history", "").replace("search chat", "").replace("find history", "").replace("search for", "").strip()
                if not search_term:
                    search_term = Prompt.ask("Enter keyword to search in history")
                
                results = self.db.search_history(search_term)
                if results:
                    table = Table(title=f"[+] Chat History Search Results for '{search_term}'", border_style="yellow")
                    table.add_column("ID", style="dim white")
                    table.add_column("Timestamp", style="cyan")
                    table.add_column("Mode", style="bold magenta")
                    table.add_column("User Command", style="bold white")
                    table.add_column("Jarvius Response Preview", style="dim cyan")

                    for r in results:
                        resp_preview = (r["response"][:60] + "...") if len(r["response"]) > 60 else r["response"]
                        table.add_row(str(r["id"]), r["timestamp"], r["mode"], r["query"], resp_preview)

                    console.print(table)
                    response_text = f"Found {len(results)} past conversation records matching '{search_term}'."
                else:
                    msg = f"No past conversation records found matching '{search_term}'."
                    console.print(f"[yellow][!] {msg}[/yellow]")
                    response_text = msg
                intent = "search_history"

            else:
                # Load recent history
                history = self.db.get_recent_history(limit=10)
                stats = self.db.get_stats()
                if history:
                    table = Table(title=f"[+] Recent Conversation History (Total Logs: {stats['total_chats']})", border_style="cyan")
                    table.add_column("ID", style="dim white")
                    table.add_column("Timestamp", style="cyan")
                    table.add_column("Mode", style="bold magenta")
                    table.add_column("User Query", style="bold white")
                    table.add_column("Jarvius Response", style="dim cyan")

                    for r in history:
                        resp_prev = (r["response"][:65] + "...") if len(r["response"]) > 65 else r["response"]
                        table.add_row(str(r["id"]), r["timestamp"], r["mode"], r["query"], resp_prev)

                    console.print(table)
                    response_text = f"Loaded recent conversation history. Total stored chats: {stats['total_chats']}."
                else:
                    msg = "No conversation history logged yet."
                    console.print(f"[yellow][!] {msg}[/yellow]")
                    response_text = msg
                intent = "load_history"

            self.voice.respond(response_text, is_voice_input=is_voice_input)
            self.db.save_chat(mode_str, query, response_text, intent=intent)
            return

        # -------------------------------------------------------------
        # 2. INTELLIGENT SYSTEM HEALTH MONITORING & ABNORMAL BEHAVIOR DIAGNOSTICS
        # -------------------------------------------------------------
        elif any(w in cmd for w in ["analyze system", "system health", "diagnose", "abnormal behavior", "pc status", "hardware", "cpu", "ram", "memory", "battery", "storage", "disk status"]):
            console.print("[dim cyan]Running intelligent system health monitoring & anomaly detection...[/dim cyan]")
            report = self.analyzer.analyze_health_and_problems()
            metrics = report["metrics"]
            status = report["health_status"]
            explanations = report["detailed_explanations"]

            status_style = "bold green" if status == "OPTIMAL" else ("bold yellow" if status == "WARNING" else "bold red")

            # Metrics Table
            table = Table(title=f"[+] System Diagnostics Report (Overall Health: [{status_style}]{status}[/{status_style}])", border_style="cyan")
            table.add_column("Hardware Component", style="bold blue")
            table.add_column("Utilization / Status Details", style="bold white")
            
            table.add_row("CPU Core Load", f"{metrics['cpu']['total_percent']}% across {metrics['cpu']['logical_cores']} cores ({metrics['cpu']['physical_cores']} physical)")
            table.add_row("RAM Memory", f"{metrics['memory']['ram_percent']}% used ({metrics['memory']['ram_used_gb']} GB used of {metrics['memory']['ram_total_gb']} GB, {metrics['memory']['ram_free_gb']} GB free)")
            
            for disk in metrics['disks']:
                table.add_row(f"Drive ({disk['mountpoint']})", f"{disk['percent']}% used ({disk['free_gb']} GB free of {disk['total_gb']} GB)")

            if metrics['battery']:
                bat_state = "Plugged In" if metrics['battery']['power_plugged'] else "On Battery"
                table.add_row("Battery Power", f"{metrics['battery']['percent']}% ({bat_state}) - {metrics['battery']['time_left']}")
            
            console.print(table)

            # Detailed Anomaly & Problem Explanation Panel
            if explanations:
                exp_lines = []
                for idx, exp in enumerate(explanations, 1):
                    exp_lines.append(f"[bold red]Issue #{idx}: {exp['problem']}[/bold red]")
                    exp_lines.append(f"  [bold yellow]Root Cause:[/bold yellow] {exp['explanation']}")
                    exp_lines.append(f"  [bold green]Solution:[/bold green] {exp['solution']}\n")

                console.print(Panel("\n".join(exp_lines), title="[!] Detected System Abnormalities & Solutions", border_style="bold red"))
            else:
                console.print(Panel("[bold green]All hardware parameters operating within optimal thresholds. No anomalies detected.[/bold green]", title="[+] System Health Check", border_style="green"))

            spoken_summary = self.analyzer.generate_spoken_report()
            self.voice.respond(spoken_summary, is_voice_input=is_voice_input)
            self.db.save_chat(mode_str, query, spoken_summary, intent="system_health")
            return

        # -------------------------------------------------------------
        # 3. SYSTEM SUGGESTIONS & OPTIMIZATION ADVICE
        # -------------------------------------------------------------
        elif any(w in cmd for w in ["suggestion", "suggestions", "advice", "recommendation", "recommendations", "how to fix", "optimize system"]):
            console.print("[dim cyan]Evaluating system optimization advice...[/dim cyan]")
            report = self.analyzer.analyze_health_and_problems()
            suggestions = report["suggestions"]

            sug_text = "\n".join([f"[+] {s}" for s in suggestions])
            console.print(Panel(sug_text, title="[*] Jarvius System Optimization Advice", border_style="bold yellow"))

            spoken_text = "Here are recommendations for your system. " + " ".join(suggestions)
            self.voice.respond(spoken_text, is_voice_input=is_voice_input)
            self.db.save_chat(mode_str, query, spoken_text, intent="system_suggestions")
            return

        # -------------------------------------------------------------
        # 4. REAL-TIME NEWS ANALYZER & CATEGORY FILTER
        # -------------------------------------------------------------
        elif "news" in cmd:
            # Extract category or topic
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

            console.print(f"[dim cyan]Fetching and summarizing live news feeds ({category.title() if category else (topic.title() if topic else 'Global')})...[/dim cyan]")
            result = self.content_analyzer.analyze_news(topic=topic, category=category)

            if result["status"] == "success":
                table = Table(title=f"[+] {result['header']}", border_style="bold yellow")
                table.add_column("Headline / Title", style="bold white")
                table.add_column("Publisher / Source", style="bold cyan")
                table.add_column("Date", style="dim white")

                for item in result["articles"]:
                    table.add_row(item["title"], item["source"], item["pub_date"])
                
                console.print(table)

                if "summary_bullets" in result:
                    console.print(Panel(
                        "\n".join(result["summary_bullets"]),
                        title=f"[+] {result['category']} News Key Takeaways",
                        border_style="cyan"
                    ))

                self.voice.respond(result["spoken_summary"], is_voice_input=is_voice_input)
                response_text = result["spoken_summary"]
            else:
                console.print(f"[bold red][!] {result['message']}[/bold red]")
                self.voice.respond(result["spoken_summary"], is_voice_input=is_voice_input)
                response_text = result["spoken_summary"]

            self.db.save_chat(mode_str, query, response_text, intent="real_time_news")
            return

        # -------------------------------------------------------------
        # 5. SYSTEM NAVIGATION: APPS, FOLDERS, FILES, DRIVES, WEBSITES
        # -------------------------------------------------------------
        # Drive Opening Commands (e.g., "open d drive", "open c drive", "open drive e")
        elif "drive" in cmd:
            words = cmd.split()
            drive_let = "C"
            for w in words:
                if len(w) == 1 and w.isalpha():
                    drive_let = w
                    break
                elif len(w) == 2 and w[1] == ':' and w[0].isalpha():
                    drive_let = w[0]
                    break

            res = self.navigator.open_drive(drive_let)
            if res["status"] == "success":
                console.print(f"[bold green][+] {res['message']}[/bold green]")
            else:
                console.print(f"[bold red][!] {res['message']}[/bold red]")
            
            self.voice.respond(res["spoken_summary"], is_voice_input=is_voice_input)
            self.db.save_chat(mode_str, query, res["spoken_summary"], intent="open_drive")
            return

        # Search Files Commands (e.g., "search file report.pdf", "find file main.py")
        elif "search file" in cmd or "find file" in cmd or "search for file" in cmd or "locate file" in cmd:
            file_query = (cmd.replace("search file", "")
                          .replace("find file", "")
                          .replace("search for file", "")
                          .replace("locate file", "").strip())
            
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
                self.voice.respond(res["spoken_summary"], is_voice_input=is_voice_input)
                response_text = res["spoken_summary"]
            else:
                console.print(f"[yellow][!] {res['message']}[/yellow]")
                self.voice.respond(res["spoken_summary"], is_voice_input=is_voice_input)
                response_text = res["spoken_summary"]

            self.db.save_chat(mode_str, query, response_text, intent="search_file")
            return

        # Open Folders / User Directories (e.g., "open downloads", "open documents", "open desktop", "open folder <path>")
        elif any(k in cmd for k in ["open downloads", "open documents", "open desktop", "open pictures", "open photos", "open videos", "open music", "open folder"]):
            target = (cmd.replace("open folder", "")
                      .replace("open", "").strip())
            
            res = self.navigator.open_folder_or_file(target)
            if res["status"] == "success":
                console.print(f"[bold green][+] {res['message']}[/bold green]")
            else:
                console.print(f"[bold red][!] {res['message']}[/bold red]")

            self.voice.respond(res["spoken_summary"], is_voice_input=is_voice_input)
            self.db.save_chat(mode_str, query, res["spoken_summary"], intent="open_folder")
            return

        # Launch Website Commands (e.g., "launch website github.com", "open google.com", "open youtube")
        elif cmd.startswith("launch ") or "website" in cmd or "site" in cmd or any(w in cmd for w in [".com", ".org", ".io", ".net"]):
            target = cmd.replace("launch website", "").replace("launch site", "").replace("open website", "").replace("open site", "").replace("launch", "").replace("open", "").strip()
            
            res = self.navigator.launch_website(target)
            if res["status"] == "success":
                console.print(f"[bold green][+] {res['message']}[/bold green]")
            else:
                console.print(f"[bold red][!] {res['message']}[/bold red]")

            self.voice.respond(res["spoken_summary"], is_voice_input=is_voice_input)
            self.db.save_chat(mode_str, query, res["spoken_summary"], intent="launch_website")
            return

        # Application Launcher Commands (e.g., "open notepad", "open calculator", "open chrome", "open vs code", "open task manager")
        elif cmd.startswith("open ") or cmd.startswith("run "):
            target = cmd.replace("open ", "").replace("run ", "").strip()
            
            # Check if target is a known app or generic application
            res = self.navigator.open_application(target)
            if res["status"] == "success":
                console.print(f"[bold green][+] {res['message']}[/bold green]")
            else:
                console.print(f"[bold red][!] {res['message']}[/bold red]")

            self.voice.respond(res["spoken_summary"], is_voice_input=is_voice_input)
            self.db.save_chat(mode_str, query, res["spoken_summary"], intent="open_application")
            return

        # -------------------------------------------------------------
        # 6. WEB ARTICLES & URL CONTENT ANALYZER
        # -------------------------------------------------------------
        elif "article" in cmd or "read url" in cmd or "analyze url" in cmd:
            words = query.split()
            url = None
            for w in words:
                if "http" in w or ".com" in w or ".org" in w or ".net" in w or ".io" in w:
                    url = w.strip()
                    break

            if url:
                console.print(f"[dim cyan]Scraping and analyzing web article '{url}'...[/dim cyan]")
                res = self.content_analyzer.analyze_url(url)
                if res["status"] == "success":
                    console.print(Panel(
                        f"[bold white]Title:[/bold white] {res['title']}\n"
                        f"[bold cyan]Word Count:[/bold cyan] {res['word_count']} words (~{res['read_time_mins']} min read)\n\n"
                        f"[bold yellow]Key Insights:[/bold yellow]\n" + "\n\n".join([f"• {p}" for p in res['key_paragraphs']]),
                        title="[+] Web Article Analysis",
                        border_style="cyan"
                    ))
                    self.voice.respond(res["spoken_summary"], is_voice_input=is_voice_input)
                    response_text = res["spoken_summary"]
                else:
                    console.print(f"[bold red][!] {res['message']}[/bold red]")
                    self.voice.respond(res["spoken_summary"], is_voice_input=is_voice_input)
                    response_text = res["spoken_summary"]

                self.db.save_chat(mode_str, query, response_text, intent="analyze_article")
                return

        # -------------------------------------------------------------
        # 7. LOCAL FILE CONTENT ANALYZER
        # -------------------------------------------------------------
        elif "analyze file" in cmd or "read file" in cmd:
            file_path = query.replace("analyze file", "").replace("read file", "").strip()
            if not file_path:
                file_path = Prompt.ask("Enter filepath to analyze")
            
            console.print(f"[dim cyan]Analyzing file content '{file_path}'...[/dim cyan]")
            res = self.content_analyzer.analyze_file(file_path)
            if res["status"] == "success":
                console.print(Panel(
                    f"[bold white]File Name:[/bold white] {res['file_name']}\n"
                    f"[bold cyan]Lines:[/bold cyan] {res['line_count']} | [bold cyan]Size:[/bold cyan] {res['file_size_kb']} KB\n\n"
                    f"[bold yellow]Content Preview:[/bold yellow]\n{res['preview']}",
                    title="[+] File Content Analysis",
                    border_style="magenta"
                ))
                self.voice.respond(res["spoken_summary"], is_voice_input=is_voice_input)
                response_text = res["spoken_summary"]
            else:
                console.print(f"[bold red][!] {res['message']}[/bold red]")
                self.voice.respond(res["spoken_summary"], is_voice_input=is_voice_input)
                response_text = res["spoken_summary"]

            self.db.save_chat(mode_str, query, response_text, intent="analyze_file")
            return

        # -------------------------------------------------------------
        # 8. DATE, DAY, & TIME COMMANDS
        # -------------------------------------------------------------
        elif any(w in cmd for w in ["time", "clock", "date", "day", "today"]):
            time_info = self.time_loc_svc.get_time_info()
            
            table = Table(title="[+] Time & Date Overview", border_style="magenta")
            table.add_column("Property", style="bold cyan")
            table.add_column("Value", style="bold white")
            table.add_row("Current Time", time_info["time"])
            table.add_row("Day of Week", time_info["day"])
            table.add_row("Formatted Date", time_info["date"])
            console.print(table)

            if "time" in cmd and "date" not in cmd and "day" not in cmd:
                speech_text = f"The time is {time_info['short_time']}."
            elif "day" in cmd and "time" not in cmd:
                speech_text = f"Today is {time_info['day']}."
            elif "date" in cmd:
                speech_text = f"Today's date is {time_info['date']}."
            else:
                speech_text = time_info["spoken_time"]

            self.voice.respond(speech_text, is_voice_input=is_voice_input)
            self.db.save_chat(mode_str, query, speech_text, intent="time_date")
            return

        # -------------------------------------------------------------
        # 9. LOCATION & GEOLOCATION COMMANDS
        # -------------------------------------------------------------
        elif any(w in cmd for w in ["location", "where am i", "my location", "ip address", "city", "country", "where i am"]):
            console.print("[dim yellow]Fetching geolocation parameters...[/dim yellow]")
            loc = self.time_loc_svc.get_location_info()

            table = Table(title="[+] Geographic & Network Location", border_style="green")
            table.add_column("Property", style="bold cyan")
            table.add_column("Detail", style="bold white")
            table.add_row("City", loc.get("city", "Unknown"))
            table.add_row("Region / State", loc.get("region", "Unknown"))
            table.add_row("Country", loc.get("country", "Unknown"))
            table.add_row("Public IP", loc.get("ip", "Unknown"))
            table.add_row("ISP / Network", loc.get("isp", "Unknown"))
            table.add_row("Timezone", loc.get("timezone", "Unknown"))
            console.print(table)

            speech_text = loc.get("spoken_location", "Location parameters acquired.")
            self.voice.respond(speech_text, is_voice_input=is_voice_input)
            self.db.save_chat(mode_str, query, speech_text, intent="location")
            return

        # -------------------------------------------------------------
        # 10. GREETINGS & GENERAL CONVERSATION
        # -------------------------------------------------------------
        elif any(w in cmd for w in ["hello", "hi jarvius", "hey jarvius", "who are you", "what can you do"]):
            reply = ("Hello! I am Jarvius, your universal voice & system assistant. "
                     "I can monitor system health and PC anomalies, save and search conversation history, "
                     "fetch live categorized news, open applications, folders, and drives, search files, or launch websites.")
            console.print(Panel(reply, title="[+] Jarvius", border_style="cyan"))
            self.voice.respond(reply, is_voice_input=is_voice_input)
            self.db.save_chat(mode_str, query, reply, intent="greeting")
            return

        # -------------------------------------------------------------
        # 11. EXIT COMMANDS
        # -------------------------------------------------------------
        elif any(w in cmd for w in ["exit", "quit", "goodbye", "bye", "shutdown"]):
            farewell = "Goodbye! Jarvius system standing by."
            console.print(f"[bold yellow][*] {farewell}[/bold yellow]")
            self.voice.respond(farewell, is_voice_input=is_voice_input)
            self.db.save_chat(mode_str, query, farewell, intent="exit")
            self.running = False
            return

        # -------------------------------------------------------------
        # UNRECOGNIZED COMMAND FALLBACK -> Universal Knowledge Synthesis
        # -------------------------------------------------------------
        else:
            console.print(f"[dim yellow]Synthesizing analysis for '{query}'...[/dim yellow]")
            res = self.content_analyzer.analyze_topic(query)
            if res["status"] == "success":
                console.print(Panel(
                    f"[bold white]Subject:[/bold white] {res['title']}\n"
                    f"[bold yellow]Analysis Summary:[/bold yellow]\n{res['summary']}",
                    title=f"[+] Analysis: {res['title']}",
                    border_style="blue"
                ))
                self.voice.respond(res["spoken_summary"], is_voice_input=is_voice_input)
                response_text = res["spoken_summary"]
            else:
                fallback_msg = f"I processed '{query}'. Ask me to analyze system, show history, fetch tech news, open D drive, or search file."
                console.print(f"[yellow][?] {fallback_msg}[/yellow]")
                self.voice.respond(fallback_msg, is_voice_input=is_voice_input)
                response_text = fallback_msg

            self.db.save_chat(mode_str, query, response_text, intent="general_topic")

    def run(self):
        """Main loop with Persistent (Sticky) Active Mode."""
        self.display_banner()
        
        has_mic = self.voice.check_microphone()
        self.active_mode = "v" if has_mic else "t"

        mode_title = "VOICE" if self.active_mode == 'v' else "TEXT"
        console.print(f"[bold cyan][+] Active Chat Mode: [{mode_title} MODE][/bold cyan]")
        console.print("[dim]Type 'switch' or 'mode' at any time to change mode. Type 'quit' or 'q' to exit.[/dim]\n")

        if has_mic:
            self.voice.speak("Jarvius system online. Active mode set to voice.")
        
        while self.running:
            try:
                # ---------------------------------------------------------
                # TEXT MODE LOOP (Stays in Text Mode until user switches)
                # ---------------------------------------------------------
                if self.active_mode == "t":
                    console.print("\n" + "-" * 60)
                    console.print("[bold blue][💬 TEXT MODE ACTIVE][/bold blue] [dim](Type 'switch' to change to Voice Mode, 'q' to quit)[/dim]")
                    typed_cmd = Prompt.ask("[bold blue]Type command[/bold blue]").strip()
                    
                    if not typed_cmd:
                        continue

                    if typed_cmd.lower() in ["q", "quit", "exit"]:
                        self.process_command("exit", is_voice_input=False)
                        break
                    elif typed_cmd.lower() in ["switch", "mode", "v", "voice", "switch mode"]:
                        if not has_mic:
                            console.print("[bold red][!] Microphone is not available on this system. Remaining in Text Mode.[/bold red]")
                        else:
                            self.active_mode = "v"
                            console.print("[bold green][🎤] Switched to VOICE MODE.[/bold green]")
                            self.voice.speak("Switched to voice mode.")
                        continue

                    self.process_command(typed_cmd, is_voice_input=False)

                # ---------------------------------------------------------
                # VOICE MODE LOOP (Stays in Voice Mode until user switches)
                # ---------------------------------------------------------
                elif self.active_mode == "v":
                    if not has_mic:
                        console.print("[bold yellow][!] No active microphone. Auto-switching to Text Mode.[/bold yellow]")
                        self.active_mode = "t"
                        continue

                    console.print("\n" + "-" * 60)
                    console.print("[bold green][🎤 VOICE MODE ACTIVE][/bold green] [dim](Say command, or type 't'/'switch' to switch to Text Mode, 'q' to quit)[/dim]")
                    
                    text, err = self.voice.listen_from_mic(timeout=6, phrase_time_limit=10)
                    if text:
                        if text.lower() in ["switch to text", "text mode", "switch mode", "change to text"]:
                            self.active_mode = "t"
                            console.print("[bold blue][💬] Switched to TEXT MODE.[/bold blue]")
                            self.voice.speak("Switched to text mode.")
                            continue
                        elif text.lower() in ["exit system", "shutdown system", "quit jarvius", "goodbye"]:
                            self.process_command("exit", is_voice_input=True)
                            break
                        
                        self.process_command(text, is_voice_input=True)
                    else:
                        console.print(f"[yellow][!] {err}[/yellow]")
                        choice = Prompt.ask("[bold cyan]Select Action[/bold cyan] ([V] Voice | [T] Text Mode | [Q] Quit)", choices=["v", "t", "q", ""], default="v")
                        if choice.lower() == "q":
                            self.process_command("exit", is_voice_input=False)
                            break
                        elif choice.lower() == "t":
                            self.active_mode = "t"
                            console.print("[bold blue][💬] Switched to TEXT MODE.[/bold blue]")

            except KeyboardInterrupt:
                console.print("\n[bold yellow]Jarvius session terminated by user.[/bold yellow]")
                break
            except Exception as e:
                console.print(f"[bold red]Unexpected error in main loop: {e}[/bold red]")

if __name__ == "__main__":
    assistant = JarviusAssistant()
    assistant.run()

