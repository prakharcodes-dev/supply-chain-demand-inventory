import os
import sys
import subprocess
import webbrowser
import glob
from rich.console import Console

console = Console()

class SystemNavigator:
    """
    JARVIUS System Navigation & Explorer Engine.
    Handles:
    - Opening Windows applications
    - Opening user folders (Downloads, Documents, Desktop, etc.) and custom paths
    - Opening specific drive roots (C:, D:, E:)
    - Fast local file and directory search across the filesystem
    - Launching websites and web search shortcuts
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
            "vs code": "code",
            "vscode": "code",
            "code": "code",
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
    # 1. APPLICATION LAUNCHER
    # -------------------------------------------------------------
    def open_application(self, app_name):
        """Launches a desktop application by name."""
        clean_name = app_name.strip().lower()

        # Check known app registry
        exec_cmd = self.known_apps.get(clean_name)
        if exec_cmd:
            try:
                subprocess.Popen([exec_cmd], shell=True)
                return {
                    "status": "success",
                    "app_name": app_name.title(),
                    "message": f"Successfully launched {app_name.title()}.",
                    "spoken_summary": f"Opening {app_name.title()}."
                }
            except Exception as e:
                return {
                    "status": "error",
                    "app_name": app_name,
                    "message": f"Failed to start executable '{exec_cmd}': {e}",
                    "spoken_summary": f"Could not launch {app_name}."
                }

        # Generic system start attempt
        try:
            os.system(f'start "" "{app_name}"')
            return {
                "status": "success",
                "app_name": app_name.title(),
                "message": f"Issued system command to launch '{app_name}'.",
                "spoken_summary": f"Launching {app_name}."
            }
        except Exception as e:
            return {
                "status": "error",
                "app_name": app_name,
                "message": f"Generic launch error: {e}",
                "spoken_summary": f"Unable to open application {app_name}."
            }

    # -------------------------------------------------------------
    # 2. FILE & FOLDER OPENER
    # -------------------------------------------------------------
    def open_folder_or_file(self, target_path):
        """Opens a folder or file using Windows Explorer or default association."""
        clean_target = target_path.strip().lower()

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
        clean_letter = drive_letter.strip().upper().replace("DRIVE", "").replace(":", "").strip()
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
        query_clean = query.strip().lower()
        if not query_clean:
            return {"status": "error", "message": "Search query cannot be empty.", "matches": [], "spoken_summary": "Please specify a file name to search for."}

        if not root_dir or not os.path.exists(root_dir):
            # Default search roots: current working dir first, then user home directory
            search_roots = [os.getcwd(), self.user_dir]
        else:
            search_roots = [root_dir]

        matches = []
        skip_dirs = {".git", ".venv", "__pycache__", "node_modules", "$Recycle.Bin", "System Volume Information", "AppData"}

        for s_root in search_roots:
            if len(matches) >= limit:
                break
            for root, dirs, files in os.walk(s_root):
                # Exclude hidden/system directories for fast search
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
    # 5. WEBSITE LAUNCHER
    # -------------------------------------------------------------
    def launch_website(self, target):
        """Launches a URL or known website shortcut in default web browser."""
        clean_target = target.strip().lower()

        # Check known website mapping
        if clean_target in self.known_websites:
            url = self.known_websites[clean_target]
            site_name = clean_target.title()
        else:
            url = target.strip()
            if not url.startswith("http://") and not url.startswith("https://"):
                url = "https://" + url
            site_name = target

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
    print("SEARCH FILE TEST:", nav.search_files("jarvius.py"))
    print("OPEN APP TEST:", nav.open_application("notepad"))
