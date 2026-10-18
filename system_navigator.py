import os
import sys
import re
import shutil
import winreg
import subprocess
import webbrowser
import urllib.parse
import time
from rich.console import Console

console = Console()

def resolve_win_app(app_name):
    """
    Resolves the exact Windows executable full path for a given application name using:
    1. System PATH via shutil.which
    2. Windows Registry App Paths (HKLM & HKCU \\SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\App Paths)
    3. Standard installation candidate paths (Program Files, Program Files (x86), LocalAppData)
    """
    if not app_name or not str(app_name).strip():
        return None

    clean_target = str(app_name).strip().lower()

    # 1. Direct shutil.which check
    direct_path = shutil.which(clean_target) or shutil.which(clean_target + ".exe")
    if direct_path and os.path.exists(direct_path):
        return direct_path

    # 2. Windows Registry App Paths lookup
    exec_candidates = [clean_target, clean_target + ".exe"]
    if "chrome" in clean_target:
        exec_candidates.insert(0, "chrome.exe")
    elif "notepad" in clean_target:
        exec_candidates.insert(0, "notepad.exe")
    elif "calc" in clean_target:
        exec_candidates.insert(0, "calc.exe")
    elif "code" in clean_target or "vscode" in clean_target:
        exec_candidates.insert(0, "Code.exe")
    elif "edge" in clean_target:
        exec_candidates.insert(0, "msedge.exe")

    for cand in exec_candidates:
        for root in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
            for sub in [f"SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\App Paths\\{cand}"]:
                try:
                    with winreg.OpenKey(root, sub) as k:
                        val, _ = winreg.QueryValueEx(k, "")
                        if val and os.path.exists(val):
                            return val
                except Exception:
                    pass

    # 3. Standard Program Files candidate paths
    program_files = [
        os.environ.get("ProgramFiles"),
        os.environ.get("ProgramFiles(x86)"),
        os.environ.get("LocalAppData")
    ]

    standard_candidates = {
        "chrome": [
            r"Google\Chrome\Application\chrome.exe"
        ],
        "edge": [
            r"Microsoft\Edge\Application\msedge.exe"
        ],
        "code": [
            r"Microsoft VS Code\Code.exe",
            r"Programs\Microsoft VS Code\Code.exe"
        ],
        "vscode": [
            r"Microsoft VS Code\Code.exe",
            r"Programs\Microsoft VS Code\Code.exe"
        ],
        "opera": [
            r"Programs\Opera\launcher.exe",
            r"Programs\Opera\opera.exe",
            r"Programs\Opera GX\launcher.exe",
            r"Programs\Opera GX\opera.exe"
        ]
    }

    for key, rels in standard_candidates.items():
        if key in clean_target:
            for pf in program_files:
                if pf:
                    for rel in rels:
                        full_p = os.path.join(pf, rel)
                        if os.path.exists(full_p):
                            return full_p

    return None


class SystemNavigator:
    """
    JARVIUS System Navigation & Explorer Engine.
    Handles:
    - Opening Windows applications (with verified executable resolution & zero false success reports)
    - Opening user folders (Downloads, Documents, Desktop, etc.) and custom paths
    - Opening specific drive roots (C:, D:, E:)
    - Fast local file and directory search across the filesystem
    - Launching websites and YouTube search shortcuts
    """

    def __init__(self):
        self.user_dir = os.path.expanduser("~")
        self.known_folders = {
            "downloads": os.path.join(self.user_dir, "Downloads"),
            "download": os.path.join(self.user_dir, "Downloads"),
            "documents": os.path.join(self.user_dir, "Documents"),
            "document": os.path.join(self.user_dir, "Documents"),
            "desktop": os.path.join(self.user_dir, "Desktop"),
            "pictures": os.path.join(self.user_dir, "Pictures"),
            "photos": os.path.join(self.user_dir, "Pictures"),
            "videos": os.path.join(self.user_dir, "Videos"),
            "music": os.path.join(self.user_dir, "Music"),
            "temp": os.getenv("TEMP", "C:\\Windows\\Temp"),
            "appdata": os.getenv("APPDATA", os.path.join(self.user_dir, "AppData", "Roaming")),
            "home": self.user_dir,
            "user": self.user_dir
        }

        self.known_apps = {
            "notepad": "notepad.exe",
            "calculator": "calc.exe",
            "calc": "calc.exe",
            "task manager": "taskmgr.exe",
            "taskmgr": "taskmgr.exe",
            "command prompt": "cmd.exe",
            "cmd": "cmd.exe",
            "terminal": "wt.exe",
            "powershell": "powershell.exe",
            "paint": "mspaint.exe",
            "mspaint": "mspaint.exe",
            "control panel": "control.exe",
            "control": "control.exe",
            "file explorer": "explorer.exe",
            "explorer": "explorer.exe",
            "chrome": "chrome.exe",
            "google chrome": "chrome.exe",
            "opera": "launcher.exe",
            "edge": "msedge.exe",
            "msedge": "msedge.exe",
            "vs code": "code.exe",
            "vscode": "code.exe",
            "code": "code.exe",
            "spotify": "spotify.exe"
        }

        self.known_websites = {
            "google": "https://www.google.com",
            "youtube": "https://www.youtube.com",
            "github": "https://www.github.com",
            "reddit": "https://www.reddit.com",
            "twitter": "https://www.x.com",
            "x": "https://www.x.com",
            "stackoverflow": "https://stackoverflow.com",
            "wikipedia": "https://www.wikipedia.org",
            "gmail": "https://mail.google.com",
            "maps": "https://maps.google.com"
        }
        self._start_menu_apps = None
        self._start_menu_scanned_at = 0.0
        self._pending_file_matches = []

    @staticmethod
    def _normalize_item_name(value):
        value = os.path.splitext(os.path.basename(str(value)))[0].lower()
        value = re.sub(r"^microsoft\s+", "", value)
        return re.sub(r"[^a-z0-9]+", "", value)

    def _discover_start_menu_apps(self):
        """Refreshes a short-lived index of installed Start Menu shortcuts."""
        now = time.monotonic()
        if self._start_menu_apps is not None and now - self._start_menu_scanned_at < 5:
            return self._start_menu_apps

        roots = [
            os.path.join(os.environ.get("ProgramData", r"C:\ProgramData"), r"Microsoft\Windows\Start Menu\Programs"),
            os.path.join(os.environ.get("APPDATA", ""), r"Microsoft\Windows\Start Menu\Programs"),
        ]
        apps = []
        for base in roots:
            if not base or not os.path.isdir(base):
                continue
            for current, dirs, files in os.walk(base):
                dirs[:] = [name for name in dirs if name.lower() not in {"startup", "uninstall"}]
                for filename in files:
                    if filename.lower().endswith((".lnk", ".exe")):
                        path = os.path.join(current, filename)
                        apps.append({"name": os.path.splitext(filename)[0], "path": path})

        self._start_menu_apps = apps
        self._start_menu_scanned_at = now
        return apps

    def _find_installed_app_shortcut(self, app_name):
        query = self._normalize_item_name(app_name)
        if not query:
            return None
        apps = self._discover_start_menu_apps()
        for app in apps:
            if self._normalize_item_name(app["name"]) == query:
                return app
        partial_matches = [
            app for app in apps
            if query in self._normalize_item_name(app["name"])
        ]
        if len(partial_matches) == 1:
            return partial_matches[0]

        return None

    def _open_discovered_app(self, app):
        path = app["path"]
        try:
            if path.lower().endswith(".lnk"):
                os.startfile(path)
            else:
                subprocess.Popen([path], shell=False)
            return {
                "status": "success",
                "app_name": app["name"],
                "message": f"Successfully launched {app['name']} from its Start Menu shortcut.",
                "spoken_summary": f"Opening {app['name']}.",
            }
        except Exception as e:
            return {
                "status": "error",
                "app_name": app["name"],
                "message": f"Windows couldn't start '{path}': {e}",
                "spoken_summary": f"I found {app['name']}, but Windows couldn't start it. Try opening it from the Start menu.",
            }

    def select_pending_file(self, choice):
        """Opens a numbered result from the most recent ambiguous file request."""
        if not self._pending_file_matches:
            return None
        text = str(choice).strip().lower().replace("open ", "").replace("the ", "").replace("number ", "")
        text = re.sub(r"\s+(?:one|file|result)$", "", text)
        if text in {"cancel", "never mind", "nevermind", "stop"}:
            self._pending_file_matches = []
            return {
                "status": "warning",
                "message": "File selection cancelled.",
                "spoken_summary": "Okay, I cancelled the file selection.",
                "cancelled": True,
            }
        aliases = {"first": 1, "1st": 1, "one": 1, "second": 2, "2nd": 2, "two": 2,
                   "third": 3, "3rd": 3, "three": 3, "fourth": 4, "4th": 4, "four": 4,
                   "fifth": 5, "5th": 5, "five": 5}
        number_match = re.search(r"\d+", text)
        selected = int(number_match.group()) if number_match else aliases.get(text)
        if selected is None or not 1 <= selected <= len(self._pending_file_matches):
            return {
                "status": "warning",
                "message": "Please choose a listed number, or say cancel.",
                "spoken_summary": "Please choose one of the numbered matches, or say cancel.",
            }
        match = self._pending_file_matches[selected - 1]
        self._pending_file_matches = []
        return self._execute_open_path(match["path"], display_name=match["name"])

    def has_pending_file_selection(self):
        return bool(self._pending_file_matches)

    # -------------------------------------------------------------
    # 1. APPLICATION LAUNCHER (Verified Windows Executables)
    # -------------------------------------------------------------
    def open_application(self, app_name):
        """Launches a desktop application by name after verifying executable existence."""
        if not app_name or not str(app_name).strip():
            return {
                "status": "error",
                "app_name": "",
                "message": "Application name cannot be empty.",
                "spoken_summary": "Please specify an application to open."
            }

        raw_clean = str(app_name).strip().lower()
        display_name = raw_clean[:1].upper() + raw_clean[1:]

        # Extract keyword app matching for phrases like "chrome for me" or "my browser"
        clean_name = raw_clean
        if "opera" in raw_clean:
            clean_name = "opera"
        elif "chrome" in raw_clean:
            clean_name = "chrome"
        elif "browser" in raw_clean:
            clean_name = re.sub(r"\b(?:my|the|web)\s+", "", raw_clean)
            clean_name = re.sub(r"\s*browser\b", "", clean_name).strip() or "browser"
        elif "notepad" in raw_clean or "text editor" in raw_clean:
            clean_name = "notepad"
        elif "calculator" in raw_clean or "calc" in raw_clean:
            clean_name = "calculator"
        elif "vscode" in raw_clean or "vs code" in raw_clean or "code" in raw_clean:
            clean_name = "vscode"
        elif "terminal" in raw_clean or "cmd" in raw_clean or "command prompt" in raw_clean:
            clean_name = "cmd"
        elif "explorer" in raw_clean or "file explorer" in raw_clean:
            clean_name = "explorer"
        elif "powershell" in raw_clean:
            clean_name = "powershell"

        exec_name = self.known_apps.get(clean_name) or self.known_apps.get(raw_clean) or clean_name

        if clean_name == "browser":
            if webbrowser.open("about:blank"):
                return {
                    "status": "success",
                    "app_name": "Default browser",
                    "message": "Opened the default browser.",
                    "spoken_summary": "Opening your default browser.",
                }
        
        # Resolve full executable path via winreg, shutil, or candidate paths
        resolved_path = resolve_win_app(exec_name) or resolve_win_app(clean_name)

        if resolved_path and os.path.exists(resolved_path):
            try:
                subprocess.Popen([resolved_path], shell=False)
                display_title = clean_name.title()
                return {
                    "status": "success",
                    "app_name": display_title,
                    "message": f"Successfully launched {display_title} [{resolved_path}].",
                    "spoken_summary": f"Opening {display_title}."
                }
            except Exception as e:
                return {
                    "status": "error",
                    "app_name": app_name,
                    "message": f"Failed to start executable '{resolved_path}': {e}",
                    "spoken_summary": (
                        f"I can't open {display_name} right now because Windows couldn't start it. "
                        "Check that it is installed correctly, then try again."
                    )
                }

        # Discover apps from current Start Menu shortcuts, so newly installed
        # apps work without adding names to Jarvius's source code.
        discovered = self._find_installed_app_shortcut(clean_name)
        if discovered:
            return self._open_discovered_app(discovered)

        # Fallback for standard Windows system built-ins (notepad, calc, explorer, cmd)
        if exec_name in ["notepad.exe", "calc.exe", "cmd.exe", "explorer.exe", "control.exe", "taskmgr.exe", "mspaint.exe", "powershell.exe"]:
            try:
                subprocess.Popen([exec_name], shell=True)
                display_title = clean_name.title()
                return {
                    "status": "success",
                    "app_name": display_title,
                    "message": f"Successfully launched {display_title}.",
                    "spoken_summary": f"Opening {display_title}."
                }
            except Exception as e:
                return {
                    "status": "error",
                    "app_name": app_name,
                    "message": f"Failed to launch '{exec_name}': {e}",
                    "spoken_summary": (
                        f"I can't open {display_name} right now because Windows couldn't start it. "
                        "Check that it is installed correctly, then try again."
                    )
                }

        # If no app matches, treat the request as a possible local file name.
        # This supports "open budget.xlsx" without a separate hard-coded route.
        search_root = None
        drive_match = re.search(r"\b(?:in|from)\s+(?:the\s+)?([a-z])\s+drive\b", raw_clean)
        if drive_match:
            search_root = f"{drive_match.group(1).upper()}:\\"
            raw_clean = raw_clean[:drive_match.start()] + raw_clean[drive_match.end():]
        folder_match = re.search(
            r"\b(?:in|from)\s+(?:my\s+)?(downloads?|documents?|desktop|pictures|photos|videos|music)\b",
            raw_clean,
        )
        if folder_match:
            folder_name = folder_match.group(1)
            search_root = self.known_folders.get(folder_name)
            raw_clean = raw_clean[:folder_match.start()] + raw_clean[folder_match.end():]
        file_query = re.sub(r"^(?:the\s+)?(?:file|document|documents)(?:\s+named)?\s+", "", raw_clean)
        file_query = re.sub(r"\s+(?:file|document|documents)$", "", file_query)
        file_query = re.sub(r"^(?:the|my)\s+", "", file_query)
        file_query = re.sub(r"\s+", " ", file_query).strip()
        file_result = self.search_files(file_query, root_dir=search_root, limit=5) if file_query else {"matches": []}
        matches = file_result.get("matches", [])
        if matches:
            query_name = self._normalize_item_name(file_query)
            matches.sort(key=lambda item: (
                self._normalize_item_name(item["name"]) != query_name,
                abs(len(self._normalize_item_name(item["name"])) - len(query_name)),
            ))
            if len(matches) == 1:
                return self._execute_open_path(matches[0]["path"], display_name=matches[0]["name"])

            self._pending_file_matches = matches
            choices = [f"{index}. {item['name']} — {item['path']}" for index, item in enumerate(matches, 1)]
            return {
                "status": "warning",
                "app_name": app_name,
                "message": "I found several matching files. Choose one by number:\n" + "\n".join(choices),
                "spoken_summary": f"I found {len(matches)} matching files. Which one should I open? Say a number from one to {len(matches)}, or say cancel.",
                "matches": matches,
            }

        # A request may name a folder rather than an application or file.
        folder_query = re.sub(r"^(?:the\s+)?folder(?:\s+named)?\s+", "", file_query)
        folder_query = re.sub(r"\s+folder$", "", folder_query).strip()
        folder_result = self.search_folders(folder_query, root_dir=search_root, limit=5) if folder_query else {"matches": []}
        folder_matches = folder_result.get("matches", [])
        if len(folder_matches) == 1:
            return self._execute_open_path(folder_matches[0]["path"], display_name=folder_matches[0]["name"])
        if len(folder_matches) > 1:
            self._pending_file_matches = folder_matches
            choices = [f"{index}. {item['name']} — {item['path']}" for index, item in enumerate(folder_matches, 1)]
            return {
                "status": "warning",
                "app_name": app_name,
                "message": "I found several matching folders. Choose one by number:\n" + "\n".join(choices),
                "spoken_summary": f"I found {len(folder_matches)} matching folders. Which one should I open? Say a number, or say cancel.",
                "matches": folder_matches,
            }

        # If executable or file cannot be resolved, return a useful explanation.
        return {
            "status": "error",
            "app_name": app_name,
            "message": f"I couldn't find an app or file named '{app_name}' on your computer.",
            "spoken_summary": (
                f"I can't open {display_name} because I couldn't find an app or file with that name. "
                "Try its full name or full file path."
            )
        }

    # -------------------------------------------------------------
    # 2. FILE & FOLDER OPENER
    # -------------------------------------------------------------
    def open_folder_or_file(self, target_path):
        """Opens a folder or file using Windows Explorer or default association."""
        if not target_path or not str(target_path).strip():
            return {
                "status": "error",
                "path": "",
                "message": "Target path cannot be empty.",
                "spoken_summary": "Please specify a folder or file to open."
            }

        clean_target = str(target_path).strip().lower()

        # Check known user folders (e.g. "downloads", "documents")
        if clean_target in self.known_folders:
            folder_path = self.known_folders[clean_target]
            return self._execute_open_path(folder_path, display_name=clean_target.title())

        # Check if absolute path or relative path exists
        abs_path = os.path.abspath(target_path)
        if os.path.exists(abs_path):
            return self._execute_open_path(abs_path, display_name=os.path.basename(abs_path) or abs_path)
        
        return {
            "status": "error",
            "path": target_path,
            "message": f"Path or folder '{target_path}' could not be located.",
            "spoken_summary": f"I could not find the folder or file at {target_path}."
        }

    def _execute_open_path(self, full_path, display_name="Item"):
        try:
            if sys.platform == 'win32':
                os.startfile(full_path)
            else:
                subprocess.Popen(["xdg-open", full_path])
            
            item_type = "folder" if os.path.isdir(full_path) else "file"
            return {
                "status": "success",
                "path": full_path,
                "display_name": display_name,
                "message": f"Opened {item_type} '{display_name}' at [{full_path}].",
                "spoken_summary": f"Opening {display_name} {item_type}."
            }
        except Exception as e:
            return {
                "status": "error",
                "path": full_path,
                "message": f"Error opening path: {e}",
                "spoken_summary": f"Failed to open {display_name}."
            }

    # -------------------------------------------------------------
    # 3. DRIVE NAVIGATION
    # -------------------------------------------------------------
    def open_drive(self, drive_letter):
        """Opens drive root (e.g. C:, D:, E:) in Windows Explorer."""
        clean_letter = str(drive_letter).strip().upper().replace("DRIVE", "").replace(":", "").strip()
        if not clean_letter:
            clean_letter = "C"

        drive_path = f"{clean_letter}:\\"
        if not os.path.exists(drive_path):
            return {
                "status": "error",
                "drive": clean_letter,
                "message": f"Drive partition '{drive_path}' does not exist on this system.",
                "spoken_summary": f"Drive {clean_letter} is not available on this computer."
            }

        try:
            os.startfile(drive_path)
            return {
                "status": "success",
                "drive": clean_letter,
                "message": f"Opened drive '{drive_path}' in File Explorer.",
                "spoken_summary": f"Opening drive {clean_letter}."
            }
        except Exception as e:
            return {
                "status": "error",
                "drive": clean_letter,
                "message": f"Error launching drive {drive_path}: {e}",
                "spoken_summary": f"Could not open drive {clean_letter}."
            }

    # -------------------------------------------------------------
    # 4. FILE SEARCH ENGINE
    # -------------------------------------------------------------
    def search_files(self, query, root_dir=None, limit=10):
        """
        Traverses directories to locate files matching query.
        Searches mounted Windows volumes live unless a root is explicitly supplied.
        """
        query_clean = str(query).strip().lower()
        if not query_clean:
            return {"status": "error", "message": "Search query cannot be empty.", "matches": [], "spoken_summary": "Please specify a file name to search for."}

        if not root_dir or not os.path.exists(root_dir):
            search_roots = [f"{letter}:\\" for letter in "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
                            if os.path.isdir(f"{letter}:\\")]
            if not search_roots:
                search_roots = [os.getcwd(), self.user_dir]
        else:
            search_roots = [root_dir]

        search_roots = list(dict.fromkeys(os.path.normcase(os.path.abspath(root)) for root in search_roots))

        matches = []
        seen_paths = set()
        skip_dirs = {"$recycle.bin", "system volume information", "windows",
                     "program files", "program files (x86)"}

        for s_root in search_roots:
            if not os.path.exists(s_root):
                continue
            for root, dirs, files in os.walk(s_root, onerror=lambda _error: None):
                dirs[:] = [d for d in dirs if d.lower() not in skip_dirs]

                for f in files:
                    if query_clean in f.lower():
                        full_p = os.path.join(root, f)
                        normalized_path = os.path.normcase(os.path.abspath(full_p))
                        if normalized_path in seen_paths:
                            continue
                        seen_paths.add(normalized_path)
                        try:
                            size_kb = round(os.path.getsize(full_p) / 1024, 1)
                        except Exception:
                            size_kb = 0
                        matches.append({
                            "name": f,
                            "path": full_p,
                            "size_kb": size_kb
                        })

        query_name = self._normalize_item_name(query_clean)
        matches.sort(key=lambda item: (
            self._normalize_item_name(item["name"]) != query_name,
            abs(len(self._normalize_item_name(item["name"])) - len(query_name)),
        ))
        matches = matches[:max(1, int(limit))]

        if not matches:
            return {
                "status": "warning",
                "query": query,
                "matches": [],
                "message": f"No files matching '{query}' were found.",
                "spoken_summary": f"I could not find any files matching {query}."
            }

        spoken = f"Found {len(matches)} file{'s' if len(matches) > 1 else ''} matching {query}. First match: {matches[0]['name']}."
        return {
            "status": "success",
            "query": query,
            "matches": matches,
            "count": len(matches),
            "spoken_summary": spoken
        }

    def search_folders(self, query, root_dir=None, limit=10):
        """Searches mounted volumes live without maintaining a path database."""
        query_clean = str(query).strip().lower()
        if not query_clean:
            return {
                "status": "error", "matches": [],
                "message": "Folder name cannot be empty.",
                "spoken_summary": "Tell me the folder name you want me to find.",
            }

        if root_dir and os.path.isdir(root_dir):
            search_roots = [root_dir]
        else:
            # Search mounted Windows volumes live; Jarvius does not keep a
            # separate database of user file locations.
            search_roots = [f"{letter}:\\" for letter in "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
                            if os.path.isdir(f"{letter}:\\")]
            if not search_roots:
                search_roots = [os.getcwd(), self.user_dir]
        search_roots = list(dict.fromkeys(os.path.normcase(os.path.abspath(root)) for root in search_roots))

        skip_dirs = {"$recycle.bin", "system volume information", "windows",
                     "program files", "program files (x86)"}
        matches = []
        seen_paths = set()
        for search_root in search_roots:
            if not os.path.isdir(search_root):
                continue
            for current, dirs, _files in os.walk(search_root, onerror=lambda _error: None):
                dirs[:] = [name for name in dirs if name.lower() not in skip_dirs]
                for dirname in dirs:
                    if query_clean not in dirname.lower():
                        continue
                    full_path = os.path.join(current, dirname)
                    key = os.path.normcase(os.path.abspath(full_path))
                    if key in seen_paths:
                        continue
                    seen_paths.add(key)
                    matches.append({"name": dirname, "path": full_path})

        query_name = self._normalize_item_name(query_clean)
        matches.sort(key=lambda item: (
            self._normalize_item_name(item["name"]) != query_name,
            abs(len(self._normalize_item_name(item["name"])) - len(query_name)),
        ))
        matches = matches[:max(1, int(limit))]
        if not matches:
            return {
                "status": "warning", "query": query,
                "matches": [],
                "message": f"I couldn't find a folder matching '{query}'.",
                "spoken_summary": f"I couldn't find a folder matching {query} in the searched locations.",
            }

        places = "\n".join(f"{index}. {item['name']} — {item['path']}" for index, item in enumerate(matches, 1))
        summary = (
            f"I found the folder {matches[0]['name']} at {matches[0]['path']}."
            if len(matches) == 1
            else f"I found {len(matches)} matching folders. Their paths are shown on screen."
        )
        return {
            "status": "success", "query": query, "matches": matches,
            "count": len(matches), "message": places, "spoken_summary": summary,
        }

    def count_folders(self, drive_letter, progress_callback=None):
        """Counts accessible folders recursively on a local drive."""
        letter = str(drive_letter).strip().upper().replace(":", "")
        drive_path = f"{letter}:\\"
        if not letter or len(letter) != 1 or not os.path.isdir(drive_path):
            return {
                "status": "error", "count": 0,
                "message": f"Drive {letter or '?'} is not available.",
                "spoken_summary": f"I can't count folders because drive {letter or '?'} isn't available.",
            }

        count = 0
        inaccessible = 0
        visited = 0

        def on_walk_error(_error):
            nonlocal inaccessible
            inaccessible += 1

        try:
            for _current, dirs, _files in os.walk(drive_path, onerror=on_walk_error):
                visited += 1
                count += len(dirs)
                if progress_callback and visited % 2000 == 0:
                    progress_callback(visited, count)
        except OSError as exc:
            return {
                "status": "error", "count": count,
                "message": f"Folder count failed: {exc}",
                "spoken_summary": f"I couldn't finish counting folders on drive {letter}.",
            }

        qualifier = "accessible folders"
        if inaccessible:
            detail = f" I skipped {inaccessible} locations Windows wouldn't let me read."
        else:
            detail = ""
        summary = f"I counted {count} {qualifier} on drive {letter}, including subfolders.{detail}"
        return {
            "status": "success", "count": count, "inaccessible_locations": inaccessible,
            "message": summary, "spoken_summary": summary,
        }

    # -------------------------------------------------------------
    # 5. WEBSITE LAUNCHER & YOUTUBE SEARCH
    # -------------------------------------------------------------
    def launch_website(self, target, search_query=None):
        """Launches a URL, YouTube search, or known website shortcut in default web browser."""
        if not target or not str(target).strip():
            return {
                "status": "error",
                "url": "",
                "message": "Website URL cannot be empty.",
                "spoken_summary": "Please specify a website address to launch."
            }

        clean_target = str(target).strip().lower()

        # Handle YouTube Search Queries
        if ("youtube" in clean_target or clean_target == "youtube.com") and search_query:
            clean_search = str(search_query).strip()
            clean_search = re.sub(r'^(i want to watch|play|search|search for|play music|play video)\s+', '', clean_search, flags=re.IGNORECASE).strip()
            clean_search = re.sub(r'\s+(on|something on)\s+youtube$', '', clean_search, flags=re.IGNORECASE).strip()
            clean_search = re.sub(r'^\s*something\s+', '', clean_search, flags=re.IGNORECASE).strip()
            
            if clean_search and clean_search != "youtube":
                encoded_q = urllib.parse.quote(clean_search)
                url = f"https://www.youtube.com/results?search_query={encoded_q}"
                site_name = f"YouTube Search: '{clean_search}'"
            else:
                url = "https://www.youtube.com"
                site_name = "YouTube"
        # Check known website mapping
        elif clean_target in self.known_websites:
            url = self.known_websites[clean_target]
            site_name = clean_target.title()
        elif clean_target.startswith("http://") or clean_target.startswith("https://"):
            url = clean_target
            site_name = clean_target
        elif re.search(r'\b[a-zA-Z0-9-]+\.[a-zA-Z]{2,}(?::\d+)?(?:/.*)?$', clean_target):
            url = "https://" + clean_target
            site_name = clean_target
        else:
            return {
                "status": "error",
                "url": target,
                "message": f"'{target}' does not represent a valid website URL or domain.",
                "spoken_summary": f"I could not launch '{target}' because it is not a valid website URL."
            }

        try:
            webbrowser.open(url)
            return {
                "status": "success",
                "site_name": site_name,
                "url": url,
                "message": f"Navigating to {url} in default web browser.",
                "spoken_summary": f"Opening {site_name}."
            }
        except Exception as e:
            return {
                "status": "error",
                "url": url,
                "message": f"Failed to launch browser for URL {url}: {e}",
                "spoken_summary": f"Could not launch website {site_name}."
            }

if __name__ == "__main__":
    nav = SystemNavigator()
    print("CHROME RESOLVE TEST:", nav.open_application("chrome"))
    print("NONEXISTENT APP TEST:", nav.open_application("nonexistentapp9999"))
