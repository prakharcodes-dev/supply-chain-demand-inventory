"""Native Jarvius desktop dashboard backed by the existing assistant engines."""
import json
import math
import os
import queue
import threading
import tkinter as tk
from datetime import datetime
from tkinter import messagebox, ttk

import psutil

from config.settings import Settings
from jarvius import JarviusAssistant
from voice.microphone import MicrophoneManager


BG = "#080d16"
PANEL = "#101927"
PANEL_2 = "#131f30"
LINE = "#243247"
TEXT = "#edf5ff"
MUTED = "#8b9bb2"
CYAN = "#59ddf5"
BLUE = "#5887ff"
VIOLET = "#a37bff"
GREEN = "#54d6a0"
RED = "#ff7186"


class JarviusDesktop:
    def __init__(self, root):
        self.root = root
        self.root.title("JARVIUS | Personal AI Assistant")
        self.root.geometry("1440x900")
        self.root.minsize(1000, 680)
        self.root.configure(bg=BG)
        self.assistant = JarviusAssistant()
        conversations = self.assistant.db.get_conversations(limit=1)
        self.active_conversation_id = self.assistant.db.start_conversation(conversations[0]["id"] if conversations else None)
        self.events = queue.Queue()
        self.assistant.response_callback = self._assistant_response_ready
        self.assistant.call_request_callback = self._call_request_ready
        self.assistant.call_status_callback = self._call_status_ready
        self.voice_on = False
        self.busy = False
        self.current_page = "Home"
        self.messages = []
        self.history_query = ""
        self.started_at = datetime.now()
        self._configure_style()
        self._make_title_icon()
        self._build_shell()
        self._render_page("Home")
        self.assistant.voice_assistant.state_manager.add_callback(self._voice_state_changed)
        self.assistant.voice_assistant.command_callback = self._voice_command
        if Settings.VOICE_ENABLED:
            self._start_voice()
        self.assistant.ollama.start_background_check()
        self._poll_events()
        self._refresh_metrics()
        self._animate_orb()
        self.root.protocol("WM_DELETE_WINDOW", self._close)

    def _configure_style(self):
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("Jarvius.TCombobox", fieldbackground=PANEL_2, background=PANEL_2,
                        foreground=TEXT, arrowcolor=CYAN, bordercolor=LINE, lightcolor=LINE,
                        darkcolor=LINE, padding=8)
        style.map("Jarvius.TCombobox", fieldbackground=[("readonly", PANEL_2)],
                  foreground=[("readonly", TEXT)])
        style.configure("Jarvius.TEntry", fieldbackground="#0c1420", foreground=TEXT,
                        insertcolor=CYAN, bordercolor=LINE, lightcolor=LINE, darkcolor=LINE, padding=9)

    def _build_shell(self):
        self.shell = tk.Frame(self.root, bg=BG)
        self.shell.pack(fill="both", expand=True)
        self.sidebar = tk.Frame(self.shell, bg="#0b121d", width=226,
                                highlightthickness=1, highlightbackground="#182536")
        self.sidebar.pack(side="left", fill="y")
        self.sidebar.pack_propagate(False)
        brand = tk.Frame(self.sidebar, bg="#0b121d")
        brand.pack(fill="x", padx=18, pady=(21, 30))
        self._brand_mark(brand, 38, "#0b121d").pack(side="left")
        name = tk.Frame(brand, bg="#0b121d")
        name.pack(side="left", padx=9)
        tk.Label(name, text="JARVIUS", font=("Segoe UI", 14, "bold"), fg=TEXT, bg="#0b121d").pack(anchor="w")
        tk.Label(name, text="Your AI Assistant", font=("Segoe UI", 8), fg=MUTED, bg="#0b121d").pack(anchor="w", pady=(2, 0))
        tk.Label(self.sidebar, text="WORKSPACE", font=("Segoe UI", 8, "bold"), fg="#5c6d83", bg="#0b121d").pack(anchor="w", padx=24, pady=(0, 10))
        self.nav_buttons = {}
        for label, glyph in [("Home", "⌂"), ("Chat", "▤"), ("Voice Assistant", "◉"), ("System Monitor", "▦"), ("Tools", "◇"), ("History", "◷")]:
            self._nav_button(label, glyph)
        tk.Label(self.sidebar, text="PREFERENCES", font=("Segoe UI", 8, "bold"), fg="#5c6d83", bg="#0b121d").pack(anchor="w", padx=24, pady=(27, 10))
        self._nav_button("Settings", "⚙")
        self.sidebar_bottom = tk.Frame(self.sidebar, bg="#0b121d")
        self.sidebar_bottom.pack(side="bottom", fill="x", padx=16, pady=17)
        self.connection_label = tk.Label(self.sidebar_bottom, text="●  VOICE STARTING", font=("Segoe UI", 8, "bold"), fg=MUTED, bg="#101a28", padx=10, pady=12, anchor="w")
        self.connection_label.pack(fill="x")

        self.main = tk.Frame(self.shell, bg=BG)
        self.main.pack(side="left", fill="both", expand=True)
        self.topbar = tk.Frame(self.main, bg=BG, height=76)
        self.topbar.pack(fill="x", padx=28, pady=(15, 0))
        self.page_title = tk.Label(self.topbar, text="Home", font=("Segoe UI", 18, "bold"), fg=TEXT, bg=BG)
        self.page_title.pack(side="left", anchor="center")
        self.search_var = tk.StringVar()
        self.search_entry = ttk.Entry(self.topbar, textvariable=self.search_var, style="Jarvius.TEntry", width=31)
        self.search_entry.pack(side="left", padx=(26, 8), ipady=1)
        self.search_entry.insert(0, "Search conversations…")
        self.search_entry.configure(foreground=MUTED)
        self.search_entry.bind("<FocusIn>", self._search_focus)
        self.search_entry.bind("<Return>", self._search_history)
        self.search_entry.bind("<Control-k>", self._focus_search)
        self.root.bind_all("<Control-k>", self._focus_search)
        self.ollama_status = tk.Label(self.topbar, text="●  OLLAMA · CHECKING", font=("Segoe UI", 8, "bold"), fg=MUTED, bg=BG)
        self.ollama_status.pack(side="right", padx=(12, 6))
        self.ollama_status.configure(cursor="hand2")
        self.ollama_status.bind("<Button-1>", self._show_ollama_status)
        self.model_status = tk.Label(self.topbar, text=Settings.OLLAMA_MODEL, font=("Segoe UI", 8), fg=MUTED, bg=BG)
        self.model_status.pack(side="right", padx=5)
        tk.Button(self.topbar, text="⚙", command=lambda: self._render_page("Settings"), bg=PANEL_2,
                  fg=TEXT, activebackground=LINE, activeforeground=CYAN, relief="flat", bd=0,
                  font=("Segoe UI Symbol", 12), padx=11, pady=7, cursor="hand2").pack(side="right", padx=(5, 0))
        self.content = tk.Frame(self.main, bg=BG)
        self.content.pack(fill="both", expand=True, padx=30, pady=(6, 25))

    def _brand_mark(self, parent, size=38, bg=PANEL):
        canvas = tk.Canvas(parent, width=size, height=size, bg=bg, highlightthickness=0)
        self._draw_brand(canvas, size, size)
        return canvas

    @staticmethod
    def _draw_brand(canvas, width, height):
        cx, cy = width / 2, height / 2
        scale = min(width, height) / 44
        for radius, color, stroke in ((19, "#183653", 1.2), (14, "#327ba0", 1.1), (9, CYAN, 1.3)):
            r = radius * scale
            canvas.create_oval(cx-r, cy-r, cx+r, cy+r, outline=color, width=stroke)
        r = 5.7 * scale
        canvas.create_polygon(cx, cy-r, cx+r, cy, cx, cy+r, cx-r, cy,
                              fill="#153a5d", outline=CYAN, width=1.2)
        canvas.create_oval(cx-2*scale, cy-2*scale, cx+2*scale, cy+2*scale, fill="#b9f8ff", outline="")

    def _make_title_icon(self):
        icon = tk.PhotoImage(width=32, height=32)
        for y in range(32):
            row = []
            for x in range(32):
                radius = math.hypot(x-15.5, y-15.5)
                if radius < 3.0:
                    color = "#b9f8ff"
                elif radius < 6.0:
                    color = "#59ddf5"
                elif radius < 10.0:
                    color = "#153a5d"
                elif 11.0 < radius < 12.2:
                    color = "#327ba0"
                elif 14.0 < radius < 15.4:
                    color = "#183653"
                else:
                    color = BG
                row.append(color)
            icon.put("{" + " ".join(row) + "}", to=(0, y))
        self.brand_icon = icon
        self.root.iconphoto(True, icon)

    def _nav_button(self, label, glyph):
        button = tk.Button(self.sidebar, text=f"  {glyph}     {label}", font=("Segoe UI", 10),
                           anchor="w", relief="flat", bd=0, padx=18, pady=12,
                           bg="#0b121d", fg="#a8b7ca", activebackground="#142338",
                           activeforeground=TEXT, cursor="hand2", command=lambda p=label: self._render_page(p))
        button.pack(fill="x", padx=12, pady=2)
        self.nav_buttons[label] = button

    def _card(self, parent, padx=18, pady=16):
        frame = tk.Frame(parent, bg=PANEL, highlightthickness=1, highlightbackground=LINE)
        frame._padx, frame._pady = padx, pady
        return frame

    def _heading(self, parent, title, subtitle=None):
        tk.Label(parent, text=title, font=("Segoe UI", 11, "bold"), fg=TEXT, bg=PANEL).pack(anchor="w")
        if subtitle:
            tk.Label(parent, text=subtitle, font=("Segoe UI", 8), fg=MUTED, bg=PANEL).pack(anchor="w", pady=(4, 0))

    def _render_page(self, page):
        self.current_page = page
        self.page_title.configure(text=page)
        for name, button in self.nav_buttons.items():
            button.configure(bg="#142338" if name == page else "#0b121d",
                             fg=CYAN if name == page else "#a8b7ca")
        for child in self.content.winfo_children():
            child.destroy()
        try:
            if page == "Home":
                self._dashboard()
            elif page == "Chat":
                self._chat_page()
            elif page == "Voice Assistant":
                self._voice_page()
            elif page == "History":
                self._history_page()
            elif page == "Tools":
                self._skills_page()
            elif page == "System Monitor":
                self._monitor_page()
            else:
                self._settings_page()
        except Exception as exc:
            print(f"[GUI] Could not render {page}: {exc}")
            self._render_error(page)

    def _render_error(self, page):
        for child in self.content.winfo_children():
            child.destroy()
        card = self._card(self.content, 22, 20)
        card.pack(fill="both", expand=True)
        tk.Label(card, text=f"{page} could not be opened", bg=PANEL, fg=TEXT,
                 font=("Segoe UI", 14, "bold")).pack(anchor="w")
        tk.Label(card, text="Jarvius hit a rendering problem. Try opening this screen again.",
                 bg=PANEL, fg=MUTED, font=("Segoe UI", 10), wraplength=620,
                 justify="left").pack(anchor="w", pady=(8, 16))
        tk.Button(card, text="Retry", command=lambda: self._render_page(page),
                  bg="#14536a", fg="white", activebackground="#1c718b",
                  activeforeground="white", relief="flat", padx=16, pady=8,
                  font=("Segoe UI", 9, "bold"), cursor="hand2").pack(anchor="w")

    def _dashboard(self):
        self.content.grid_columnconfigure(0, weight=7, uniform="col")
        self.content.grid_columnconfigure(1, weight=4, uniform="col")
        self.content.grid_rowconfigure(0, weight=1)
        left = tk.Frame(self.content, bg=BG)
        right = tk.Frame(self.content, bg=BG)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 10))
        right.grid(row=0, column=1, sticky="nsew", padx=(10, 0))
        hero = self._card(left, 18, 15)
        hero.pack(fill="x")
        hero.configure(height=225)
        hero.pack_propagate(False)
        hero_body = tk.Frame(hero, bg=PANEL)
        hero_body.pack(fill="both", expand=True)
        self.orb = tk.Canvas(hero_body, width=122, height=122, bg=PANEL, highlightthickness=0)
        self.orb.pack(side="left", padx=(8, 17), pady=10)
        self._draw_orb(0)
        welcome = tk.Frame(hero_body, bg=PANEL)
        welcome.pack(side="left", fill="both", expand=True, pady=16)
        tk.Label(welcome, text="YOUR LOCAL AI ASSISTANT", font=("Segoe UI", 8, "bold"), fg=CYAN, bg=PANEL).pack(anchor="w")
        tk.Label(welcome, text="Hello, I'm Jarvius", font=("Segoe UI", 21, "bold"), fg=TEXT, bg=PANEL).pack(anchor="w", pady=(7, 2))
        tk.Label(welcome, text="Your intelligent AI assistant, ready to help.", font=("Segoe UI", 10), fg="#c2d0e1", bg=PANEL).pack(anchor="w")
        tk.Label(welcome, text="Ask questions, generate code, solve problems, or simply think out loud.",
                 font=("Segoe UI", 9), fg=MUTED, bg=PANEL, wraplength=440, justify="left").pack(anchor="w", pady=(7, 12))
        tk.Button(welcome, text="Start a conversation  →", command=lambda: self._render_page("Chat"),
                  bg="#14536a", fg="white", activebackground="#1c718b", activeforeground="white",
                  relief="flat", padx=15, pady=8, font=("Segoe UI", 9, "bold"), cursor="hand2").pack(anchor="w")

        capabilities = self._card(left, 15, 12)
        capabilities.pack(fill="x", pady=(11, 0))
        self._heading(capabilities, "Explore Jarvius", "Choose a starting point for your next conversation")
        cards = tk.Frame(capabilities, bg=PANEL)
        cards.pack(fill="x", pady=(9, 0))
        cards.grid_columnconfigure((0, 1), weight=1, uniform="cap")
        capability_items = [
            ("General Knowledge", "Explore a topic or ask why", "Explain a surprising fact about deep ocean life."),
            ("Write & Debug Code", "Plan, write, or fix code", "Help me debug a Python function."),
            ("Solve Problems", "Work through a problem", "Help me reason through a problem step by step."),
            ("Have a Conversation", "Continue a thoughtful chat", "Let's talk about an idea I have."),
        ]
        for index, (title, detail, prompt) in enumerate(capability_items):
            card = tk.Button(cards, text=f"✦  {title}\n     {detail}", anchor="w", justify="left",
                             command=lambda value=prompt: self._open_chat_with_prompt(value),
                             bg=PANEL_2, fg=TEXT, activebackground="#1a3046", activeforeground=CYAN,
                             relief="flat", bd=0, padx=12, pady=10, font=("Segoe UI", 9), cursor="hand2")
            card.grid(row=index // 2, column=index % 2, sticky="ew", padx=(0, 7) if index % 2 == 0 else (7, 0), pady=4)

        activity = self._card(left, 15, 12)
        activity.pack(fill="both", expand=True, pady=(11, 0))
        activity_head = tk.Frame(activity, bg=PANEL)
        activity_head.pack(fill="x")
        self._heading(activity_head, "Recent activity", "Your latest saved Jarvius interactions")
        tk.Button(activity_head, text="View all  →", command=lambda: self._render_page("History"),
                  bg=PANEL, fg=CYAN, activebackground=PANEL, activeforeground=TEXT,
                  relief="flat", font=("Segoe UI", 8, "bold"), cursor="hand2").pack(side="right")
        self.activity_list = tk.Frame(activity, bg=PANEL)
        self.activity_list.pack(fill="both", expand=True, pady=(8, 0))
        self._render_activity_preview()

        status = self._card(right)
        status.pack(fill="x")
        self._heading(status, "System status", "Live information from this device")
        self.status_rows = {}
        for key, label in [("ollama", "Ollama service"), ("model", "Active model"), ("voice", "Voice listener"),
                           ("wake", "Wake word"), ("mic", "Microphone"), ("stt", "Speech recognition"),
                           ("tts", "Speech output"), ("gpu", "GPU compute"), ("cpu", "CPU load"), ("memory", "Memory")]:
            row = tk.Frame(status, bg=PANEL)
            row.pack(fill="x", pady=(12, 0))
            tk.Label(row, text=label, font=("Segoe UI", 9), fg=MUTED, bg=PANEL).pack(side="left")
            value = tk.Label(row, text="Unavailable", font=("Segoe UI", 9, "bold"), fg=TEXT, bg=PANEL)
            value.pack(side="right")
            self.status_rows[key] = value

        quick = self._card(right, 15, 12)
        quick.pack(fill="x", pady=(11, 0))
        self._heading(quick, "Quick actions", "Open a useful Jarvius feature")
        actions = [("Check system health", lambda: self._quick_action("analyze system")),
                   ("View logs", self._show_logs), ("Open settings", lambda: self._render_page("Settings")),
                   ("Recent activity", lambda: self._render_page("History"))]
        for title, action in actions:
            tk.Button(quick, text=f"  ◇   {title}     ›", anchor="w", command=action,
                      bg=PANEL_2, fg="#cfdbeb", activebackground="#1a2b41", activeforeground=CYAN,
                      relief="flat", font=("Segoe UI", 9), padx=11, pady=8, cursor="hand2").pack(fill="x", pady=(7, 0))

        history = self._card(right, 15, 12)
        history.pack(fill="both", expand=True, pady=(11, 0))
        history_head = tk.Frame(history, bg=PANEL)
        history_head.pack(fill="x")
        count = len(self.assistant.db.get_conversations(limit=10000))
        self._heading(history_head, "Chat history", f"{count} saved conversation{'s' if count != 1 else ''}")
        tk.Button(history_head, text="View all", command=lambda: self._render_page("History"),
                  bg=PANEL, fg=CYAN, activebackground=PANEL, activeforeground=TEXT,
                  relief="flat", font=("Segoe UI", 8, "bold"), cursor="hand2").pack(side="right")
        self.home_history_list = tk.Frame(history, bg=PANEL)
        self.home_history_list.pack(fill="both", expand=True, pady=(6, 0))
        self._render_home_history()

    def _greeting(self):
        hour = datetime.now().hour
        return "GOOD MORNING" if hour < 12 else "GOOD AFTERNOON" if hour < 18 else "GOOD EVENING"

    def _search_focus(self, _event=None):
        if self.search_entry.get() == "Search conversations…":
            self.search_entry.delete(0, "end")
            self.search_entry.configure(foreground=TEXT)

    def _focus_search(self, _event=None):
        self.search_entry.focus_set()
        self.search_entry.select_range(0, "end")
        return "break"

    def _search_history(self, _event=None):
        query = self.search_entry.get().strip()
        self.history_query = "" if query == "Search conversations…" else query
        self._render_page("History")
        return "break"

    def _open_chat_with_prompt(self, prompt):
        self.active_conversation_id = self.assistant.db.start_conversation()
        self._render_page("Chat")
        self.command_entry.delete("1.0", "end")
        self.command_entry.insert("1.0", prompt)
        self.command_entry.focus_set()

    def _new_conversation(self):
        if self.busy:
            return
        self.active_conversation_id = self.assistant.db.start_conversation()
        self.messages.clear()
        self._render_page("Chat")
        self.command_entry.focus_set()

    def _open_conversation(self, conversation_id):
        conversation = self.assistant.db.get_conversation(conversation_id)
        if not conversation:
            messagebox.showerror("Conversation unavailable", "This saved conversation could not be loaded.")
            return
        self.active_conversation_id = self.assistant.db.start_conversation(conversation["id"])
        self.messages.clear()
        self._render_page("Chat")

    def _send_command(self, _event=None):
        if self.busy or not hasattr(self, "command_entry") or not self.command_entry.winfo_exists():
            return "break"
        query = self.command_entry.get("1.0", "end-1c").strip()
        if not query:
            return "break"
        self.command_entry.delete("1.0", "end")
        self._append_message("You", query, datetime.now().strftime("%H:%M"))
        self._set_busy(True)
        threading.Thread(target=self._run_command, args=(query, self.active_conversation_id), daemon=True).start()
        return "break"

    def _quick_action(self, command):
        if self.busy:
            return
        self._render_page("Chat")
        self.command_entry.delete("1.0", "end")
        self.command_entry.insert("1.0", command)
        self._send_command()

    def _show_logs(self):
        messagebox.showinfo("Jarvius logs", "Runtime logs are available in the PowerShell window used to start Jarvius. No separate log file is configured.")

    def _run_command(self, query, conversation_id=None):
        try:
            answer = self.assistant.process_command(query, is_voice_input=False, speak_output=False,
                                                    conversation_id=conversation_id)
            if not callable(getattr(self.assistant, "response_callback", None)):
                self.events.put(("message", "Jarvius", str(answer), datetime.now().strftime("%H:%M")))
                self.events.put(("history_refresh",))
        except Exception as exc:
            self.events.put(("error", str(exc)))
        finally:
            self.events.put(("busy", False))

    def _assistant_response_ready(self, query, response):
        if response:
            self.events.put(("message", "Jarvius", str(response), datetime.now().strftime("%H:%M")))
        self.events.put(("history_refresh",))

    def _call_request_ready(self, request):
        # The dialog is created only by _poll_events on Tk's main thread.
        self.events.put(("call_confirmation", request.request_id,
                         request.contact.name, request.contact.number))

    def _call_status_ready(self, state, message):
        self.events.put(("call_status", state, message))

    def _show_call_confirmation(self, request_id, contact_name, number):
        dialog = tk.Toplevel(self.root)
        dialog.title("Confirm Phone Link handoff")
        dialog.configure(bg=PANEL)
        dialog.transient(self.root)
        dialog.grab_set()
        dialog.resizable(False, False)
        tk.Label(dialog, text="Confirm call handoff", font=("Segoe UI", 14, "bold"),
                 fg=TEXT, bg=PANEL).pack(anchor="w", padx=22, pady=(20, 10))
        tk.Label(dialog, text=f"Jarvius resolved: {contact_name}\nNumber: {number}\n\nConfirm opens Phone Link. You must select Calls and press Dial there.",
                 font=("Segoe UI", 10), fg=TEXT, bg=PANEL, justify="left", wraplength=430).pack(anchor="w", padx=22, pady=(0, 18))
        actions = tk.Frame(dialog, bg=PANEL)
        actions.pack(fill="x", padx=22, pady=(0, 20))

        def cancel():
            self.assistant.cancel_call(request_id)
            self.events.put(("call_status", "cancelled", "Call cancelled. Phone Link was not opened."))
            dialog.destroy()

        def confirm():
            dialog.destroy()
            self.events.put(("call_status", "opening_phone_link", "Opening Phone Link…"))
            threading.Thread(target=self._confirm_call_worker, args=(request_id,), daemon=True).start()

        tk.Button(actions, text="Cancel", command=cancel, bg="#243247", fg=TEXT,
                  activebackground="#32465f", activeforeground=TEXT, relief="flat", padx=18, pady=9).pack(side="right")
        tk.Button(actions, text="Confirm and open Phone Link", command=confirm, bg=CYAN, fg="#06111b",
                  activebackground="#8aeafd", relief="flat", padx=18, pady=9).pack(side="right", padx=(0, 9))
        dialog.protocol("WM_DELETE_WINDOW", cancel)
        dialog.update_idletasks()
        dialog.geometry(f"+{self.root.winfo_rootx() + 180}+{self.root.winfo_rooty() + 150}")

    def _confirm_call_worker(self, request_id):
        state, message = self.assistant.confirm_call(request_id)
        self.events.put(("call_status", state, message))

    def _voice_command(self, query):
        conversation_id = self.assistant.db.active_conversation_id
        self.events.put(("message", "You", str(query), datetime.now().strftime("%H:%M")))
        try:
            answer = self.assistant.process_command_quiet(query, conversation_id=conversation_id)
            is_status = answer in {
                "One moment while I prepare an answer.",
                "I'm still working on your previous question. Please try again in a moment.",
            }
            if answer and (is_status or not callable(getattr(self.assistant, "response_callback", None))):
                self.events.put(("message", "Jarvius", str(answer), datetime.now().strftime("%H:%M")))
            if not callable(getattr(self.assistant, "response_callback", None)):
                self.events.put(("history_refresh",))
            return answer
        except Exception as exc:
            self.events.put(("error", str(exc)))
            return "I couldn't complete that request."

    def _append_message(self, who, text, timestamp):
        if self.current_page != "Chat" or not hasattr(self, "chat") or not self.chat.winfo_exists():
            return
        self.messages.append((who, text, timestamp))
        self.chat.configure(state="normal")
        if who == "Jarvius":
            self._insert_assistant_response(text, timestamp)
        else:
            self.chat.insert("end", f"{who}  ·  {timestamp}\n", "user")
            self._insert_formatted_message(text)
            self.chat.insert("end", "\n")
        self.chat.configure(state="disabled")
        self.chat.see("end")

    def _insert_assistant_response(self, text, timestamp):
        response = text if isinstance(text, str) else str(text or "")
        self.chat.insert("end", f"Jarvius  ·  {timestamp}\n", "assistant")
        self._insert_formatted_message(response)
        self.chat.insert("end", "\n")
        button = tk.Button(
            self.chat, text="Copy", takefocus=True,
            bg="#142338", fg=CYAN, activebackground="#1b304b", activeforeground=TEXT,
            relief="flat", padx=9, pady=3, font=("Segoe UI", 8), cursor="hand2",
        )
        # Keep both the response and its button local to this rendered message.
        button.configure(command=lambda content=response, control=button: self._copy_response(content, control))
        self.response_copy_buttons.append(button)
        self.chat.window_create("end", window=button, align="baseline")
        self.chat.insert("end", "\n\n")

    def _copy_response(self, response, button):
        try:
            self.root.clipboard_clear()
            self.root.clipboard_append(response)
            self.root.update_idletasks()
        except (tk.TclError, OSError):
            self._set_copy_button_text(button, "Copy failed")
            return
        self._set_copy_button_text(button, "Copied!")
        try:
            button.after(1600, lambda: self._set_copy_button_text(button, "Copy"))
        except tk.TclError:
            pass

    @staticmethod
    def _set_copy_button_text(button, label):
        try:
            if button.winfo_exists():
                button.configure(text=label)
        except tk.TclError:
            pass

    def _insert_formatted_message(self, text):
        pieces = __import__("re").split(r"```([^\n`]*)\n([\s\S]*?)```", str(text))
        index = 0
        while index < len(pieces):
            self.chat.insert("end", pieces[index], "body")
            if index + 2 < len(pieces):
                language = pieces[index + 1].strip()
                code = pieces[index + 2].rstrip("\n")
                if language:
                    self.chat.insert("end", f"\n{language}\n", "code_label")
                self.chat.insert("end", code + "\n", "code")
                index += 3
            else:
                index += 1

    def _render_conversation_messages(self):
        if not hasattr(self, "chat") or not self.chat.winfo_exists():
            return
        conversation = self.assistant.db.get_conversation(self.active_conversation_id)
        self.chat.configure(state="normal")
        self.chat.delete("1.0", "end")
        self.messages.clear()
        self.response_copy_buttons = []
        if conversation:
            for record in conversation["messages"]:
                stamp = record.get("timestamp", "")[-8:-3] or ""
                self.messages.append(("You", record.get("query", ""), stamp))
                self.chat.insert("end", f"You  ·  {stamp}\n", "user")
                self._insert_formatted_message(record.get("query", ""))
                self.chat.insert("end", "\n")
                response = record.get("response", "")
                self.messages.append(("Jarvius", response, stamp))
                self._insert_assistant_response(response, stamp)
        else:
            self.chat.insert("end", "This is a new conversation. What would you like to explore?\n", "muted")
        self.chat.configure(state="disabled")
        self.chat.see("end")

    def _chat_page(self):
        self.content.grid_columnconfigure(0, weight=1, uniform="")
        self.content.grid_columnconfigure(1, weight=0, minsize=0, uniform="")
        self.content.grid_rowconfigure(0, weight=1)
        card = self._card(self.content, 18, 14)
        card.grid(row=0, column=0, sticky="nsew")
        header = tk.Frame(card, bg=PANEL)
        header.pack(fill="x")
        title = tk.Frame(header, bg=PANEL)
        title.pack(side="left", fill="x", expand=True)
        self._heading(title, "Conversation", "Your messages are routed through Jarvius's existing assistant pipeline")
        tk.Button(header, text="＋  New conversation", command=self._new_conversation, bg="#142338", fg=CYAN,
                  activebackground="#1b304b", activeforeground=TEXT, relief="flat", padx=12, pady=7,
                  font=("Segoe UI", 9, "bold"), cursor="hand2").pack(side="right")
        composer = tk.Frame(card, bg=PANEL_2, padx=9, pady=8, highlightthickness=1, highlightbackground=LINE)
        composer.pack(side="bottom", fill="x")
        self.command_entry = tk.Text(composer, height=3, bg=PANEL_2, fg=TEXT, insertbackground=CYAN,
                                     relief="flat", wrap="word", font=("Segoe UI", 10), undo=True)
        self.command_entry.pack(side="left", fill="both", expand=True, padx=(4, 10))
        self.command_entry.insert("1.0", "Ask Jarvius anything…")
        self.command_entry.configure(fg=MUTED)
        self.command_entry.bind("<FocusIn>", self._composer_focus)
        self.command_entry.bind("<Return>", self._send_command)
        self.command_entry.bind("<Shift-Return>", self._composer_newline)
        self.voice_btn = tk.Button(composer, text="◉", command=self._toggle_voice, bg=PANEL_2, fg=CYAN,
                                   activebackground="#1b304b", activeforeground=TEXT, relief="flat",
                                   font=("Segoe UI Symbol", 14), padx=11, pady=7, cursor="hand2")
        self.voice_btn.pack(side="right", padx=(0, 6))
        self.send_btn = tk.Button(composer, text="Send  ➤", command=self._send_command,
                                  bg="#17637a", fg="white", relief="flat", padx=15, pady=10,
                                  font=("Segoe UI", 9, "bold"), cursor="hand2")
        self.send_btn.pack(side="right")
        chat_frame = tk.Frame(card, bg="#0c1420")
        chat_frame.pack(fill="both", expand=True, pady=(13, 11))
        scroll = ttk.Scrollbar(chat_frame, orient="vertical")
        self.chat = tk.Text(chat_frame, height=14, bg="#0c1420", fg=TEXT, insertbackground=CYAN, relief="flat",
                            wrap="word", font=("Segoe UI", 10), padx=17, pady=14,
                            state="disabled", spacing1=3, spacing3=9, yscrollcommand=scroll.set)
        scroll.configure(command=self.chat.yview)
        scroll.pack(side="right", fill="y")
        self.chat.pack(side="left", fill="both", expand=True)
        self.chat.tag_configure("user", foreground=CYAN, font=("Segoe UI", 9, "bold"))
        self.chat.tag_configure("assistant", foreground=VIOLET, font=("Segoe UI", 9, "bold"))
        self.chat.tag_configure("body", foreground=TEXT, lmargin1=7, lmargin2=7)
        self.chat.tag_configure("muted", foreground=MUTED, font=("Segoe UI", 10))
        self.chat.tag_configure("code", foreground="#c9e7ff", background="#111c2b", font=("Cascadia Code", 9),
                                lmargin1=12, lmargin2=12, rmargin=12, spacing1=6, spacing3=6)
        self.chat.tag_configure("code_label", foreground=CYAN, font=("Segoe UI", 8, "bold"))
        self.response_copy_buttons = []
        self._render_conversation_messages()

    def _composer_focus(self, _event=None):
        if self.command_entry.get("1.0", "end-1c") == "Ask Jarvius anything…":
            self.command_entry.delete("1.0", "end")
            self.command_entry.configure(fg=TEXT)

    def _composer_newline(self, _event=None):
        self.command_entry.insert("insert", "\n")
        return "break"

    def _render_activity_preview(self):
        for child in self.activity_list.winfo_children():
            child.destroy()
        records = self.assistant.db.get_recent_history(4)
        if not records:
            tk.Label(self.activity_list, text="Your recent requests and responses will appear here.",
                     bg=PANEL, fg=MUTED, font=("Segoe UI", 9)).pack(anchor="w", pady=12)
        for record in reversed(records):
            query = str(record.get("query", ""))
            response = " ".join(str(record.get("response", "")).split())
            button = tk.Button(self.activity_list,
                               text=f"{record.get('timestamp', '')}   ·   {query[:90]}\n{response[:120]}",
                               command=lambda r=record: self._open_record_conversation(r),
                               bg=PANEL_2, fg=TEXT, activebackground="#1a3046", activeforeground=CYAN,
                               relief="flat", bd=0, anchor="w", justify="left", wraplength=650,
                               padx=11, pady=8, font=("Segoe UI", 8), cursor="hand2")
            button.pack(fill="x", pady=3)

    def _render_home_history(self):
        for child in self.home_history_list.winfo_children():
            child.destroy()
        conversations = self.assistant.db.get_conversations(limit=3)
        if not conversations:
            tk.Label(self.home_history_list, text="No saved conversations yet.", bg=PANEL, fg=MUTED,
                     font=("Segoe UI", 9)).pack(anchor="w", pady=8)
        for conversation in conversations:
            tk.Button(self.home_history_list, text=f"◷  {conversation['title']}\n     {conversation['last_activity']}",
                      command=lambda cid=conversation["id"]: self._open_conversation(cid),
                      anchor="w", justify="left", bg=PANEL_2, fg=TEXT,
                      activebackground="#1a3046", activeforeground=CYAN, relief="flat", bd=0,
                      padx=10, pady=8, font=("Segoe UI", 8), cursor="hand2").pack(fill="x", pady=3)

    def _open_record_conversation(self, record):
        record_id = record.get("id")
        for conversation in self.assistant.db.get_conversations(limit=10000):
            if any(message.get("id") == record_id for message in conversation["messages"]):
                self._open_conversation(conversation["id"])
                return

    def _clear_conversation(self):
        if not messagebox.askyesno("Clear conversation", "Clear the saved conversation history? Jarvius will create an undo backup."):
            return
        if self.assistant.db.clear_history():
            self.messages.clear()
            self.active_conversation_id = self.assistant.db.start_conversation()
            self._render_page("History")
        else:
            messagebox.showerror("Could not clear history", "The saved conversation history could not be cleared.")

    def _set_busy(self, busy):
        self.busy = busy
        if hasattr(self, "send_btn") and self.send_btn.winfo_exists():
            self.send_btn.configure(state="disabled" if busy else "normal", text="Working…" if busy else "Send  ➤")
        if hasattr(self, "state_text") and self.state_text.winfo_exists():
            self.state_text.configure(text="PROCESSING REQUEST" if busy else self._state_label(), fg=VIOLET if busy else CYAN)

    def _voice_state_changed(self, old_state, new_state):
        self.events.put(("voice_state", new_state.name))

    def _state_label(self):
        try:
            state = self.assistant.voice_assistant.state_manager.current_state.name
        except Exception:
            state = "Unavailable"
        return {"WAITING_FOR_WAKE": "WAITING FOR WAKE WORD", "LISTENING": "LISTENING",
                "PROCESSING": "PROCESSING AUDIO", "EXECUTING": "EXECUTING COMMAND",
                "SPEAKING": "SPEAKING", "CONVERSATION": "FOLLOW-UP WINDOW",
                "ERROR": "VOICE ERROR", "IDLE": "VOICE OFF"}.get(state, state)

    def _start_voice(self):
        try:
            self.assistant.voice_assistant.start_listening()
            self.voice_on = True
            if hasattr(self, "voice_btn") and self.voice_btn.winfo_exists():
                self.voice_btn.configure(text="■  Stop listening")
            self.connection_label.configure(text="●  VOICE ENGINE ACTIVE", fg=GREEN)
        except Exception as exc:
            self.voice_on = False
            self.connection_label.configure(text="●  VOICE ENGINE UNAVAILABLE", fg=RED)
            self.events.put(("error", str(exc)))

    def _toggle_voice(self):
        if self.voice_on:
            self.assistant.voice_assistant.stop_listening()
            self.voice_on = False
            if hasattr(self, "voice_btn") and self.voice_btn.winfo_exists():
                self.voice_btn.configure(text="◉  Start listening")
            self.connection_label.configure(text="●  VOICE ENGINE PAUSED", fg=MUTED)
        else:
            self._start_voice()
        self._refresh_metrics()

    def _poll_events(self):
        try:
            while True:
                item = self.events.get_nowait()
                if item[0] == "message":
                    self._append_message(*item[1:])
                elif item[0] == "busy":
                    self._set_busy(item[1])
                elif item[0] == "voice_state":
                    if hasattr(self, "state_text") and self.state_text.winfo_exists() and not self.busy:
                        state = item[1]
                        self.state_text.configure(text=self._state_label(), fg=RED if state == "ERROR" else CYAN)
                    self._collect_metrics()
                elif item[0] == "error":
                    self._append_message("Jarvius", f"I couldn't complete that request: {item[1]}", datetime.now().strftime("%H:%M"))
                elif item[0] == "history_refresh":
                    if self.current_page == "History":
                        self._history_page()
                    elif self.current_page == "Home":
                        self._render_page("Home")
                elif item[0] == "ollama_status":
                    self._set_ollama_status(item[1], item[2])
                elif item[0] == "metrics":
                    self._set_metric_values(item[1])
                elif item[0] == "call_confirmation":
                    self._show_call_confirmation(*item[1:])
                elif item[0] == "call_status":
                    state, message = item[1:]
                    self._append_message("Call status · " + state.replace("_", " ").title(),
                                         message, datetime.now().strftime("%H:%M"))
        except queue.Empty:
            pass
        self.root.after(100, self._poll_events)

    def _refresh_metrics(self):
        if getattr(self, "_metrics_scheduled", False):
            return
        self._metrics_scheduled = True
        threading.Thread(target=self._collect_metrics, daemon=True).start()
        self.root.after(10000, self._metrics_tick)

    def _metrics_tick(self):
        self._metrics_scheduled = False
        self._refresh_metrics()

    def _collect_metrics(self):
        try:
            va = self.assistant.voice_assistant
            stt_device, stt_compute = va.stt._determine_device_and_compute()
            ollama_state, _ollama_message = self.assistant.ollama.status
            voice_state = va.state_manager.current_state.name
            voice_value = "Paused" if not self.voice_on else "Error" if voice_state == "ERROR" else voice_state.replace("_", " ").title()
            devices = MicrophoneManager.list_devices()
            mic_index = getattr(va.vad, "device_index", None)
            mic_value = "No input device" if not devices else f"Input {mic_index}" if mic_index is not None else "Default input"
            model_value = {"ready": "Available", "model_missing": "Not installed", "unavailable": "Offline", "not_checked": "Checking"}.get(ollama_state, ollama_state.replace("_", " ").title())
            tts_value = f"Ready · {va.tts.engine_type}"
            gpu_value = "Available · CUDA" if stt_device == "cuda" else "Unavailable · CPU mode"
            stt_loaded = va.stt._cached_model is not None
            stt_status = f"Ready · {Settings.STT_MODEL}" if stt_loaded else f"Loading · {Settings.STT_MODEL}" if self.voice_on else f"Not loaded · {Settings.STT_MODEL}"
            values = {"ollama": model_value,
                      "voice": voice_value,
                      "wake": Settings.WAKE_WORD,
                      "mic": mic_value,
                      "stt": stt_status if devices else "Unavailable · no input device",
                      "tts": tts_value,
                      "gpu": gpu_value,
                      "model": f"{Settings.OLLAMA_MODEL} · {model_value}",
                      "cpu": f"{psutil.cpu_percent(interval=None):.0f}%",
                      "memory": f"{psutil.virtual_memory().percent:.0f}% used",
                      "uptime": self._uptime()}
            self.events.put(("ollama_status", ollama_state, Settings.OLLAMA_MODEL))
            self.events.put(("metrics", values))
        except Exception:
            self.events.put(("metrics", {k: "Unavailable" for k in ["ollama", "voice", "wake", "mic", "stt", "tts", "gpu", "model", "cpu", "memory", "uptime"]}))

    def _set_metric_values(self, values):
        for key, value in values.items():
            low = str(value).lower()
            color = GREEN if low.startswith(("active", "available", "ready", "online", "listening")) else RED if low.startswith(("unavailable", "offline", "error", "not installed")) else TEXT
            if hasattr(self, "status_rows") and key in self.status_rows and self.status_rows[key].winfo_exists():
                self.status_rows[key].configure(text=value, fg=color)
            if hasattr(self, "monitor_values") and key in self.monitor_values and self.monitor_values[key].winfo_exists():
                self.monitor_values[key].configure(text=value)
            if hasattr(self, "voice_service_rows") and key in self.voice_service_rows and self.voice_service_rows[key].winfo_exists():
                self.voice_service_rows[key].configure(text=value, fg=color)

    def _set_ollama_status(self, status, model):
        if not hasattr(self, "ollama_status") or not self.ollama_status.winfo_exists():
            return
        label = {"ready": "ONLINE", "model_missing": "MODEL MISSING", "unavailable": "OFFLINE", "not_checked": "CHECKING"}.get(status, status.upper())
        color = GREEN if status == "ready" else RED if status in {"model_missing", "unavailable"} else MUTED
        self.ollama_status.configure(text=f"●  OLLAMA · {label}", fg=color)
        self.model_status.configure(text=model, fg=TEXT if status == "ready" else MUTED)

    def _show_ollama_status(self, _event=None):
        status, message = self.assistant.ollama.status
        if status == "ready":
            message = f"Ollama is connected and {Settings.OLLAMA_MODEL} is installed. The model loads on its first request."
        elif status == "not_checked":
            message = "Checking the local Ollama service. This does not load the model or block voice listening."
        messagebox.showinfo("Local AI status", message)

    @staticmethod
    def _uptime():
        seconds = max(0, int(datetime.now().timestamp() - psutil.boot_time()))
        days, rem = divmod(seconds, 86400)
        hours, rem = divmod(rem, 3600)
        minutes = rem // 60
        return f"{days}d {hours}h {minutes}m"

    def _draw_orb(self, phase):
        if not hasattr(self, "orb") or not self.orb.winfo_exists():
            return
        state = "IDLE"
        try:
            if self.voice_on:
                state = self.assistant.voice_assistant.state_manager.current_state.name
        except Exception:
            pass
        active = state in ("LISTENING", "PROCESSING", "EXECUTING", "SPEAKING") or self.busy
        color = RED if state == "ERROR" else VIOLET if state in ("PROCESSING", "EXECUTING") or self.busy else CYAN
        scale = 1 + (0.04 * (1 if int(phase / 3) % 2 == 0 else 0)) if active else 0.98 + (0.025 * (1 + math.sin(phase / 5)))
        self.orb.delete("all")
        width = max(int(self.orb.winfo_width()), int(self.orb.cget("width")))
        height = max(int(self.orb.winfo_height()), int(self.orb.cget("height")))
        cx, cy = width / 2, height / 2
        unit = min(width, height) / 100
        for radius, outline, stroke in [(44 * unit * scale, "#15394c", 2), (36 * unit * scale, "#1a6172", 2), (28 * unit * scale, color, 2)]:
            self.orb.create_oval(cx-radius, cy-radius, cx+radius, cy+radius, outline=outline, width=stroke)
        self.orb.create_oval(cx-21*unit*scale, cy-21*unit*scale, cx+21*unit*scale, cy+21*unit*scale, fill="#102b40", outline=color, width=2)
        self.orb.create_polygon(cx, cy-15*unit*scale, cx+15*unit*scale, cy, cx, cy+15*unit*scale, cx-15*unit*scale, cy,
                                fill="#153a5d", outline=color, width=2)
        self.orb.create_oval(cx-4*unit*scale, cy-4*unit*scale, cx+4*unit*scale, cy+4*unit*scale, fill="#b9f8ff", outline="")
        if state == "LISTENING":
            for i in range(5):
                x = cx + 24*unit + i * 4*unit
                h = (5 + abs(math.sin(phase / 2 + i)) * 12) * unit
                self.orb.create_line(x, cy-h, x, cy+h, fill=color, width=2)
        self.orb.after(80, self._animate_orb)

    def _animate_orb(self):
        if not hasattr(self, "orb") or not self.orb.winfo_exists():
            return
        self._phase = getattr(self, "_phase", 0) + 1
        self._draw_orb(self._phase)

    def _history_page(self):
        for child in self.content.winfo_children():
            child.destroy()
        card = self._card(self.content, 18, 15)
        card.pack(fill="both", expand=True)
        header = tk.Frame(card, bg=PANEL)
        header.pack(fill="x")
        heading = tk.Frame(header, bg=PANEL)
        heading.pack(side="left", fill="x", expand=True)
        total = len(self.assistant.db.get_conversations(limit=10000))
        self._heading(heading, "Conversation history", f"{total} saved conversations · searchable message content")
        tk.Button(header, text="Clear all", command=self._clear_conversation, bg=PANEL_2, fg="#ff9aaa",
                  activebackground="#34212c", activeforeground="white", relief="flat", padx=12, pady=7,
                  font=("Segoe UI", 8, "bold"), cursor="hand2").pack(side="right")
        search_row = tk.Frame(card, bg=PANEL)
        search_row.pack(fill="x", pady=(14, 8))
        self.history_search_var = tk.StringVar(value=self.history_query)
        search = ttk.Entry(search_row, textvariable=self.history_search_var, style="Jarvius.TEntry")
        search.pack(side="left", fill="x", expand=True)
        search.bind("<Return>", lambda _e: self._apply_history_search())
        tk.Button(search_row, text="Search", command=self._apply_history_search, bg="#14536a", fg="white",
                  activebackground="#1c718b", relief="flat", padx=15, pady=8, cursor="hand2").pack(side="left", padx=(8, 0))
        tk.Button(search_row, text="Reset", command=self._reset_history_search, bg=PANEL_2, fg=MUTED,
                  activebackground=LINE, relief="flat", padx=12, pady=8, cursor="hand2").pack(side="left", padx=(6, 0))
        list_area = tk.Frame(card, bg=PANEL)
        list_area.pack(fill="both", expand=True, pady=(4, 0))
        canvas = tk.Canvas(list_area, bg=PANEL, highlightthickness=0)
        scrollbar = ttk.Scrollbar(list_area, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)
        entries = tk.Frame(canvas, bg=PANEL)
        window_id = canvas.create_window((0, 0), window=entries, anchor="nw")
        entries.bind("<Configure>", lambda _e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>", lambda event: canvas.itemconfigure(window_id, width=event.width))
        conversations = self.assistant.db.get_conversations(search=self.history_query, limit=10000)
        if not conversations:
            text = "No saved conversations yet." if not self.history_query else f"No conversations match “{self.history_query}”."
            tk.Label(entries, text=text, bg=PANEL, fg=MUTED, font=("Segoe UI", 10), pady=32).pack(fill="x")
        for conversation in conversations:
            row = tk.Frame(entries, bg=PANEL_2, padx=15, pady=12,
                           highlightthickness=1, highlightbackground=LINE)
            row.pack(fill="x", pady=5, padx=2)
            head = tk.Frame(row, bg=PANEL_2)
            head.pack(fill="x")
            tk.Label(head, text=f"◷  {conversation['title']}", bg=PANEL_2, fg=TEXT,
                     font=("Segoe UI", 10, "bold"), anchor="w", wraplength=650, justify="left").pack(side="left", fill="x", expand=True)
            tk.Label(head, text=conversation["last_activity"], bg=PANEL_2, fg=MUTED,
                     font=("Segoe UI", 8)).pack(side="right", padx=(8, 0))
            preview = tk.Label(row, text=conversation["preview"] or "No response saved yet.", bg=PANEL_2, fg=MUTED,
                               font=("Segoe UI", 9), anchor="w", wraplength=800, justify="left")
            preview.pack(fill="x", pady=(7, 9))
            tk.Button(row, text="Reopen conversation  →",
                      command=lambda cid=conversation["id"]: self._open_conversation(cid),
                      bg="#142338", fg=CYAN, activebackground="#1b304b", activeforeground=TEXT,
                      relief="flat", padx=11, pady=6, font=("Segoe UI", 8, "bold"), cursor="hand2").pack(anchor="w")

    def _apply_history_search(self):
        self.history_query = self.history_search_var.get().strip()
        self._history_page()

    def _reset_history_search(self):
        self.history_query = ""
        self._history_page()

    def _voice_page(self):
        self.content.grid_columnconfigure(0, weight=3, uniform="voice")
        self.content.grid_columnconfigure(1, weight=2, uniform="voice")
        self.content.grid_rowconfigure(0, weight=1)
        left = self._card(self.content, 20, 18)
        right = tk.Frame(self.content, bg=BG)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 10))
        right.grid(row=0, column=1, sticky="nsew", padx=(10, 0))
        self._heading(left, "Voice assistant", "Voice interaction uses Jarvius's configured local pipeline")
        self.orb = tk.Canvas(left, width=190, height=190, bg=PANEL, highlightthickness=0)
        self.orb.pack(pady=(22, 8))
        self._draw_orb(getattr(self, "_phase", 0))
        self.state_text = tk.Label(left, text=self._state_label().upper(), fg=CYAN, bg=PANEL,
                                   font=("Segoe UI", 9, "bold"))
        self.state_text.pack(pady=(0, 14))
        self.voice_btn = tk.Button(left, text="■  Stop listening" if self.voice_on else "◉  Start listening",
                                   command=self._toggle_voice, bg="#14536a", fg="white",
                                   activebackground="#1c718b", activeforeground="white", relief="flat",
                                   padx=18, pady=10, font=("Segoe UI", 9, "bold"), cursor="hand2")
        self.voice_btn.pack()
        tk.Label(left, text=f"Say “{Settings.WAKE_WORD}” to begin. Follow-up listening follows your configured window.",
                 fg=MUTED, bg=PANEL, font=("Segoe UI", 9), wraplength=480, justify="center").pack(pady=(15, 0))

        status = self._card(right, 16, 14)
        status.pack(fill="x")
        self._heading(status, "Voice services", "Live state from the active voice runtime")
        self.voice_service_rows = {}
        for key, label in [("voice", "Listener"), ("wake", "Wake word"), ("mic", "Microphone"), ("stt", "Recognition"), ("tts", "Speech output")]:
            line = tk.Frame(status, bg=PANEL)
            line.pack(fill="x", pady=(13, 0))
            tk.Label(line, text=label, bg=PANEL, fg=MUTED, font=("Segoe UI", 9)).pack(side="left")
            value = tk.Label(line, text="Checking", bg=PANEL, fg=TEXT, font=("Segoe UI", 9, "bold"))
            value.pack(side="right")
            self.voice_service_rows[key] = value
        tk.Button(status, text="Configure microphone  →", command=lambda: self._render_page("Settings"),
                  bg="#142338", fg=CYAN, activebackground="#1b304b", activeforeground=TEXT,
                  relief="flat", padx=12, pady=8, cursor="hand2").pack(anchor="w", pady=(17, 0))
        info = self._card(right, 16, 14)
        info.pack(fill="both", expand=True, pady=(12, 0))
        self._heading(info, "Voice controls", "The wake-word listener continues independently of model generation")
        tk.Label(info, text=f"Wake word: {Settings.WAKE_WORD}\nSpeech recognition: {Settings.STT_MODEL}\nSpeech output: {Settings.TTS_ENGINE}\nFollow-up window: {Settings.CONVERSATIONAL_WINDOW_TIMEOUT:g} seconds",
                 bg=PANEL, fg=MUTED, justify="left", anchor="nw", font=("Segoe UI", 9),
                 wraplength=420).pack(fill="x", pady=(14, 0))

    def _skills_page(self):
        card = self._card(self.content)
        card.pack(fill="both", expand=True)
        self._heading(card, "Skills & capabilities", "Actions routed through Jarvius's existing command handler")
        items = [
            ("System diagnostics", "CPU, memory, storage and battery overview", "Available"),
            ("Windows navigation", "Open supported applications, folders, files and drives", "Available"),
            ("Web navigation", "Open recognized websites and YouTube searches", "Available"),
            ("File and folder search", "Search supported locations and present matching paths", "Available"),
            ("Knowledge lookup", "Fetch Wikipedia summaries and Google News RSS", "Available · Internet required"),
            ("Date, time and location", "Local clock and approximate public IP location", "Available · Location needs internet"),
            ("Conversation history", "Save, browse, clear with confirmation, and undo", "Available"),
            ("GPU telemetry", "GPU status intent exists; telemetry is not implemented", "Unavailable"),
            ("Live speech audio levels", "Voice states are exposed; audio level data is not", "Unavailable"),
        ]
        for title, detail, status in items:
            row = tk.Frame(card, bg=PANEL_2, padx=14, pady=12)
            row.pack(fill="x", pady=(14, 0))
            tk.Label(row, text=title, fg=TEXT, bg=PANEL_2, font=("Segoe UI", 10, "bold")).pack(anchor="w")
            tk.Label(row, text=detail, fg=MUTED, bg=PANEL_2, font=("Segoe UI", 8)).pack(anchor="w", pady=(4, 0))
            tk.Label(row, text=status.upper(), fg=GREEN if status.startswith("Available") else RED,
                     bg=PANEL_2, font=("Segoe UI", 8, "bold")).pack(anchor="e")

    def _monitor_page(self):
        card = self._card(self.content)
        card.pack(fill="both", expand=True)
        self._heading(card, "System monitor", "Live host metrics from psutil and Jarvius voice runtime")
        self.monitor_values = {}
        for key, label in [("ollama", "Ollama service"), ("model", "Selected Ollama model"),
                           ("voice", "Voice listener"), ("wake", "Configured wake word"),
                           ("mic", "Microphone input"), ("stt", "Speech recognition"),
                           ("tts", "Speech output"), ("gpu", "GPU compute availability"),
                           ("cpu", "CPU utilization"), ("memory", "Memory utilization"),
                           ("uptime", "System uptime")]:
            row = tk.Frame(card, bg=PANEL_2, padx=16, pady=13)
            row.pack(fill="x", pady=(14, 0))
            tk.Label(row, text=label, fg=MUTED, bg=PANEL_2, font=("Segoe UI", 9)).pack(side="left")
            val = tk.Label(row, text="Unavailable", fg=TEXT, bg=PANEL_2, font=("Segoe UI", 9, "bold"))
            val.pack(side="right")
            self.monitor_values[key] = val

    def _settings_page(self):
        card = self._card(self.content)
        card.pack(fill="both", expand=True)
        self._heading(card, "Voice settings", "Saved through config/settings.json and applied to the current runtime")
        devices = MicrophoneManager.list_devices()
        selected = Settings.MICROPHONE_DEVICE_INDEX
        choices = ["Automatic selection"] + [f"{d['index']} · {d['name']}" for d in devices]
        initial = "Automatic selection" if selected is None else next((v for v in choices if v.startswith(f"{selected} ·")), "Automatic selection")
        tk.Label(card, text="Microphone input", fg=TEXT, bg=PANEL, font=("Segoe UI", 10, "bold")).pack(anchor="w", pady=(22, 6))
        self.mic_var = tk.StringVar(value=initial)
        combo = ttk.Combobox(card, textvariable=self.mic_var, values=choices, state="readonly", style="Jarvius.TCombobox", width=60)
        combo.pack(anchor="w", fill="x")
        self.startup_var = tk.BooleanVar(value=bool(Settings.VOICE_ENABLED))
        tk.Checkbutton(card, text="Start the voice pipeline when Jarvius opens", variable=self.startup_var,
                       bg=PANEL, fg=TEXT, activebackground=PANEL, activeforeground=TEXT,
                       selectcolor=PANEL_2, font=("Segoe UI", 9)).pack(anchor="w", pady=(18, 0))
        tk.Label(card, text=f"Wake word: {Settings.WAKE_WORD}  ·  STT: {Settings.STT_MODEL}  ·  Device: auto (CUDA when available)\nVoice engine: {Settings.TTS_ENGINE}  ·  Output rate: {Settings.TTS_RATE} wpm",
                 fg=MUTED, bg=PANEL, justify="left", font=("Segoe UI", 9)).pack(anchor="w", pady=(18, 0))
        tk.Label(card, text="Wake word and speech engine details are shown as read-only because their running engines do not expose live reconfiguration.",
                 fg="#74859b", bg=PANEL, wraplength=750, justify="left", font=("Segoe UI", 8)).pack(anchor="w", pady=(12, 0))
        tk.Button(card, text="Save settings", command=self._save_settings, bg="#17637a", fg="white",
                  relief="flat", font=("Segoe UI", 9, "bold"), padx=18, pady=10).pack(anchor="w", pady=(22, 0))

    def _save_settings(self):
        mic_value = self.mic_var.get()
        mic_index = None if mic_value == "Automatic selection" else int(mic_value.split(" ·", 1)[0])
        Settings.MICROPHONE_DEVICE_INDEX = mic_index
        Settings.VOICE_ENABLED = self.startup_var.get()
        config_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config", "settings.json")
        try:
            values = {}
            if os.path.isfile(config_path):
                with open(config_path, "r", encoding="utf-8") as file:
                    values = json.load(file)
            values["MICROPHONE_DEVICE_INDEX"] = mic_index
            values["VOICE_ENABLED"] = Settings.VOICE_ENABLED
            with open(config_path, "w", encoding="utf-8") as file:
                json.dump(values, file, indent=2)
            was_running = self.voice_on
            self.assistant.voice_assistant.stop_listening()
            from voice.voice_assistant import VoiceAssistant
            self.assistant.voice_assistant = VoiceAssistant(command_callback=self._voice_command)
            self.assistant.voice = self.assistant.voice.__class__(assistant=self.assistant.voice_assistant)
            self.assistant.voice_assistant.state_manager.add_callback(self._voice_state_changed)
            if was_running and Settings.VOICE_ENABLED:
                self._start_voice()
            elif not Settings.VOICE_ENABLED:
                self.voice_on = False
            messagebox.showinfo("Settings saved", "Voice settings were saved and applied.")
        except Exception as exc:
            messagebox.showerror("Settings not saved", str(exc))

    def _close(self):
        try:
            self.assistant.voice_assistant.stop_listening()
            self.assistant.voice.stop_speaking()
        finally:
            self.root.destroy()


def main():
    os.environ.setdefault("JARVIUS_GUI_MODE", "1")
    root = tk.Tk()
    JarviusDesktop(root)
    print("Jarvius: dashboard ready.")
    root.mainloop()


if __name__ == "__main__":
    main()
