import os
import yt_dlp

def download_youtube_audio(url, output_dir, max_duration_s=600):
    """
    Downloads audio from a YouTube URL, checks video duration, and converts 
    it to WAV format using FFmpeg.
    Returns the absolute path to the generated WAV file.
    """
    # 1. Fetch metadata first to enforce duration limit
    print(f"[INFO] Fetching YouTube metadata for URL: {url}")
    ydl_opts_meta = {
        'skip_download': True,
        'quiet': True,
        'no_warnings': True,
    }
    
    local_ffmpeg_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ffmpeg", "bin")
    if os.path.exists(local_ffmpeg_path):
        ffmpeg_location = os.path.join(local_ffmpeg_path, "ffmpeg.exe")
    else:
        ffmpeg_location = None

    with yt_dlp.YoutubeDL(ydl_opts_meta) as ydl:
        try:
            info = ydl.extract_info(url, download=False)
        except Exception as e:
            raise RuntimeError(f"Failed to fetch YouTube details: {str(e)}")
            
        duration = info.get('duration')
        if duration and duration > max_duration_s:
            raise ValueError(f"Video is too long ({duration}s). The limit is {max_duration_s} seconds (10 minutes) to prevent timeouts.")
            
        video_id = info.get('id')
        if not video_id:
            raise RuntimeError("Could not retrieve YouTube video ID.")

    # 2. Download and transcode to WAV
    output_tmpl = os.path.join(output_dir, f"{video_id}.%(ext)s")
    final_wav_path = os.path.join(output_dir, f"{video_id}.wav")
    
    # If the file was downloaded previously and exists, skip re-download
    if os.path.exists(final_wav_path):
        print(f"[INFO] Using cached WAV file for video ID: {video_id}")
        return final_wav_path

    ydl_opts_dl = {
        'format': 'bestaudio/best',
        'postprocessors': [{
            'key': 'FFmpegExtractAudio',
            'preferredcodec': 'wav',
            'preferredquality': '0',
        }],
        'outtmpl': output_tmpl,
        'quiet': True,
        'no_warnings': True,
    }
    
    if ffmpeg_location:
        ydl_opts_dl['ffmpeg_location'] = ffmpeg_location

    print(f"[INFO] Downloading YouTube audio stream...")
    with yt_dlp.YoutubeDL(ydl_opts_dl) as ydl:
        try:
            ydl.download([url])
        except Exception as e:
            error_str = str(e)
            if "ffmpeg" in error_str.lower() or "ffprobe" in error_str.lower() or "postprocessing" in error_str.lower():
                raise RuntimeError(
                    "FFmpeg is missing on your system. Downloading from YouTube requires FFmpeg to convert the audio formats. "
                    "Please install FFmpeg by opening your Windows PowerShell and running: "
                    "'winget install Gyan.FFmpeg' (then restart the application)."
                )
            raise RuntimeError(f"Failed to extract audio: {error_str}")

    if os.path.exists(final_wav_path):
        print(f"[SUCCESS] Downloaded and converted YouTube audio to WAV: {final_wav_path}")
        return final_wav_path
    else:
        raise RuntimeError("Download completed but the converted WAV file could not be found.")
