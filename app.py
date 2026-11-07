import os
import uuid
from flask import Flask, request, jsonify, render_template, send_from_directory

app = Flask(__name__)

# Configure upload and output directories
UPLOAD_FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'uploads')
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER

# Import transcriber and downloader
from transcriber import transcribe
from youtube_downloader import download_youtube_audio

@app.route('/')
def index():
    """Renders the main piano player and transcriber page."""
    return render_template('index.html')

@app.route('/transcribe', methods=['POST'])
def handle_transcribe():
    """
    Handles audio file upload, processes it, filters notes by difficulty,
    saves the result to MIDI, and returns note data.
    """
    if 'audio' not in request.files:
        return jsonify({"error": "No audio file part in the request"}), 400
        
    file = request.files['audio']
    if file.filename == '':
        return jsonify({"error": "No selected file"}), 400
        
    difficulty = request.form.get('difficulty', 'level3')
    if difficulty not in ['level1', 'level2', 'level3', 'level4', 'level5']:
        difficulty = 'level3'
        
    if file:
        # Generate a unique base name to avoid collisions
        file_id = str(uuid.uuid4())
        ext = os.path.splitext(file.filename)[1].lower()
        if not ext:
            ext = '.wav'  # Fallback
            
        input_filename = f"{file_id}{ext}"
        input_path = os.path.join(app.config['UPLOAD_FOLDER'], input_filename)
        
        # Save uploaded file
        file.save(input_path)
        
        midi_filename = f"{file_id}.mid"
        midi_output_path = os.path.join(app.config['UPLOAD_FOLDER'], midi_filename)
        
        try:
            # Run the transcription
            notes = transcribe(input_path, midi_output_path, difficulty=difficulty)
            
            # Remove the original uploaded audio file to save disk space
            if os.path.exists(input_path):
                os.remove(input_path)
                
            return jsonify({
                "success": True,
                "notes": notes,
                "midi_url": f"/download/{midi_filename}",
                "difficulty": difficulty
            })
            
        except Exception as e:
            # Clean up files on error
            if os.path.exists(input_path):
                try:
                    os.remove(input_path)
                except:
                    pass
            print(f"[ERROR] Transcription failed: {e}")
            return jsonify({"error": str(e)}), 500

@app.route('/transcribe-youtube', methods=['POST'])
def handle_transcribe_youtube():
    """
    Downloads audio from YouTube, converts it to WAV, transcribes it,
    saves the result to MIDI, cleans up raw audio, and returns note data.
    """
    url = request.form.get('url')
    difficulty = request.form.get('difficulty', 'level3')
    
    if not url:
        return jsonify({"error": "No YouTube URL provided"}), 400
        
    if difficulty not in ['level1', 'level2', 'level3', 'level4', 'level5']:
        difficulty = 'level3'
        
    try:
        # Step 1: Download YouTube audio and convert to WAV
        wav_path = download_youtube_audio(url, app.config['UPLOAD_FOLDER'])
        
        # Step 2: Set up output MIDI filename
        base_name = os.path.splitext(os.path.basename(wav_path))[0]
        midi_filename = f"{base_name}.mid"
        midi_output_path = os.path.join(app.config['UPLOAD_FOLDER'], midi_filename)
        
        # Step 3: Run the transcription
        notes = transcribe(wav_path, midi_output_path, difficulty=difficulty)
        
        # Step 4: Clean up downloaded WAV to save disk space
        if os.path.exists(wav_path):
            try:
                os.remove(wav_path)
            except Exception as e:
                print(f"[WARNING] Failed to remove downloaded YouTube WAV: {e}")
            
        return jsonify({
            "success": True,
            "notes": notes,
            "midi_url": f"/download/{midi_filename}",
            "difficulty": difficulty
        })
        
    except Exception as e:
        print(f"[ERROR] YouTube transcription failed: {e}")
        return jsonify({"error": str(e)}), 500


@app.route('/download/<filename>')
def download_file(filename):
    """Allows downloading generated MIDI files."""
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename, as_attachment=True)

if __name__ == '__main__':
    # Start the Flask web application
    print("Starting Piano Playable Tone Transcriber server...")
    print("Navigate to http://localhost:5000 in your browser.")
    app.run(host='0.0.0.0', port=5000, debug=True)
