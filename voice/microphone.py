import io
import wave
import time
import numpy as np
from rich.console import Console
from config.settings import Settings

try:
    import sounddevice as sd
    HAS_SOUNDDEVICE = True
except ImportError:
    HAS_SOUNDDEVICE = False

console = Console()

class MicrophoneManager:
    """
    Isolated Raw Microphone Input Module for JARVIS.
    Features:
    - Multi-device enumeration and explicit device index override support.
    - Uses the configured device, or the OS/PortAudio default when none is configured.
    - Explicit device index override support.
    - Robust stereo-to-mono downmixing and int16 PCM normalization.
    - Comprehensive empirical signal diagnostics: Dtype, Shape, Min, Max, Mean, Std, RMS, Peak, First 10 numeric samples.
    - Save WAV BytesIO stream for STT consumption.
    - Strict stream cleanup preventing zombie resources.
    """

    def __init__(self, sample_rate=None, device_index=None):
        self.sample_rate = sample_rate or Settings.SAMPLE_RATE
        self.device_index = device_index if device_index is not None else Settings.MICROPHONE_DEVICE_INDEX

    @classmethod
    def list_devices(cls):
        """Detects and returns all available audio input devices."""
        if not HAS_SOUNDDEVICE:
            return []
        try:
            devices = sd.query_devices()
            input_devs = []
            default_in_idx = sd.default.device[0]
            for idx, dev in enumerate(devices):
                if dev.get('max_input_channels', 0) > 0:
                    input_devs.append({
                        "index": idx,
                        "name": dev.get('name', f"Microphone #{idx}"),
                        "channels": dev.get('max_input_channels', 1),
                        "default_samplerate": int(dev.get('default_samplerate', 16000)),
                        "is_default": (idx == default_in_idx)
                    })
            return input_devs
        except Exception:
            return []

    @classmethod
    def get_best_input_device(cls):
        """
        Identifies and returns the best real physical input microphone device,
        prioritizing physical hardware microphones over virtual webcam drivers.
        """
        mics = cls.list_devices()
        if not mics:
            return None

        # Virtual driver keywords to demote if unconfigured
        virtual_keywords = ["iriun", "virtual", "camo", "droidcam", "obs", "steam"]

        # First preference: Any physical hardware microphone (Intel, Realtek, Microphone Array)
        hardware_mic = next((m for m in mics if any(hw in m["name"].lower() for hw in ["intel", "realtek", "array", "microphone array", "mic input"]) and not any(vk in m["name"].lower() for vk in virtual_keywords)), None)
        if hardware_mic:
            return hardware_mic

        # Second preference: Physical hardware microphone marked default if not a virtual driver
        default_mic = next((m for m in mics if m["is_default"]), None)
        if default_mic:
            name_lower = default_mic["name"].lower()
            if not any(vk in name_lower for vk in virtual_keywords):
                return default_mic

        # Fallback to non-virtual mic if available
        non_virtual = [m for m in mics if not any(vk in m["name"].lower() for vk in virtual_keywords)]
        if non_virtual:
            return non_virtual[0]

        return default_mic or mics[0]

    def calculate_rms_energy(self, audio_data):
        """Calculates normalized RMS energy level of PCM int16 array."""
        if audio_data is None or len(audio_data) == 0:
            return 0.0
        float_data = audio_data.astype(np.float32) / 32768.0
        return float(np.sqrt(np.mean(float_data ** 2)))

    def calculate_diagnostics(self, raw_audio):
        """
        Calculates detailed empirical PCM audio metrics from numpy array:
        Dtype, Shape, Min, Max, Mean, Std, Peak, RMS, First 10 samples, and Signal Validity.
        """
        if raw_audio is None or raw_audio.size == 0:
            return {
                "dtype": "None",
                "shape": (0, 0),
                "min": 0,
                "max": 0,
                "mean": 0.0,
                "std": 0.0,
                "peak": 0,
                "rms": 0.0,
                "first_10": [],
                "valid": False
            }

        # Flatten multi-channel stereo if needed
        if raw_audio.ndim > 1:
            pcm = raw_audio.mean(axis=1).astype(np.int16)
        else:
            pcm = raw_audio.astype(np.int16)

        audio_float = pcm.astype(np.float32)
        min_val = int(np.min(pcm))
        max_val = int(np.max(pcm))
        mean_val = float(np.mean(np.abs(audio_float)))
        std_val = float(np.std(audio_float))
        peak_val = int(np.max(np.abs(pcm)))
        
        normalized_float = audio_float / 32768.0
        rms_val = float(np.sqrt(np.mean(normalized_float ** 2)))
        first_10 = pcm[:10].tolist()

        # Audio is valid if peak amplitude is at least 300 and RMS energy >= 0.0005
        is_valid = (peak_val >= 300 and rms_val >= 0.0005)

        return {
            "dtype": str(pcm.dtype),
            "shape": raw_audio.shape,
            "min": min_val,
            "max": max_val,
            "mean": round(mean_val, 2),
            "std": round(std_val, 2),
            "peak": peak_val,
            "rms": round(rms_val, 6),
            "first_10": first_10,
            "valid": is_valid
        }

    def record_seconds(self, duration, sample_rate=None, device_index=None):
        """
        Captures raw microphone audio for specified duration (seconds).
        Returns (audio_pcm_int16, metadata_dict).
        """
        if not HAS_SOUNDDEVICE:
            return None, {"error": "sounddevice package unavailable", "valid": False}

        sr = sample_rate or self.sample_rate
        target_dev_idx = device_index if device_index is not None else self.device_index
        
        if target_dev_idx is None:
            default_device = sd.default.device[0] if HAS_SOUNDDEVICE else None
            dev_idx = default_device if default_device is not None and default_device >= 0 else None
            devices = self.list_devices()
            matched = next((m for m in devices if m["index"] == dev_idx), None)
            # Demote dead/unconnected virtual webcam microphones (e.g. Iriun, Camo, DroidCam) to best hardware mic
            if matched and any(vk in matched["name"].lower() for vk in ["iriun", "virtual", "camo", "droidcam", "obs"]):
                best = self.get_best_input_device()
                if best:
                    dev_idx = best["index"]
                    matched = best
            dev_name = matched["name"] if matched else "Default Microphone"
            max_ch = matched.get("channels", 1) if matched else 1
        else:
            dev_idx = target_dev_idx
            devices = self.list_devices()
            matched = next((m for m in devices if m["index"] == dev_idx), None)
            dev_name = matched["name"] if matched else f"Device #{dev_idx}"
            max_ch = matched.get("channels", 1) if matched else 1
            dev_idx = target_dev_idx
            devices = self.list_devices()
            matched = next((m for m in devices if m["index"] == dev_idx), None)
            dev_name = matched["name"] if matched else f"Device #{dev_idx}"
            max_ch = matched.get("channels", 1) if matched else 1

        rec_channels = 1 if max_ch == 1 else 2
        num_samples = int(duration * sr)
        start_time = time.time()

        try:
            rec_args = {
                "frames": num_samples,
                "samplerate": sr,
                "channels": rec_channels,
                "dtype": 'int16'
            }
            if dev_idx is not None:
                rec_args["device"] = dev_idx

            # Record raw audio from sounddevice
            raw_audio = sd.rec(**rec_args)
            sd.wait()  # Wait for recording completion

            elapsed = round(time.time() - start_time, 2)
            
            # Stereo to Mono downmixing if recorded multi-channel
            if raw_audio.ndim > 1 and raw_audio.shape[1] > 1:
                audio_pcm = raw_audio.mean(axis=1).astype(np.int16)
            else:
                audio_pcm = raw_audio.flatten().astype(np.int16)

            diag = self.calculate_diagnostics(raw_audio)

            metadata = {
                "microphone_initialized": True,
                "device_index": dev_idx,
                "input_device": dev_name,
                "sample_rate": sr,
                "channels": rec_channels,
                "recording_started": True,
                "frames_captured": len(audio_pcm),
                "duration_seconds": elapsed,
                "dtype": diag["dtype"],
                "shape": diag["shape"],
                "min": diag["min"],
                "max": diag["max"],
                "mean": diag["mean"],
                "std": diag["std"],
                "peak": diag["peak"],
                "rms": diag["rms"],
                "first_10": diag["first_10"],
                "recording_stopped": True,
                "valid": diag["valid"]
            }

            return audio_pcm, metadata

        except Exception as e:
            return None, {
                "microphone_initialized": False,
                "device_index": dev_idx,
                "input_device": dev_name,
                "sample_rate": sr,
                "channels": rec_channels,
                "recording_started": False,
                "frames_captured": 0,
                "duration_seconds": 0.0,
                "dtype": "None",
                "shape": (0, 0),
                "min": 0,
                "max": 0,
                "mean": 0.0,
                "std": 0.0,
                "peak": 0,
                "rms": 0.0,
                "first_10": [],
                "recording_stopped": True,
                "valid": False,
                "error": str(e)
            }

    @classmethod
    def save_to_wav(cls, audio_pcm, sample_rate=16000, filename=None):
        """Converts raw PCM int16 numpy array into a WAV stream or file."""
        if audio_pcm is None or len(audio_pcm) == 0:
            return None

        if filename:
            with wave.open(filename, 'wb') as wf:
                wf.setnchannels(1)
                wf.setsampwidth(2)
                wf.setframerate(sample_rate)
                wf.writeframes(audio_pcm.tobytes())
            return filename

        wav_io = io.BytesIO()
        with wave.open(wav_io, 'wb') as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(sample_rate)
            wf.writeframes(audio_pcm.tobytes())
        wav_io.seek(0)
        return wav_io

if __name__ == "__main__":
    mm = MicrophoneManager()
    print("Best Input Device:", mm.get_best_input_device())
    print("Available Input Devices:", mm.list_devices())
