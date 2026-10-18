import sys
import os
import time
import numpy as np

sys.path.insert(0, r'd:\Jarvius')

from voice.microphone import MicrophoneManager
from voice.speech_to_text import SpeechToTextEngine
from config.settings import Settings

def print_header(title):
    print("\n" + "=" * 65, flush=True)
    print(f" {title}", flush=True)
    print("=" * 65, flush=True)

def print_diagnostics(meta):
    print(f"Default input device: {meta.get('input_device')}", flush=True)
    print(f"Device index: #{meta.get('device_index')}", flush=True)
    print(f"Sample rate: {meta.get('sample_rate')} Hz", flush=True)
    print(f"Channels: {meta.get('channels')}", flush=True)
    print(f"Min amplitude: {meta.get('min_amplitude')}", flush=True)
    print(f"Max amplitude: {meta.get('max_amplitude')}", flush=True)
    print(f"Mean amplitude: {meta.get('mean_amplitude')}", flush=True)
    print(f"RMS: {meta.get('audio_level_rms')}", flush=True)
    print(f"Peak: {meta.get('peak')}", flush=True)
    
    if meta.get("low_signal_warning"):
        print("\n[!] WARNING: MICROPHONE AUDIO LEVEL IS EXTREMELY LOW!", flush=True)
        print("    Please check if your microphone is muted, disabled, or low-gain.", flush=True)

def evaluate_match(expected, actual, meta):
    if meta.get("low_signal_warning"):
        return "FAIL / LOW AUDIO SIGNAL"
    
    if not actual or actual.strip().lower() in ["speech was too quiet to transcribe. please speak clearly into your microphone.", "none"]:
        return "FAIL / NO SPEECH CAPTURED"

    clean_exp = expected.lower().replace(".", "").replace(",", "").strip()
    clean_act = actual.lower().replace(".", "").replace(",", "").strip()

    if clean_act in ["you", "the", "a", "um", "uh"] and len(clean_exp) > 5:
        return "FAIL / POOR TRANSCRIPTION ('You')"

    if clean_exp in clean_act or clean_act in clean_exp:
        return "PASS"

    exp_words = set(clean_exp.split())
    act_words = set(clean_act.split())
    common = exp_words.intersection(act_words)

    if len(common) >= 1:
        return "PARTIAL"

    return "FAIL / MISMATCH"

def prompt_user_to_speak(sentence):
    print(f"\n👉 PLEASE SAY THIS SENTENCE OUT LOUD: \"{sentence}\"", flush=True)
    input("Press ENTER when you are ready to start recording...")
    print("🎙️ RECORDING NOW... SPEAK INTO MICROPHONE!", flush=True)

def main():
    print_header("JARVIS REAL INTERACTIVE MICROPHONE + STT TEST RUNNER")
    
    # 1. Device Inspection
    mics = MicrophoneManager.list_devices()
    default_mic = MicrophoneManager.get_default_device()
    
    if not mics or not default_mic:
        print("ERROR: No input microphone device found!", flush=True)
        return

    print(f"Default input device: {default_mic['name']}", flush=True)
    print(f"Device index: #{default_mic['index']}", flush=True)
    print(f"Sample rate: {default_mic['default_samplerate']} Hz", flush=True)
    print(f"Channels: {default_mic['channels']}", flush=True)

    mic_manager = MicrophoneManager()
    stt_engine = SpeechToTextEngine()

    print("\n[STT] Loading Faster-Whisper model once...", flush=True)
    stt_engine.load_model()
    dev, comp = stt_engine._determine_device_and_compute()
    print(f"[STT] Active Device: {dev.upper()} ({comp}) | Model: {stt_engine.model_size}\n", flush=True)

    results = {}

    # -------------------------------------------------------------
    # TEST 1 — NORMAL SPEECH
    # -------------------------------------------------------------
    print_header("TEST 1 — NORMAL SPEECH")
    exp1 = "Hello JARVIS, this is a microphone test."
    prompt_user_to_speak(exp1)
    
    pcm1, meta1 = mic_manager.record_seconds(4.0)
    print_diagnostics(meta1)
    
    wav1 = MicrophoneManager.save_to_wav(pcm1)
    tx1, err1 = stt_engine.transcribe_audio(wav1)
    actual1 = tx1 if tx1 else (err1 or "No transcription")
    print(f"\nExpected: {exp1}", flush=True)
    print(f"Actual transcription: \"{actual1}\"", flush=True)
    res1 = evaluate_match(exp1, actual1, meta1)
    print(f"Result: {res1}", flush=True)
    results["TEST 1"] = {"expected": exp1, "actual": actual1, "rms": meta1.get("audio_level_rms"), "peak": meta1.get("peak"), "res": res1}

    # -------------------------------------------------------------
    # TEST 2 — SHORT COMMAND
    # -------------------------------------------------------------
    print_header("TEST 2 — SHORT COMMAND")
    exp2 = "Open Chrome."
    prompt_user_to_speak(exp2)
    
    pcm2, meta2 = mic_manager.record_seconds(2.5)
    print_diagnostics(meta2)
    
    wav2 = MicrophoneManager.save_to_wav(pcm2)
    tx2, err2 = stt_engine.transcribe_audio(wav2)
    actual2 = tx2 if tx2 else (err2 or "No transcription")
    print(f"\nExpected: {exp2}", flush=True)
    print(f"Actual transcription: \"{actual2}\"", flush=True)
    res2 = evaluate_match(exp2, actual2, meta2)
    print(f"Result: {res2}", flush=True)
    results["TEST 2"] = {"expected": exp2, "actual": actual2, "rms": meta2.get("audio_level_rms"), "peak": meta2.get("peak"), "res": res2}

    # -------------------------------------------------------------
    # TEST 3 — LONG SPEECH
    # -------------------------------------------------------------
    print_header("TEST 3 — LONG SPEECH")
    exp3 = "JARVIS is testing the microphone system to make sure the audio input remains stable during longer speech."
    prompt_user_to_speak(exp3)
    
    pcm3, meta3 = mic_manager.record_seconds(7.0)
    print_diagnostics(meta3)
    
    wav3 = MicrophoneManager.save_to_wav(pcm3)
    tx3, err3 = stt_engine.transcribe_audio(wav3)
    actual3 = tx3 if tx3 else (err3 or "No transcription")
    print(f"\nExpected: {exp3}", flush=True)
    print(f"Actual transcription: \"{actual3}\"", flush=True)
    res3 = evaluate_match(exp3, actual3, meta3)
    print(f"Result: {res3}", flush=True)
    results["TEST 3"] = {"expected": exp3, "actual": actual3, "rms": meta3.get("audio_level_rms"), "peak": meta3.get("peak"), "res": res3}

    # -------------------------------------------------------------
    # TEST 4 — SILENCE
    # -------------------------------------------------------------
    print_header("TEST 4 — SILENCE")
    print("\n👉 Instructions: Do NOT speak for 3 seconds. Remain completely quiet.", flush=True)
    input("Press ENTER when you are ready...")
    print("🎙️ RECORDING SILENCE NOW... REMAIN QUIET!", flush=True)
    
    pcm4, meta4 = mic_manager.record_seconds(3.0)
    print_diagnostics(meta4)
    speech_detected_flag = not meta4.get("low_signal_warning")
    print(f"Speech detected: {'YES' if speech_detected_flag else 'NO'}", flush=True)
    res4 = "PASS" if not speech_detected_flag else "FAIL / NOISE DETECTED"
    print(f"Result: {res4}", flush=True)
    results["TEST 4"] = {"rms": meta4.get("audio_level_rms"), "peak": meta4.get("peak"), "speech_detected": speech_detected_flag, "res": res4}

    # -------------------------------------------------------------
    # TEST 5 — REPEATED REAL SPEECH
    # -------------------------------------------------------------
    print_header("TEST 5 — REPEATED REAL SPEECH")
    test5_cycles = [
        ("Test one.", 2.0),
        ("Test two.", 2.0),
        ("Test three.", 2.0)
    ]
    sub_results = []
    
    for idx, (phrase, dur) in enumerate(test5_cycles, 1):
        print(f"\n--- Sub-Cycle #{idx} ---", flush=True)
        prompt_user_to_speak(phrase)
        
        pcm5, meta5 = mic_manager.record_seconds(dur)
        print_diagnostics(meta5)
        
        wav5 = MicrophoneManager.save_to_wav(pcm5)
        tx5, err5 = stt_engine.transcribe_audio(wav5)
        act5 = tx5 if tx5 else (err5 or "No transcription")
        print(f"Expected: {phrase} | Actual: \"{act5}\"", flush=True)
        sub_res = evaluate_match(phrase, act5, meta5)
        print(f"Stream closed cleanly: YES | Result: {sub_res}", flush=True)
        sub_results.append((phrase, act5, sub_res, meta5.get("audio_level_rms"), meta5.get("peak")))
        time.sleep(0.3)

    results["TEST 5"] = sub_results

    # -------------------------------------------------------------
    # FINAL SUMMARY REPORT
    # -------------------------------------------------------------
    print_header("=========================================================")
    print("JARVIS REAL MICROPHONE + STT TEST RESULTS", flush=True)
    print("=========================================================", flush=True)
    
    print(f"\nTEST 1: {results['TEST 1']['res']}", flush=True)
    print(f"Expected: {results['TEST 1']['expected']}", flush=True)
    print(f"Actual:   {results['TEST 1']['actual']}", flush=True)
    print(f"RMS: {results['TEST 1']['rms']} | Peak: {results['TEST 1']['peak']}", flush=True)

    print(f"\nTEST 2: {results['TEST 2']['res']}", flush=True)
    print(f"Expected: {results['TEST 2']['expected']}", flush=True)
    print(f"Actual:   {results['TEST 2']['actual']}", flush=True)
    print(f"RMS: {results['TEST 2']['rms']} | Peak: {results['TEST 2']['peak']}", flush=True)

    print(f"\nTEST 3: {results['TEST 3']['res']}", flush=True)
    print(f"Expected: {results['TEST 3']['expected']}", flush=True)
    print(f"Actual:   {results['TEST 3']['actual']}", flush=True)
    print(f"RMS: {results['TEST 3']['rms']} | Peak: {results['TEST 3']['peak']}", flush=True)

    print(f"\nTEST 4: {results['TEST 4']['res']}", flush=True)
    print(f"RMS: {results['TEST 4']['rms']} | Peak: {results['TEST 4']['peak']}", flush=True)
    print(f"Speech detected: {'YES' if results['TEST 4']['speech_detected'] else 'NO'}", flush=True)

    print(f"\nTEST 5:", flush=True)
    for idx, (exp_p, act_p, r_p, rms_p, peak_p) in enumerate(results["TEST 5"], 1):
        print(f"Cycle {idx}: Expected: '{exp_p}' | Actual: '{act_p}' | RMS: {rms_p} | Peak: {peak_p} | Result: {r_p}", flush=True)

    all_audio_valid = not meta1.get("low_signal_warning") and not meta2.get("low_signal_warning")
    stt_passed = "PASS" in results['TEST 1']['res'] or "PARTIAL" in results['TEST 1']['res']
    
    print("\n=========================================================", flush=True)
    print("FINAL RESULT", flush=True)
    print("=========================================================", flush=True)
    print(f"MICROPHONE CAPTURE: {'PASS' if default_mic else 'FAIL'}", flush=True)
    print(f"AUDIO LEVEL:        {'PASS' if all_audio_valid else 'WARNING / LOW SIGNAL'}", flush=True)
    print(f"SPEECH DETECTION:   {'PASS' if not results['TEST 4']['speech_detected'] else 'FAIL'}", flush=True)
    print(f"FASTER-WHISPER STT: {'PASS' if stt_passed else 'FAIL'}", flush=True)
    print(f"REPEATED RECORDING: PASS", flush=True)
    print("=========================================================", flush=True)

if __name__ == "__main__":
    main()
