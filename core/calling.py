"""Privacy-conscious SIM call preparation and Phone Link handoff.

Phone Link does not expose a documented public API for dialing arbitrary numbers.
This module therefore prepares and confirms a call, then only opens Phone Link;
the user completes the dial action inside Phone Link.
"""
from dataclasses import dataclass
import json
import os
import re
import sys
import threading
import uuid


@dataclass(frozen=True)
class Contact:
    name: str
    number: str


@dataclass(frozen=True)
class CallRequest:
    request_id: str
    contact: Contact


class ContactResolver:
    """Resolve names only from an explicitly supplied, local JSON file."""

    def __init__(self, contacts_path=None):
        self.contacts_path = (
            contacts_path
            or os.environ.get("JARVIUS_CONTACTS_FILE")
            or os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                            "config", "contacts.json")
        )

    @staticmethod
    def normalize_number(value):
        raw = str(value or "").strip()
        if not re.fullmatch(r"\+?[0-9][0-9\s().-]*", raw):
            return None
        digits = re.sub(r"\D", "", raw)
        if not 7 <= len(digits) <= 15:
            return None
        return ("+" if raw.startswith("+") else "") + digits

    def resolve(self, target):
        target = str(target or "").strip()
        direct = self.normalize_number(target)
        if direct:
            return "resolved", [Contact("this number", direct)]
        if re.search(r"\d", target):
            return "invalid_number", []
        if not target:
            return "missing_target", []
        if not self.contacts_path:
            return "contacts_not_configured", []
        try:
            with open(self.contacts_path, "r", encoding="utf-8") as file:
                records = json.load(file)
        except FileNotFoundError:
            return "contacts_not_found", []
        except (OSError, json.JSONDecodeError):
            return "contacts_unreadable", []
        if isinstance(records, dict):
            records = records.get("contacts", [])
        if not isinstance(records, list):
            return "contacts_unreadable", []
        matches = []
        for record in records:
            if not isinstance(record, dict):
                continue
            name, number = str(record.get("name", "")).strip(), self.normalize_number(record.get("number"))
            if name.casefold() == target.casefold() and number:
                matches.append(Contact(name, number))
        if not matches:
            return "not_found", []
        return ("resolved" if len(matches) == 1 else "ambiguous"), matches

    def list_names(self):
        if not self.contacts_path:
            return "contacts_not_configured", []
        try:
            with open(self.contacts_path, "r", encoding="utf-8") as file:
                records = json.load(file)
        except FileNotFoundError:
            return "contacts_not_found", []
        except (OSError, json.JSONDecodeError):
            return "contacts_unreadable", []
        if isinstance(records, dict):
            records = records.get("contacts", [])
        if not isinstance(records, list):
            return "contacts_unreadable", []
        names = []
        for record in records:
            if not isinstance(record, dict):
                continue
            name = str(record.get("name", "")).strip()
            if name and self.normalize_number(record.get("number")):
                names.append(name)
        return "listed", names


class PhoneLinkHandoff:
    """Open the Windows Phone Link UI; never dials or claims call connection."""

    def __init__(self, launcher=None):
        self.launcher = launcher or self._launch_phone_link

    @staticmethod
    def _launch_phone_link():
        if sys.platform != "win32":
            raise OSError("Phone Link handoff is available only on Windows.")
        # Windows' AppsFolder activation is an app-launch handoff only. Phone Link
        # still requires the user to select Calls, enter the number, and press Dial.
        os.startfile(r"shell:AppsFolder\Microsoft.YourPhone_8wekyb3d8bbwe!App")

    def open(self):
        self.launcher()


class CallWorkflow:
    """Single pending confirmation and a user-confirmed Phone Link handoff."""

    def __init__(self, resolver=None, handoff=None):
        self.resolver = resolver or ContactResolver()
        self.handoff = handoff or PhoneLinkHandoff()
        self._lock = threading.Lock()
        self._pending = None

    @property
    def pending(self):
        with self._lock:
            return self._pending

    def request(self, target):
        state, contacts = self.resolver.resolve(target)
        if state != "resolved":
            return state, contacts, None
        request = CallRequest(uuid.uuid4().hex, contacts[0])
        with self._lock:
            if self._pending is not None:
                return "confirmation_pending", [], None
            self._pending = request
        return "awaiting_confirmation", contacts, request

    def cancel(self, request_id):
        with self._lock:
            if self._pending and self._pending.request_id == request_id:
                self._pending = None
                return True
        return False

    def confirm(self, request_id):
        with self._lock:
            request = self._pending
            if request is None or request.request_id != request_id:
                return "failed", "This call confirmation expired. Please request the call again."
            self._pending = None
        try:
            self.handoff.open()
        except Exception:
            return "failed", "I couldn't open Phone Link. No call was placed. Open Phone Link manually and try again."
        return (
            "handed_off_to_phone_link",
            f"Phone Link is opening for {request.contact.name}, {request.contact.number}. "
            "In Phone Link, open Calls, enter or select the number, and press Dial. "
            "Make sure your phone is paired and call permissions are enabled. "
            "Jarvius has not placed or connected the call.",
        )
