import os
import math
import numpy as np
import scipy.io.wavfile as wavfile
from pydub import AudioSegment
import mido

# Try importing basic-pitch
try:
    from basic_pitch.inference import predict
    HAS_BASIC_PITCH = True
except ImportError:
    HAS_BASIC_PITCH = False
    print("[INFO] Spotify's basic-pitch library is not installed or failed to load. Falling back to DSP-based pitch transcription.")

# Set path to FFmpeg for pydub (if installed locally)
local_ffmpeg_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ffmpeg", "bin")
if os.path.exists(local_ffmpeg_path):
    os.environ["PATH"] += os.pathsep + local_ffmpeg_path
    AudioSegment.converter = os.path.join(local_ffmpeg_path, "ffmpeg.exe")
    AudioSegment.ffprobe = os.path.join(local_ffmpeg_path, "ffprobe.exe")


def load_audio_to_wav_mono(audio_path, target_sr=22050):
    """
    Loads an audio file and returns a mono WAV file path and its data/sample rate.
    If the file is already WAV, it can read it directly without pydub if pydub is missing.
    """
    temp_wav_path = None
    ext = os.path.splitext(audio_path)[1].lower()

    # Try loading with pydub first (handles MP3, WAV, M4A etc.)
    try:
        sound = AudioSegment.from_file(audio_path)
        sound = sound.set_channels(1).set_frame_rate(target_sr)
        
        # Save to a temporary wav in the same directory
        temp_wav_path = audio_path + ".temp.wav"
        sound.export(temp_wav_path, format="wav")
        
        sr, data = wavfile.read(temp_wav_path)
        # Convert to float normalized between -1.0 and 1.0
        if data.dtype == np.int16:
            data = data.astype(np.float32) / 32768.0
        elif data.dtype == np.int8:
            data = (data.astype(np.float32) - 128.0) / 128.0
        elif data.dtype == np.uint8:
            data = (data.astype(np.float32) - 128.0) / 128.0
        elif data.dtype == np.int32:
            data = data.astype(np.float32) / 2147483648.0
            
        return temp_wav_path, sr, data
    except Exception as e:
        print(f"[WARNING] pydub/FFmpeg failed to load or process audio: {e}")
        
        # Fallback for standard WAV files using scipy directly (zero external dependencies)
        if ext == ".wav":
            print("[INFO] Attempting direct WAV read using scipy...")
            sr, data = wavfile.read(audio_path)
            
            # Convert stereo to mono if needed
            if len(data.shape) > 1:
                data = np.mean(data, axis=1)
                
            # Convert to float normalized between -1.0 and 1.0
            if data.dtype == np.int16:
                data = data.astype(np.float32) / 32768.0
            elif data.dtype == np.int32:
                data = data.astype(np.float32) / 2147483648.0
            elif data.dtype == np.uint8:
                data = (data.astype(np.float32) - 128.0) / 128.0
                
            # Resample if sample rate doesn't match target
            if sr != target_sr:
                num_samples = int(len(data) * target_sr / sr)
                data = np.interp(np.linspace(0, len(data), num_samples), np.arange(len(data)), data).astype(np.float32)
                sr = target_sr
                
            # Direct WAV doesn't need a temp file, return original path as wav path
            return audio_path, sr, data
        else:
            raise RuntimeError("FFmpeg is required to process MP3 and other compressed formats. Please upload a WAV file, or install FFmpeg via winget: 'winget install Gyan.FFmpeg'.")


def dsp_transcribe(data, sr):
    """
    Enhanced DSP-based pitch transcription using Short-Time Fourier Transform (STFT)
    with Max-Peak Relative Gating, Harmonic Suppression, and note debouncing.
    """
    frame_size = 2048
    hop_size = 512
    
    num_frames = int((len(data) - frame_size) / hop_size) + 1
    
    if num_frames <= 0:
        return []
        
    hanning_window = np.hanning(frame_size)
    active_notes = {}  # pitch -> {"start_frame": int, "max_amp": float, "inactive_count": int}
    notes = []         # list of (start_s, end_s, pitch, amplitude)
    
    # Track notes over frames
    for f in range(num_frames):
        start_idx = f * hop_size
        frame = data[start_idx : start_idx + frame_size]
        
        # Zero pad if frame is too short
        if len(frame) < frame_size:
            frame = np.pad(frame, (0, frame_size - len(frame)), 'constant')
            
        windowed = frame * hanning_window
        fft_out = np.fft.rfft(windowed)
        magnitude = np.abs(fft_out)
        
        # Find raw local peaks (maxima) in magnitude spectrum
        raw_peaks = []
        for i in range(1, len(magnitude) - 1):
            if magnitude[i] > magnitude[i-1] and magnitude[i] > magnitude[i+1]:
                if magnitude[i] > 0.01:  # Floor threshold to discard noise floor
                    raw_peaks.append((magnitude[i], i))
                    
        if not raw_peaks:
            continue
            
        # Sort by amplitude and take top 10 candidates to focus on dominant notes
        raw_peaks = sorted(raw_peaks, key=lambda x: x[0], reverse=True)[:10]
        
        # Convert peaks to MIDI pitches
        candidates = []
        for amp, bin_idx in raw_peaks:
            freq = bin_idx * sr / frame_size
            if freq < 20 or freq > 5000:
                continue
            pitch_float = 12 * math.log2(freq / 440.0) + 69
            pitch = int(round(pitch_float))
            
            # piano range A0 to C8
            if 21 <= pitch <= 108:
                candidates.append({"pitch": pitch, "amp": amp})
                
        if not candidates:
            continue
            
        # Group candidates by pitch (take max amplitude for identical pitches)
        grouped = {}
        for c in candidates:
            p = c["pitch"]
            grouped[p] = max(grouped.get(p, 0.0), c["amp"])
            
        # Convert to list and sort by pitch (lowest pitch first) for overtone filter
        candidate_list = [{"pitch": p, "amp": amp} for p, amp in grouped.items()]
        candidate_list.sort(key=lambda x: x["pitch"])
        
        # --- Harmonic Overtone Suppression ---
        # If a lower fundamental pitch is present, heavily suppress higher harmonics (octaves & fifths)
        suppressed_candidates = []
        for i, c in enumerate(candidate_list):
            pitch = c["pitch"]
            amp = c["amp"]
            
            for j in range(i):
                low_c = candidate_list[j]
                low_pitch = low_c["pitch"]
                
                diff = pitch - low_pitch
                if diff in [12, 24]:
                    # Octave harmonic: damp by 80% (multiply by 0.2)
                    amp *= 0.2
                elif diff == 19:
                    # Octave + fifth harmonic: damp by 75%
                    amp *= 0.25
                elif diff == 7:
                    # Fifth harmonic: damp by 60%
                    amp *= 0.4
                    
            suppressed_candidates.append({"pitch": pitch, "amp": amp})
            
        if not suppressed_candidates:
            continue
            
        # --- Max-Peak Relative Gating ---
        # Instead of comparing to the average bin (which is heavily diluted by zeros),
        # compare candidates directly to the strongest candidate in the current frame.
        max_amp = max(c["amp"] for c in suppressed_candidates)
        
        # Keep candidates that are at least 15% of the frame's maximum amplitude
        frame_pitches = {}
        for c in suppressed_candidates:
            if c["amp"] >= 0.15 * max_amp:
                frame_pitches[c["pitch"]] = c["amp"]
                
        current_active_pitches = set(frame_pitches.keys())
        
        # 1. End notes that are no longer active
        pitches_to_remove = []
        for pitch, info in active_notes.items():
            if pitch not in current_active_pitches:
                # Add a hangover frame check (~70ms) to filter out jitter
                info["inactive_count"] += 1
                if info["inactive_count"] >= 3:
                    start_time = info["start_frame"] * hop_size / sr
                    end_time = (f - 3) * hop_size / sr
                    duration_s = end_time - start_time
                    # Enforce a strict minimum note duration (0.12s) to filter transient clicks
                    if duration_s >= 0.12:
                        notes.append((start_time, end_time, pitch, info["max_amp"]))
                    pitches_to_remove.append(pitch)
            else:
                info["inactive_count"] = 0
                info["max_amp"] = max(info["max_amp"], frame_pitches[pitch])
                
        for p in pitches_to_remove:
            del active_notes[p]
            
        # 2. Start new notes
        for pitch in current_active_pitches:
            if pitch not in active_notes:
                active_notes[pitch] = {
                    "start_frame": f,
                    "max_amp": frame_pitches[pitch],
                    "inactive_count": 0
                }
                
    # Close remaining active notes
    for pitch, info in active_notes.items():
        start_time = info["start_frame"] * hop_size / sr
        end_time = num_frames * hop_size / sr
        if end_time - start_time >= 0.12:
            notes.append((start_time, end_time, pitch, info["max_amp"]))
            
    # Normalize amplitudes
    if notes:
        max_detected_amp = max(n[3] for n in notes)
        if max_detected_amp > 0:
            notes = [(start, end, pitch, 0.1 + 0.9 * (amp / max_detected_amp)) for start, end, pitch, amp in notes]
            
    return notes


def merge_consecutive_notes(notes):
    """
    Merges notes of the same pitch that are separated by less than 0.15s
    to smooth out sustain lines and prevent machine-gun re-triggering.
    """
    if not notes:
        return []
        
    # Group notes by pitch
    notes_by_pitch = {}
    for n in notes:
        p = n["pitch"]
        if p not in notes_by_pitch:
            notes_by_pitch[p] = []
        notes_by_pitch[p].append(n)
        
    merged_list = []
    
    for pitch, p_notes in notes_by_pitch.items():
        p_notes = sorted(p_notes, key=lambda x: x["start"])
        
        merged_pitch_notes = []
        current_note = None
        
        for n in p_notes:
            if current_note is None:
                current_note = dict(n)
            else:
                # If gap is less than 0.15 seconds, merge
                if n["start"] - current_note["end"] < 0.15:
                    current_note["end"] = max(current_note["end"], n["end"])
                    current_note["velocity"] = max(current_note["velocity"], n["velocity"])
                else:
                    merged_pitch_notes.append(current_note)
                    current_note = dict(n)
                    
        if current_note is not None:
            merged_pitch_notes.append(current_note)
            
        merged_list.extend(merged_pitch_notes)
        
    return sorted(merged_list, key=lambda x: x["start"])


def filter_notes_by_difficulty(notes, difficulty="level3"):
    """
    Filters the list of note events based on a 5-level difficulty scale.
    Each note event is a dict: {"start": float, "end": float, "pitch": int, "velocity": int}
    """
    if not notes:
        return []
        
    # Sort notes chronologically
    notes = sorted(notes, key=lambda x: x["start"])
    
    if difficulty == "level5":
        # Level 5 (Expert - Raw Detail): Keep all transcribed notes
        return notes
        
    elif difficulty == "level1":
        # Level 1 (Novice - Monotone): Monophonic. 1 note max at any time.
        # Prefers the loudest note (melody) and enforces a strict 0.3s spacing between notes.
        filtered = []
        last_end_time = -99.0
        
        i = 0
        while i < len(notes):
            group = [notes[i]]
            j = i + 1
            # Group notes that start within 0.15s of each other
            while j < len(notes) and (notes[j]["start"] - notes[i]["start"]) < 0.15:
                group.append(notes[j])
                j += 1
                
            # Pick the loudest note (highest velocity) in the group
            best_note = max(group, key=lambda x: x["velocity"])
            
            # Enforce 0.3s separation from the end of the last played note
            if best_note["start"] >= last_end_time + 0.3:
                duration = best_note["end"] - best_note["start"]
                # Constrain note duration to be easily readable (0.2s - 0.8s)
                best_note["end"] = best_note["start"] + max(0.2, min(duration, 0.8))
                
                filtered.append(best_note)
                last_end_time = best_note["end"]
                
            i = j
            
        return filtered
        
    elif difficulty == "level2":
        # Level 2 (Apprentice - Simple Poly): Max 2 concurrent notes.
        # Discards short notes (min duration 0.25s) and quiet notes (velocity < 35).
        filtered = []
        active_notes = []
        
        cleaned_notes = [n for n in notes if (n["end"] - n["start"]) >= 0.25 and n["velocity"] >= 35]
        
        for note in cleaned_notes:
            # Clear ended notes
            active_notes = [n for n in active_notes if n["end"] > note["start"]]
            
            if len(active_notes) < 2:
                filtered.append(note)
                active_notes.append(note)
            else:
                active_notes = sorted(active_notes, key=lambda x: (x["velocity"], x["pitch"]))
                lowest_active = active_notes[0]
                
                if note["velocity"] > lowest_active["velocity"] or note["pitch"] > lowest_active["pitch"]:
                    lowest_active["end"] = note["start"]
                    active_notes.remove(lowest_active)
                    filtered.append(note)
                    active_notes.append(note)
                    
        return sorted(filtered, key=lambda x: x["start"])
        
    elif difficulty == "level3":
        # Level 3 (Intermediate - Medium Poly): Max 3 concurrent notes.
        # Discards notes shorter than 0.18s or quieter than velocity 30.
        filtered = []
        active_notes = []
        
        cleaned_notes = [n for n in notes if (n["end"] - n["start"]) >= 0.18 and n["velocity"] >= 30]
        
        for note in cleaned_notes:
            active_notes = [n for n in active_notes if n["end"] > note["start"]]
            
            if len(active_notes) < 3:
                filtered.append(note)
                active_notes.append(note)
            else:
                active_notes = sorted(active_notes, key=lambda x: (x["velocity"], x["pitch"]))
                lowest_active = active_notes[0]
                
                if note["velocity"] > lowest_active["velocity"] or note["pitch"] > lowest_active["pitch"]:
                    lowest_active["end"] = note["start"]
                    active_notes.remove(lowest_active)
                    filtered.append(note)
                    active_notes.append(note)
                    
        return sorted(filtered, key=lambda x: x["start"])
        
    else:  # "level4" (Advanced - Rich Harmony)
        # Level 4 (Advanced - Rich Harmony): Max 4 concurrent notes.
        # Discards notes shorter than 0.12s or quieter than velocity 25.
        filtered = []
        active_notes = []
        
        cleaned_notes = [n for n in notes if (n["end"] - n["start"]) >= 0.12 and n["velocity"] >= 25]
        
        for note in cleaned_notes:
            active_notes = [n for n in active_notes if n["end"] > note["start"]]
            
            if len(active_notes) < 4:
                filtered.append(note)
                active_notes.append(note)
            else:
                active_notes = sorted(active_notes, key=lambda x: (x["velocity"], x["pitch"]))
                lowest_active = active_notes[0]
                
                if note["velocity"] > lowest_active["velocity"] or note["pitch"] > lowest_active["pitch"]:
                    lowest_active["end"] = note["start"]
                    active_notes.remove(lowest_active)
                    filtered.append(note)
                    active_notes.append(note)
                    
        return sorted(filtered, key=lambda x: x["start"])


def save_notes_to_midi(notes, midi_out_path):
    """
    Saves a list of note dicts to a standard MIDI file.
    """
    mid = mido.MidiFile(ticks_per_beat=480)
    track = mido.MidiTrack()
    mid.tracks.append(track)
    
    ticks_per_second = 960
    
    events = []
    for note in notes:
        start_tick = int(round(note["start"] * ticks_per_second))
        end_tick = int(round(note["end"] * ticks_per_second))
        
        start_tick = max(0, start_tick)
        end_tick = max(start_tick + 1, end_tick)
        
        events.append({
            "tick": start_tick,
            "type": "note_on",
            "pitch": note["pitch"],
            "velocity": note["velocity"]
        })
        events.append({
            "tick": end_tick,
            "type": "note_off",
            "pitch": note["pitch"],
            "velocity": 0
        })
        
    events.sort(key=lambda e: (e["tick"], 0 if e["type"] == "note_off" else 1))
    
    last_tick = 0
    for ev in events:
        delta = ev["tick"] - last_tick
        last_tick = ev["tick"]
        
        pitch = max(0, min(127, ev["pitch"]))
        velocity = max(0, min(127, ev["velocity"]))
        
        if ev["type"] == "note_on":
            track.append(mido.Message('note_on', note=pitch, velocity=velocity, time=delta))
        else:
            track.append(mido.Message('note_off', note=pitch, velocity=0, time=delta))
            
    mid.save(midi_out_path)


def transcribe(audio_path, output_midi_path, difficulty="level3"):
    """
    Main transcription function.
    Loads audio, runs pitch detection, filters notes, saves to MIDI, and returns notes.
    """
    temp_wav_path = None
    try:
        temp_wav_path, sr, data = load_audio_to_wav_mono(audio_path)
        
        raw_notes = []
        
        if HAS_BASIC_PITCH:
            try:
                print("[INFO] Transcribing using Spotify's Basic Pitch...")
                model_output, midi_data, note_events = predict(temp_wav_path)
                raw_notes = note_events
            except Exception as e:
                print(f"[WARNING] Basic Pitch failed, falling back to DSP: {e}")
                raw_notes = dsp_transcribe(data, sr)
        else:
            raw_notes = dsp_transcribe(data, sr)
            
        formatted_notes = []
        for start, end, pitch, amp in raw_notes:
            velocity = int(round(amp * 100)) + 20
            velocity = max(20, min(127, velocity))
            
            formatted_notes.append({
                "start": float(start),
                "end": float(end),
                "pitch": int(pitch),
                "velocity": int(velocity)
            })
            
        merged_notes = merge_consecutive_notes(formatted_notes)
        final_notes = filter_notes_by_difficulty(merged_notes, difficulty)
        
        save_notes_to_midi(final_notes, output_midi_path)
        
        return final_notes
        
    finally:
        if temp_wav_path and temp_wav_path != audio_path and os.path.exists(temp_wav_path):
            try:
                os.remove(temp_wav_path)
            except Exception as e:
                print(f"[WARNING] Failed to remove temp wav: {e}")
