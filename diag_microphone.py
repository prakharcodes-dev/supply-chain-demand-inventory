import sys
import os
import argparse
import time
import io
import numpy as np

sys.path.insert(0, r'd:\Jarvius')

from voice.microphone import MicrophoneManager
from voice.speech_to_text import SpeechToTextEngine

def main():
    parser = argparse.ArgumentParser(description="JARVIS Raw Microphone Diagnostic Tool")
    parser.add_argument("--device", type=int, default=None, help="Explicit input device index (e.g. 8 for Intel Smart Sound, 1 for Iriun)")
    parser.add_argument("--duration", type=float, default=5.0, help="Recording duration in seconds")
    parser.add_argument("--prompt", type=str, default="Hello JARVIS, this is a raw microphone diagnostic test.", help="Expected spoken sentence")
    args = parser.parse_args()

    print("=========================================================", flush=True)
    print("       JARVIS RAW MICROPHONE DIAGNOSTIC TOOL", flush=True)
    print("=========================================================", flush=True)

    mics = MicrophoneManager.list_devices()
    print("\n--- ALL DETECTED AUDIO INPUT DEVICES ---", flush=True)
    for m in mics:
        def_tag = " (DEFAULT)" if m["is_default"] else ""
        print(f"Index #{m['index']}: {m['name']} | Channels: {m['channels']} | SR: {m['default_samplerate']} Hz{def_tag}", flush=True)

    target_idx = args.device
    if target_idx is None:
        best = MicrophoneManager.get_best_input_device()
        target_idx = best["index"] if best else None

    mic = MicrophoneManager(device_index=target_idx)
    target_dev_info = next((m for m in mics if m["index"] == target_idx), None)
    
    dev_name = target_dev_info["name"] if target_dev_info else f"Device #{target_idx}"
    dev_channels = target_dev_info["channels"] if target_dev_info else 1
    dev_sr = 16000

    print(f"\n[+] Selected Target Device: Index #{target_idx} ({dev_name})", flush=True)
    print(f"[>] Expected spoken sentence: \"{args.prompt}\"", flush=True)
    print(f"Recording exactly {args.duration} seconds from Index #{target_idx}...\n", flush=True)

    # 1. Record raw PCM audio
    pcm, meta = mic.record_seconds(args.duration, sample_rate=dev_sr, device_index=target_idx)

    wav_filename = "diag_recording.wav"
    MicrophoneManager.save_to_wav(pcm, sample_rate=dev_sr, filename=wav_filename)
    wav_size = os.path.getsize(wav_filename) if os.path.exists(wav_filename) else 0

    print("\n=========================================================", flush=True)
    print("DEVICE TESTS", flush=True)
    print("=========================================================", flush=True)
    print(f"Device: {meta.get('input_device')}", flush=True)
    print(f"Index: {meta.get('device_index')}", flush=True)
    print(f"Channels: {meta.get('channels')}", flush=True)
    print(f"Sample rate: {meta.get('sample_rate')} Hz", flush=True)
    print(f"Dtype: {meta.get('dtype')}", flush=True)
    print(f"Shape: {meta.get('shape')}", flush=True)
    print(f"RMS: {meta.get('rms')}", flush=True)
    print(f"Peak: {meta.get('peak')}", flush=True)
    print(f"Min: {meta.get('min')}", flush=True)
    print(f"Max: {meta.get('max')}", flush=True)
    print(f"Mean: {meta.get('mean')}", flush=True)
    print(f"Std: {meta.get('std')}", flush=True)
    print(f"First 10 numeric samples: {meta.get('first_10')}", flush=True)
    print(f"Saved WAV file: {wav_filename} ({wav_size} bytes)", flush=True)
    
    is_audio_valid = meta.get("valid", False)
    print(f"Audio valid: {'YES' if is_audio_valid else 'NO'}", flush=True)

    actual_tx = "N/A (Audio signal invalid / silent)"
    stt_result = "FAIL"

    # 2. Feed EXACT SAME WAV file into Faster-Whisper if raw audio signal is valid
    print("\n=========================================================", flush=True)
    print("STT TEST", flush=True)
    print("=========================================================", flush=True)
    print(f"Spoken: \"{args.prompt}\"", flush=True)

    if is_audio_valid:
        print("[STT] Feeding EXACT SAME captured WAV file into Faster-Whisper...", flush=True)
        stt = SpeechToTextEngine()
        stt.load_model()
        
        with open(wav_filename, 'rb') as f:
            wav_data = f.read()
        
        wav_io = io.BytesIO(wav_data)
        tx_text, err = stt.transcribe_audio(wav_io)
        actual_tx = tx_text if tx_text else (err or "No speech recognized")
        print(f"Actual transcription: \"{actual_tx}\"", flush=True)
        
        clean_exp = args.prompt.lower().replace(".", "").replace(",", "").strip()
        clean_act = actual_tx.lower().replace(".", "").replace(",", "").strip()

        if clean_act in ["you", "the", "a", "um", "uh"] and len(clean_exp) > 5:
            stt_result = "FAIL / POOR TRANSCRIPTION ('You')"
        elif clean_exp in clean_act or clean_act in clean_exp:
            stt_result = "PASS"
        elif len(set(clean_exp.split()).intersection(set(clean_act.split()))) >= 1:
            stt_result = "PASS (PARTIAL MATCH)"
        else:
            stt_result = "FAIL"
    else:
        print("Skipping Whisper STT because raw captured audio signal is SILENT / INVALID.", flush=True)
        print(f"Actual transcription: \"{actual_tx}\"", flush=True)
        stt_result = "FAIL"

    print(f"STT result: {stt_result}", flush=True)

    print("\n=========================================================", flush=True)
    print("FINAL:", flush=True)
    print("=========================================================", flush=True)
    print(f"RAW MICROPHONE: {'PASS' if meta.get('microphone_initialized') else 'FAIL'}", flush=True)
    print(f"AUDIO SIGNAL:   {'PASS' if is_audio_valid else 'FAIL'}", flush=True)
    print(f"WHISPER STT:    {'PASS' if 'PASS' in stt_result else 'FAIL'}", flush=True)
    print("=========================================================", flush=True)
    print(f"Strongest Valid Device: Index #{meta.get('device_index')} ({meta.get('input_device')})", flush=True)

if __name__ == "__main__":
    main()
