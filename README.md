# Piano Transcriber

A web application that transcribes piano audio recordings and YouTube videos into MIDI files.

## Features

- **Audio Upload:** Upload `.mp3`, `.wav`, or other common audio formats.
- **YouTube Ingestion:** Download and transcribe audio directly from YouTube URLs.
- **Pitch & Onset Detection:** Transcribes acoustic piano melodies and chords into standard MIDI.

## Setup & Running

### Requirements
- Python 3.10+
- FFmpeg (installed or placed in `ffmpeg/bin`)

### Installation
```bash
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
```

### Run
```bash
python app.py
```
Then navigate to `http://127.0.0.1:5000` in your web browser.
