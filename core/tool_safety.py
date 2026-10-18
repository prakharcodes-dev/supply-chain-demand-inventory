from rich.console import Console
from config.settings import Settings

console = Console()

class ToolSafetyGate:
    """
    JARVIS Tool Execution Safety Layer (Phase 10).
    Enforces safety controls for sensitive or destructive system operations
    (e.g., clearing conversation history database, file deletion, system shutdown).
    Requires explicit verbal or text confirmation before execution.
    """

    def __init__(self):
        self._pending_action = None
        self._pending_params = None

    def requires_confirmation(self, action_name):
        """Checks if action requires user confirmation before execution."""
        return action_name in Settings.REQUIRES_CONFIRMATION_INTENTS

    def request_confirmation(self, action_name, params=None):
        """Registers a pending sensitive action and returns spoken confirmation prompt."""
        self._pending_action = action_name
        self._pending_params = params or {}
        
        if action_name == "clear_history":
            msg = "Are you sure you want to clear the conversation history database? Say 'yes' to confirm or 'no' to cancel."
        elif action_name == "shutdown_pc":
            msg = "Are you sure you want to shut down your computer? Say 'yes' to confirm or 'no' to cancel."
        elif action_name == "delete_file":
            msg = f"Are you sure you want to delete the file '{params.get('target', '')}'? Say 'yes' to confirm or 'no' to cancel."
        else:
            msg = f"Are you sure you want to perform {action_name}? Say 'yes' to confirm or 'no' to cancel."

        console.print(f"[bold yellow][⚠️ SAFETY GATE] Confirmation required for '{action_name}'.[/bold yellow]")
        return msg

    def has_pending_confirmation(self):
        """Returns True if safety gate is waiting for confirmation."""
        return self._pending_action is not None

    def evaluate_confirmation(self, user_response):
        """
        Evaluates user confirmation input ('yes'/'confirm' vs 'no'/'cancel').
        Returns (confirmed_boolean, pending_action_name, pending_params).
        """
        if not self._pending_action:
            return False, None, None

        resp = user_response.lower().strip().rstrip(".!?").replace(",", "")
        action = self._pending_action
        params = self._pending_params

        # Do not mistake ordinary words containing "y" for explicit approval.
        approved = {"yes", "y", "yes please", "confirm", "do it", "do that", "go ahead", "proceed", "okay", "ok", "sure"}
        declined = {"no", "n", "no thanks", "cancel", "cancel that", "stop", "don't", "dont", "don't do it", "nope"}
        if resp not in approved and resp not in declined:
            return None, action, params

        # Clear state
        self._pending_action = None
        self._pending_params = None

        if resp in approved:
            console.print(f"[bold green][✓ SAFETY GATE] Confirmation GRANTED for '{action}'. Executing...[/bold green]")
            return True, action, params
        else:
            console.print(f"[bold red][X SAFETY GATE] Confirmation CANCELLED for '{action}'. Aborting...[/bold red]")
            return False, action, params

    def clear_pending_confirmation(self):
        """Cancels an outstanding confirmation without executing its action."""
        self._pending_action = None
        self._pending_params = None

if __name__ == "__main__":
    gate = ToolSafetyGate()
    print("Requires confirmation:", gate.requires_confirmation("clear_history"))
    prompt = gate.request_confirmation("clear_history")
    print("Prompt:", prompt)
    print("Evaluate 'yes':", gate.evaluate_confirmation("yes"))
