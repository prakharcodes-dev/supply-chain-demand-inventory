import os
import sys
import re
import shutil
import winreg
import subprocess
import webbrowser
import urllib.parse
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

        # Extract keyword app matching for phrases like "chrome for me" or "my browser"
        clean_name = raw_clean
        if "chrome" in raw_clean or "browser" in raw_clean:
            clean_name = "chrome"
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
                    "spoken_summary": f"Could not launch {app_name}."
                }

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
                    "spoken_summary": f"Could not launch {app_name}."
                }

        # If executable cannot be resolved, return clear error WITHOUT false success
        return {
            "status": "error",
            "app_name": app_name,
            "message": f"Application '{app_name}' was not found on your system.",
            "spoken_summary": f"I could not find application '{app_name}' on your computer."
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
        Defaults to current directory or home directory if root_dir not specified.
        """
        query_clean = str(query).strip().lower()
        if not query_clean:
            return {"status": "error", "message": "Search query cannot be empty.", "matches": [], "spoken_summary": "Please specify a file name to search for."}

        if not root_dir or not os.path.exists(root_dir):
            search_roots = [os.getcwd(), self.user_dir]
        else:
            search_roots = [root_dir]

        matches = []
        skip_dirs = {"$Recycle.Bin", "System Volume Information", "Windows", ".git", "__pycache__", "node_modules", ".venv"}

        for s_root in search_roots:
            if not os.path.exists(s_root):
                continue
            for root, dirs, files in os.walk(s_root):
                dirs[:] = [d for d in dirs if d not in skip_dirs and not d.startswith(".")]

                for f in files:
                    if query_clean in f.lower():
                        full_p = os.path.join(root, f)
                        try:
                            size_kb = round(os.path.getsize(full_p) / 1024, 1)
                        except Exception:
                            size_kb = 0
                        matches.append({
                            "name": f,
                            "path": full_p,
                            "size_kb": size_kb
                        })
                        if len(matches) >= limit:
                            break
                if len(matches) >= limit:
                    break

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
