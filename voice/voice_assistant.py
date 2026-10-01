import time
import threading
from core.console_io import console, safe_console_print, is_user_actively_typing
from config.settings import Settings
from voice.state_manager import StateManager, VoiceState
from voice.vad import VoiceActivityDetector
from voice.speech_to_text import SpeechToTextEngine
from voice.text_to_speech import TextToSpeechEngine
from voice.wake_word import WakeWordDetector
from core.response_manager import ResponseManager
from core.nlp_router import NLPRouter
from core.tool_safety import ToolSafetyGate

class VoiceAssistant:
    """
    High-Level Voice Assistant Controller for JARVIS (Phase 1 - 17 Architecture).
    Features:
    - 8-State Voice Machine (IDLE, WAITING_FOR_WAKE, LISTENING, PROCESSING, EXECUTING, SPEAKING, CONVERSATION, INTERRUPTED, ERROR).
    - Active Conversational Window (8s follow-up listening without wake word).
    - Faster-Whisper GPU STT on NVIDIA RTX 3050.
    - Interruptible TTS with Barge-In cancellation.
    - NLP Intent Classification & Tool Execution Safety Gates.
    - Performance & Latency Metrics Tracking.
    """

    def __init__(self, command_callback=None):
        self.command_callback = command_callback
        self.state_manager = StateManager(VoiceState.IDLE)
        self.vad = VoiceActivityDetector()
        self.stt = SpeechToTextEngine()
        self.tts = TextToSpeechEngine()
        self.wake_word = WakeWordDetector()
        self.safety_gate = ToolSafetyGate()
        
        self.running = False
        self._cancel_event = threading.Event()
        self._assistant_thread = None
        self._last_interaction_time = 0

    def check_hardware(self):
        """Checks microphone and GPU STT hardware readiness."""
        has_mic = self.vad.sample_rate is not None
        device, compute = self.stt._determine_device_and_compute()
        return {
            "has_microphone": has_mic,
            "stt_device": device,
            "stt_compute": compute,
            "tts_engine": self.tts.engine_type,
            "microphones": self.vad.list_microphones()
        }

    def start_pipeline(self):
        """Starts background hands-free voice assistant thread."""
        if self.running:
            return
        
        self.running = True
        self._cancel_event.clear()
        self.state_manager.transition_to(VoiceState.WAITING_FOR_WAKE, reason="Voice pipeline initialized")
        self._assistant_thread = threading.Thread(target=self._run_loop, daemon=True)
        self._assistant_thread.start()
        console.print("[bold green][+] JARVIS Advanced Voice Pipeline Started.[/bold green]")

    def start_listening(self):
        """Alias for start_pipeline."""
        return self.start_pipeline()

    def stop_pipeline(self):
        """Stops voice assistant thread and silences TTS."""
        self.running = False
        self._cancel_event.set()
        self.tts.stop_speaking()
        self.wake_word.stop_listening()
        self.state_manager.force_reset()
        console.print("[bold yellow][*] JARVIS Voice Pipeline Stopped.[/bold yellow]")

    def stop_listening(self):
        """Alias for stop_pipeline."""
        return self.stop_pipeline()

    def interrupt_speech(self):
        """Interrupts ongoing TTS playback and returns state to LISTENING or WAITING_FOR_WAKE."""
        if self.state_manager.is_speaking():
            self.tts.stop_speaking()
            self.state_manager.transition_to(VoiceState.INTERRUPTED, reason="User barge-in interrupt")
            self.state_manager.transition_to(VoiceState.WAITING_FOR_WAKE)

    def _run_loop(self):
        """Continuous background execution loop enforcing 8-State Machine transitions."""
        while self.running:
            try:
                curr_state = self.state_manager.current_state

                # 1. WAITING_FOR_WAKE / CONVERSATION MODE
                if curr_state in [VoiceState.WAITING_FOR_WAKE, VoiceState.CONVERSATION]:
                    # Check active conversational follow-up window (8 seconds)
                    in_convo = False
                    if Settings.CONVERSATIONAL_WINDOW_ENABLED and self._last_interaction_time > 0:
                        elapsed_convo = time.time() - self._last_interaction_time
                        if elapsed_convo < Settings.CONVERSATIONAL_WINDOW_TIMEOUT:
                            in_convo = True

                    if not in_convo:
                        if curr_state == VoiceState.CONVERSATION:
                            self.state_manager.transition_to(VoiceState.WAITING_FOR_WAKE, reason="Conversational window expired")

                        # Low-power wake word detection
                        detected = self.wake_word.listen_for_wake_word(timeout=1.0)
                        if not detected or not self.running:
                            continue

                    # Wake word triggered or active conversational follow-up window
                    self.state_manager.transition_to(VoiceState.LISTENING, reason="Wake word or Active Conversational Window")

                # 2. LISTENING MODE (Adaptive VAD & Intrasentence Pause Detection)
                elif curr_state == VoiceState.LISTENING:
                    wav_io, err = self.vad.record_until_silence(cancel_event=self._cancel_event)
                    
                    if not self.running or self._cancel_event.is_set():
                        self.state_manager.transition_to(VoiceState.WAITING_FOR_WAKE)
                        continue

                    if err or not wav_io:
                        # Return to WAITING_FOR_WAKE cleanly on silent timeout
                        self.state_manager.transition_to(VoiceState.WAITING_FOR_WAKE, reason="No speech captured")
                        continue

                    # 3. PROCESSING MODE (Faster-Whisper CUDA GPU STT)
                    self.state_manager.transition_to(VoiceState.PROCESSING, reason="Audio buffer captured")
                    
                    text, stt_err = self.stt.transcribe_audio(wav_io)
                    if stt_err or not text:
                        self.state_manager.transition_to(VoiceState.WAITING_FOR_WAKE, reason="STT error or empty transcription")
                        continue

                    if is_user_actively_typing():
                        self.state_manager.transition_to(VoiceState.WAITING_FOR_WAKE, reason="Yielded to active CLI input")
                        continue

                    # 4. EXECUTING MODE (NLP Intent Classifier & Tool Execution Safety Gate)
                    self.state_manager.transition_to(VoiceState.EXECUTING, reason=f"Transcribed: '{text}'")
                    
                    response_text = None
                    if self.command_callback:
                        response_text = self.command_callback(text)

                    # 5. SPEAKING MODE (Interruptible TTS)
                    if response_text and self.running:
                        self.state_manager.transition_to(VoiceState.SPEAKING, reason="Synthesizing response")
                        self.tts.speak(response_text)

                    # 6. CONVERSATION MODE (Activate 8s follow-up window)
                    self._last_interaction_time = time.time()
                    self.state_manager.transition_to(VoiceState.CONVERSATION, reason="Command completed, active follow-up enabled")

                else:
                    time.sleep(0.1)

            except Exception as e:
                console.print(f"[bold red][!] Voice Loop Error: {e}[/bold red]")
                self.state_manager.transition_to(VoiceState.ERROR, reason=str(e))
                time.sleep(1.0)
                self.state_manager.transition_to(VoiceState.WAITING_FOR_WAKE)

if __name__ == "__main__":
    va = VoiceAssistant()
    print("Voice Assistant Hardware:", va.check_hardware())
