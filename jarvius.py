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

console = Console()

class JarviusAssistant:
    """
    Jarvius Universal AI System & Content Assistant (Terminal Engine).
    
    Modules Integrated:
    1. SystemAnalyzer - Hardware metrics, health alerts, optimization recommendations.
    2. LocationAndTimeService - Time, date, day of week, IP-based geolocation.
    3. ContentAnalyzer - Live news, web articles, files, topics, concepts, models.
    4. VoiceEngine - Whisper AI speech recognition, noise filtering, dynamic volume gain, TTS output.
    """

    def __init__(self):
        self.time_loc_svc = LocationAndTimeService()
        self.analyzer = SystemAnalyzer()
        self.voice = VoiceEngine()
        self.content_analyzer = ContentAnalyzer()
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
            Text("\n[+] JARVIUS VOICE & SYSTEM ASSISTANT v3.0", style="bold white center") +
            Text("\nTerminal Core | Hardware Health | Content & News Analyzer | Whisper AI Voice", style="dim cyan center"),
            title="[bold yellow]SYSTEM ONLINE[/bold yellow]",
            border_style="cyan"
        ))

    def process_command(self, query, is_voice_input=True):
        """Parses user intent and dispatches tasks to specialized engines."""
        if not query:
            return

        cmd = query.lower().strip()
        mode_str = "VOICE" if is_voice_input else "TEXT"
        console.print(f"\n[bold green]> Command Received ({mode_str}):[/bold green] [bold white]\"{query}\"[/bold white]")

        # -------------------------------------------------------------
        # 1. CONTENT ANALYZER COMMANDS (News, Articles, URLs, Files, Topics, Models)
        # -------------------------------------------------------------
        if "news" in cmd:
            # Extract specific topic if mentioned (e.g. "analyze news about AI")
            topic = None
            for kw in ["about ", "on ", "topic ", "for "]:
                if kw in cmd:
                    topic = cmd.split(kw, 1)[1].strip()
                    break
            
            console.print("[dim cyan]Fetching and analyzing live news feeds...[/dim cyan]")
            result = self.content_analyzer.analyze_news(topic=topic)

            if result["status"] == "success":
                table = Table(title=f"[+] {result['header']}", border_style="bold yellow")
                table.add_column("Headline / Title", style="bold white")
                table.add_column("Publisher / Source", style="bold cyan")
                table.add_column("Date", style="dim white")

                for item in result["articles"]:
                    table.add_row(item["title"], item["source"], item["pub_date"])
                
                console.print(table)
                self.voice.respond(result["spoken_summary"], is_voice_input=is_voice_input)
            else:
                console.print(f"[bold red][!] {result['message']}[/bold red]")
                self.voice.respond(result["spoken_summary"], is_voice_input=is_voice_input)
            return

        elif "article" in cmd or "url" in cmd or "website" in cmd or "http" in cmd:
            # Extract URL or topic
            words = query.split()
            url = None
            for w in words:
                if "http" in w or ".com" in w or ".org" in w or ".net" in w or ".io" in w:
                    url = w.strip()
                    break

            if url:
                console.print(f"[dim cyan]Scraping and analyzing URL '{url}'...[/dim cyan]")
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
                else:
                    console.print(f"[bold red][!] {res['message']}[/bold red]")
                    self.voice.respond(res["spoken_summary"], is_voice_input=is_voice_input)
                return

        elif "analyze file" in cmd or "read file" in cmd:
            # Extract filepath
            file_path = query.replace("analyze file", "").replace("read file", "").strip()
            if not file_path:
                file_path = Prompt.ask("Enter filepath to analyze")
            
            console.print(f"[dim cyan]Analyzing file '{file_path}'...[/dim cyan]")
            res = self.content_analyzer.analyze_file(file_path)
            if res["status"] == "success":
                console.print(Panel(
                    f"[bold white]File Name:[/bold white] {res['file_name']}\n"
                    f"[bold cyan]Lines:[/bold cyan] {res['line_count']} | [bold cyan]Size:[/bold cyan] {res['file_size_kb']} KB\n\n"
                    f"[bold yellow]Preview:[/bold yellow]\n{res['preview']}",
                    title="[+] File Content Analysis",
                    border_style="magenta"
                ))
                self.voice.respond(res["spoken_summary"], is_voice_input=is_voice_input)
            else:
                console.print(f"[bold red][!] {res['message']}[/bold red]")
                self.voice.respond(res["spoken_summary"], is_voice_input=is_voice_input)
            return

        elif "analyze" in cmd and any(w in cmd for w in ["topic", "concept", "model", "ai", "technology", "quantum", "history", "what is"]):
            # Extract topic term
            topic = cmd.replace("analyze topic", "").replace("analyze model", "").replace("analyze concept", "").replace("analyze", "").replace("what is", "").strip()
            if not topic:
                topic = "Artificial Intelligence"

            console.print(f"[dim cyan]Synthesizing analysis for topic '{topic}'...[/dim cyan]")
            res = self.content_analyzer.analyze_topic(topic)
            if res["status"] in ["success", "warning"]:
                console.print(Panel(
                    f"[bold white]Subject:[/bold white] {res['title']}\n"
                    f"[bold cyan]Category:[/bold cyan] {res.get('description', 'Topic Analysis')}\n\n"
                    f"[bold yellow]Analysis Summary:[/bold yellow]\n{res['summary']}",
                    title=f"[+] Topic & Knowledge Synthesis: {res['title']}",
                    border_style="blue"
                ))
                self.voice.respond(res["spoken_summary"], is_voice_input=is_voice_input)
            else:
                console.print(f"[bold red][!] {res['message']}[/bold red]")
                self.voice.respond(res["spoken_summary"], is_voice_input=is_voice_input)
            return

        # -------------------------------------------------------------
        # 2. DATE, DAY, & TIME COMMANDS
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
            return

        # -------------------------------------------------------------
        # 3. LOCATION & GEOLOCATION COMMANDS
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
            return

        # -------------------------------------------------------------
        # 4. SYSTEM HEALTH DIAGNOSTICS & HARDWARE ANALYSIS
        # -------------------------------------------------------------
        elif any(w in cmd for w in ["analyze system", "system health", "diagnose", "hardware", "cpu", "ram", "memory", "battery", "storage", "disk", "system status"]):
            console.print("[dim cyan]Running comprehensive system diagnostics...[/dim cyan]")
            report = self.analyzer.analyze_health_and_problems()
            metrics = report["metrics"]
            status = report["health_status"]

            status_style = "bold green" if status == "OPTIMAL" else ("bold yellow" if status == "WARNING" else "bold red")

            # Metrics Table
            table = Table(title=f"[+] System Diagnostics Report (Health: [{status_style}]{status}[/{status_style}])", border_style="cyan")
            table.add_column("Hardware Component", style="bold blue")
            table.add_column("Current Utilization / Status", style="bold white")
            
            table.add_row("CPU Load", f"{metrics['cpu']['total_percent']}% ({metrics['cpu']['logical_cores']} cores)")
            table.add_row("RAM Memory", f"{metrics['memory']['ram_percent']}% ({metrics['memory']['ram_used_gb']} GB / {metrics['memory']['ram_total_gb']} GB)")
            
            for disk in metrics['disks']:
                table.add_row(f"Drive ({disk['mountpoint']})", f"{disk['percent']}% used ({disk['free_gb']} GB free of {disk['total_gb']} GB)")

            if metrics['battery']:
                bat_state = "Plugged In" if metrics['battery']['power_plugged'] else "On Battery"
                table.add_row("Battery", f"{metrics['battery']['percent']}% ({bat_state}) - {metrics['battery']['time_left']}")
            
            console.print(table)

            # Problems Found Panel
            if report["problems"]:
                prob_text = "\n".join([f"* {p}" for p in report["problems"]])
                console.print(Panel(prob_text, title="[!] Problems Detected", border_style="red"))

            spoken_summary = self.analyzer.generate_spoken_report()
            self.voice.respond(spoken_summary, is_voice_input=is_voice_input)
            return

        # -------------------------------------------------------------
        # 5. SYSTEM SUGGESTIONS & OPTIMIZATION ADVICE
        # -------------------------------------------------------------
        elif any(w in cmd for w in ["suggestion", "suggestions", "advice", "recommend", "recommendation", "recommendations", "optimize", "fix"]):
            console.print("[dim cyan]Evaluating system optimization options...[/dim cyan]")
            report = self.analyzer.analyze_health_and_problems()
            suggestions = report["suggestions"]

            sug_text = "\n".join([f"[+] {s}" for s in suggestions])
            console.print(Panel(sug_text, title="[*] Jarvius System Recommendations", border_style="bold yellow"))

            spoken_text = "Here are my recommendations for your system. " + " ".join(suggestions)
            self.voice.respond(spoken_text, is_voice_input=is_voice_input)
            return

        # -------------------------------------------------------------
        # 6. APPLICATION LAUNCHER & WEB SEARCH
        # -------------------------------------------------------------
        elif cmd.startswith("open ") or "launch " in cmd:
            target = cmd.replace("open ", "").replace("launch ", "").strip()
            
            if "notepad" in target:
                subprocess.Popen(["notepad.exe"])
                msg = "Opening Notepad."
            elif "calculator" in target or "calc" in target:
                subprocess.Popen(["calc.exe"])
                msg = "Opening Calculator."
            elif "task manager" in target or "taskmgr" in target:
                subprocess.Popen(["taskmgr.exe"])
                msg = "Opening Task Manager."
            elif "google" in target:
                webbrowser.open("https://www.google.com")
                msg = "Opening Google."
            elif "youtube" in target:
                webbrowser.open("https://www.youtube.com")
                msg = "Opening YouTube."
            else:
                webbrowser.open(f"https://www.google.com/search?q={target}")
                msg = f"Searching for {target} online."

            console.print(f"[bold green][+] {msg}[/bold green]")
            self.voice.respond(msg, is_voice_input=is_voice_input)
            return

        elif cmd.startswith("search ") or cmd.startswith("google "):
            query_term = cmd.replace("search ", "").replace("google ", "").strip()
            webbrowser.open(f"https://www.google.com/search?q={query_term}")
            msg = f"Searching online for {query_term}."
            console.print(f"[bold green][+] {msg}[/bold green]")
            self.voice.respond(msg, is_voice_input=is_voice_input)
            return

        # -------------------------------------------------------------
        # 7. GREETINGS & GENERAL CONVERSATION
        # -------------------------------------------------------------
        elif any(w in cmd for w in ["hello", "hi jarvius", "hey jarvius", "who are you", "what can you do"]):
            reply = ("Hello! I am Jarvius, your universal voice assistant. "
                     "I can analyze your PC hardware, detect performance issues, provide optimization suggestions, "
                     "analyze live news, web articles, files, and topics, or give date, day, time, and location. How can I help?")
            console.print(Panel(reply, title="[+] Jarvius", border_style="cyan"))
            self.voice.respond(reply, is_voice_input=is_voice_input)
            return

        # -------------------------------------------------------------
        # 8. EXIT COMMANDS
        # -------------------------------------------------------------
        elif any(w in cmd for w in ["exit", "quit", "goodbye", "bye", "shutdown"]):
            farewell = "Goodbye! Jarvius system standing by."
            console.print(f"[bold yellow][*] {farewell}[/bold yellow]")
            self.voice.respond(farewell, is_voice_input=is_voice_input)
            self.running = False
            return

        # -------------------------------------------------------------
        # UNRECOGNIZED COMMAND FALLBACK -> Attempt Universal Content Analysis
        # -------------------------------------------------------------
        else:
            console.print(f"[dim yellow]Analyzing '{query}' as a general knowledge query...[/dim yellow]")
            res = self.content_analyzer.analyze_topic(query)
            if res["status"] == "success":
                console.print(Panel(
                    f"[bold white]Subject:[/bold white] {res['title']}\n"
                    f"[bold yellow]Analysis Summary:[/bold yellow]\n{res['summary']}",
                    title=f"[+] Analysis: {res['title']}",
                    border_style="blue"
                ))
                self.voice.respond(res["spoken_summary"], is_voice_input=is_voice_input)
            else:
                fallback_msg = f"I processed '{query}'. You can ask me to analyze system, analyze news, analyze articles, check location, or check time."
                console.print(f"[yellow][?] {fallback_msg}[/yellow]")
                self.voice.respond(fallback_msg, is_voice_input=is_voice_input)

    def run(self):
        """Main loop with Voice First preference."""
        self.display_banner()
        
        has_mic = self.voice.check_microphone()
        if has_mic:
            console.print("[bold green][🎤] Microphone detected! Voice mode active as primary preference.[/bold green]")
            console.print("[dim]Press Ctrl+C at any time to exit.[/dim]\n")
            self.voice.speak("Jarvius system online. Voice mode activated.")
        else:
            console.print("[bold yellow][!] No active microphone detected. Text mode will be used.[/bold yellow]\n")

        while self.running:
            try:
                console.print("\n" + "-" * 60)
                console.print("[bold cyan]Choose Input Mode:[/bold cyan]")
                console.print("  [bold green][V][/bold green] Voice Command (Speak via Mic)  [dim][Primary Preference][/dim]")
                console.print("  [bold blue][T][/bold blue] Text Command (Type via Keyboard)  [dim][Silent Output][/dim]")
                console.print("  [bold red][Q][/bold red] Quit Jarvius")

                choice = Prompt.ask("Select mode", choices=["v", "t", "q", ""], default="v" if has_mic else "t")

                if choice.lower() == "q":
                    self.process_command("exit", is_voice_input=False)
                    break

                elif choice.lower() == "v":
                    if not has_mic:
                        console.print("[bold red]Microphone is not available on this system. Switching to text mode.[/bold red]")
                        choice = "t"
                    else:
                        text, err = self.voice.listen_from_mic(timeout=6, phrase_time_limit=10)
                        if text:
                            self.process_command(text, is_voice_input=True)
                        else:
                            console.print(f"[yellow][!] {err}[/yellow]")
                            retry = Prompt.ask("Would you like to try typing a text command instead? (y/n)", choices=["y", "n"], default="y")
                            if retry.lower() == "y":
                                typed_cmd = Prompt.ask("[bold blue]Type command[/bold blue]")
                                if typed_cmd.strip():
                                    self.process_command(typed_cmd, is_voice_input=False)

                if choice.lower() == "t":
                    typed_cmd = Prompt.ask("[bold blue]Type command[/bold blue]")
                    if typed_cmd.strip():
                        self.process_command(typed_cmd, is_voice_input=False)

            except KeyboardInterrupt:
                console.print("\n[bold yellow]Jarvius session terminated by user.[/bold yellow]")
                break
            except Exception as e:
                console.print(f"[bold red]Unexpected error in main loop: {e}[/bold red]")

if __name__ == "__main__":
    assistant = JarviusAssistant()
    assistant.run()
