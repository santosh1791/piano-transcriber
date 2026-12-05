# Piano Transcriber — Application Specification

## 1. Purpose & Overview
**Piano Transcriber** is a full-stack Python (Flask) + HTML5 Web Audio application that converts any uploaded song or YouTube audio track into playable piano notes and downloadable standard MIDI (`.mid`) files. It pairs server-side pitch transcription (Spotify's neural `basic-pitch` when installed, or a custom STFT DSP engine with harmonic overtone suppression) and 5-tier difficulty simplification with an interactive browser-based falling-notes waterfall visualizer, 88-key keyboard, and multi-preset Web Audio synthesizer.

---

## 2. Technical Stack
- **Backend:** Python 3.10+, Flask (`app.py`)
- **Signal Processing & MIDI:** `numpy`, `scipy`, `mido`, `pydub`, optional `basic-pitch` (`transcriber.py`)
- **Media Ingestion:** `yt-dlp`, FFmpeg / FFprobe (system PATH or local `ffmpeg/bin/` bootstrapped via `fetch_ffmpeg.py`)
- **Frontend:** Vanilla HTML5/CSS3/JS (`templates/index.html`) with HTML5 `<canvas>` waterfall renderer and Web Audio API `SynthEngine`

---

## 3. HTTP API Specification (`app.py`)
Server listens on `0.0.0.0:5000` (with uploaded/generated artifacts stored temporarily in `uploads/`):

1. `GET /`
   - Renders `templates/index.html`.
2. `POST /transcribe`
   - **Form Inputs:** `audio` (multipart file: `.mp3`, `.wav`, `.m4a`, `.flac`, etc.), `difficulty` (`level1`..`level5`, default `level3`).
   - **Behavior:** Saves upload with a UUID prefix, converts to 22,050 Hz mono PCM, transcribes and filters notes, exports `<uuid>.mid`, deletes the uploaded source audio, and returns JSON:
     ```json
     { "success": true, "notes": [...], "midi_url": "/download/<file>.mid", "difficulty": "level3" }
     ```
3. `POST /transcribe-youtube`
   - **Form Inputs:** `url` (YouTube video URL), `difficulty` (`level1`..`level5`, default `level3`).
   - **Behavior:** Validates metadata and enforces `max_duration_s = 600` (10 minutes) via `yt-dlp`, downloads best audio and transcodes to `<video_id>.wav` (reuses cached WAV if present, then removes it after transcription), saves `<video_id>.mid`, and returns the same JSON schema.
4. `GET /download/<filename>`
   - Serves the generated `.mid` file from `uploads/` as an attachment.

---

## 4. Transcription & Difficulty Engine (`transcriber.py`)

### 4.1 Audio Decoding (`load_audio_to_wav_mono`)
- Normalizes audio to **mono, 22,050 Hz, float32 `[-1.0, 1.0]`** using `pydub` + FFmpeg.
- Falls back to `scipy.io.wavfile` + linear resampling for `.wav` inputs if FFmpeg is unavailable.

### 4.2 Pitch Detection
- **Primary (optional):** Spotify `basic_pitch.inference.predict` when installed.
- **Built-in DSP Fallback (`dsp_transcribe`):**
  - STFT with `frame_size = 2048`, `hop_size = 512`, Hanning window.
  - Selects top 10 local spectral peaks per frame within `20–5000 Hz` mapped to piano range **A0–C8 (MIDI 21–108)**.
  - **Harmonic Overtone Suppression:** Attenuates octave (`+12`, `+24` semitones by 80%), octave+fifth (`+19` by 75%), and fifth (`+7` by 60%) candidates above lower fundamentals.
  - **Max-Peak Relative Gating:** Retains candidates `>= 15%` of the frame's strongest magnitude.
  - **Debouncing:** 3-frame hangover (~70 ms) and `0.12 s` minimum note duration; merges same-pitch notes separated by `< 0.15 s` (`merge_consecutive_notes`).

### 4.3 5-Level Playability Filtering (`filter_notes_by_difficulty`)
- **`level1` (Novice - Monotone):** Strictly monophonic; picks loudest note within 0.15 s onset clusters, enforces 0.3 s gap between notes, clamps duration to `0.2–0.8 s`.
- **`level2` (Apprentice - Simple Poly):** Max 2 concurrent voices, min duration `0.25 s`, min velocity `35`.
- **`level3` (Intermediate - Medium Poly):** Max 3 concurrent voices, min duration `0.18 s`, min velocity `30`.
- **`level4` (Advanced - Rich Harmony):** Max 4 concurrent voices, min duration `0.12 s`, min velocity `25`.
- **`level5` (Expert - Full Detail):** Unfiltered note stream.

### 4.4 MIDI Serialization (`save_notes_to_midi`)
- Exports standard MIDI via `mido` (`ticks_per_beat = 480`, `960` ticks/second mapping).

---

## 5. Interactive Frontend (`templates/index.html`)
- **Dual Input Tabs:** Drag-and-drop audio upload or YouTube URL ingestion.
- **Difficulty Selector:** Radio cards for `level1` through `level5`.
- **Web Audio `SynthEngine`:** 3 presets (`warm-piano` with triangle body + hammer click + low-pass filter, `fm-tine` 3:1 FM electric piano, `ambient-pad`) routed through a 250 ms feedback delay loop.
- **Playback Controls:** Play/pause, timeline scrubbing, mute/volume slider, playback speed (`0.5x–1.5x`), and `.mid` download button.
- **Waterfall Canvas & 88-Key Keyboard:** Real-time falling note bars synchronized to an interactive 88-key piano display.

---

## 6. Setup & Tooling
- `run.bat` — Windows bootstrapper that creates `venv/`, installs `requirements.txt`, ensures `uploads/`, launches `http://localhost:5000`, and starts `app.py`.
- `fetch_ffmpeg.py` — Copies FFmpeg/FFprobe from local WinGet packages if available, or downloads portable binaries from `gyan.dev` into `ffmpeg/bin/`.
